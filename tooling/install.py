"""Create a new private installation directory. Never changes an existing one."""
import argparse
import base64
import json
import os
import secrets
import socket
import subprocess
import getpass
import ipaddress
import re
import ssl
import stat
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# The texts the launcher window shows come in the launcher language (tooling/launcher_text.py, English is the key).
from tooling.launcher_text import t, utf8_output  # noqa: E402
from tooling import database_accounts as accounts  # noqa: E402

PROFILE = "operator-profile.json"
SECRET = "secrets.json"
PUBLIC = "public-client.json"


def system_link(part: Path) -> bool:
    """A link the operating system owns, such as macOS's /var -> /private/var: only root can change it, so it
    cannot redirect private data to a place an ordinary user chose. Windows has no such exception."""
    return os.name != "nt" and part.is_symlink() and part.lstat().st_uid == 0


def safe_state_dir(value, *, existing):
    """Do not follow junctions or links into a different installation/source tree."""
    path = Path(os.path.abspath(value))
    for part in (*reversed(path.parents), path):
        if part.exists() and (part.is_symlink() or
                              getattr(part.lstat(), "st_file_attributes", 0) &
                              getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)) and not system_link(part):
            raise ValueError(t("Installation path contains a link or junction"))
    if path.is_relative_to(ROOT):
        raise ValueError(t("Private installation must be outside the software package"))
    if existing and not path.is_dir():
        raise ValueError(t("Installation directory is missing"))
    for name in (PROFILE, SECRET, PUBLIC, "api.env", "operator.json", "compose.env", accounts.MIGRATION_FILE):
        item = path / name
        if item.exists() and (item.is_symlink() or
                              getattr(item.lstat(), "st_file_attributes", 0) &
                              getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            raise ValueError(t("Installation file is a link or junction"))
    return path


SECRET_KEYS = ("MK8DX_HOSTED_MYSQL_PASSWORD", "MK8DX_HOSTED_AUTHENTICATION_LOOKUP_HMAC_KEY_BASE64",
               "MK8DX_HOSTED_TIME_TRIAL_ENCRYPTION_KEY_BASE64", "MK8DX_HOSTED_TIME_TRIAL_LOOKUP_HMAC_KEY_BASE64",
               "MK8DX_HOSTED_TOURNAMENT_ENCRYPTION_KEY_BASE64", "MK8DX_HOSTED_TOURNAMENT_LOOKUP_HMAC_KEY_BASE64",
               "MK8DX_HOSTED_WEB_CSRF_KEYS_JSON", "MK8DX_HOSTED_AUTH_SECRETS_JSON")


def key():
    return base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def free_port(start):
    for port in range(start, start + 100):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError(t("No loopback port available"))


def container_readable(state):
    """Allow the containers' own users to read their bind-mounted files inside a private state directory:
    operator.json (and migration.json for the migrate service) for the API image's uid 10001, and
    public-client.json (public content, served to every browser) for the gateway's Caddy, which runs as uid 10002
    (#34). Every other file there stays 0600."""
    if os.name != "posix":
        return
    state = Path(state)
    if stat.S_IMODE(state.stat().st_mode) & 0o077 != 0:
        return
    for name in ("operator.json", accounts.MIGRATION_FILE, PUBLIC):
        if (state / name).is_file():
            os.chmod(state / name, 0o644)


def write_new(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def dotenv(values):
    for name, value in values.items():
        if "\n" in value or "'" in value:
            raise ValueError(t("Unsafe environment value"))
        yield f"{name}='{value}'\n"


def read_dotenv(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, equal, value = line.partition("=")
        if not equal or len(value) < 2 or value[0] != "'" or value[-1] != "'":
            raise ValueError(t("Unexpected generated environment format"))
        values[name] = value[1:-1]
    return values


def valid_origin(value):
    parsed = urlsplit(value)
    try:
        port = parsed.port
    except ValueError:
        raise ValueError(t("Website port is invalid")) from None
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or
            parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment or
            value.endswith("/") or not value.isascii()):
        raise ValueError(t("Use one absolute origin such as https://www.example.org (no path or final slash)"))
    if parsed.scheme == "http" and parsed.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError(t("Remote and LAN addresses require trusted HTTPS"))
    if parsed.scheme == "http" and port is None:
        raise ValueError(t("Local URL needs its selected port"))
    return value


def write_json(path, payload):
    write_new(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def public_client(origin, offline=False):
    return {"schemaVersion": "mk8dx.public-client.v1", "websiteOrigin": origin,
            **({"authenticationMode": "offline-invitation"} if offline else {})}


def replace_group(paths, new):
    old = [p.read_bytes() for p in paths]
    temp = []
    try:
        for p, content in zip(paths, new):
            staging = p.with_name(p.name + ".next")
            write_new(staging, content.decode("utf-8"))
            temp.append(staging)
        for p, staging in zip(paths, temp):
            os.replace(staging, p)
    except Exception:
        for p, content in zip(paths, old):
            p.write_bytes(content)
        raise
    finally:
        for staging in temp:
            staging.unlink(missing_ok=True)


def adopt(state):
    """Record existing installation values without rewriting its runtime or volumes."""
    state = safe_state_dir(state, existing=True)
    if any((state / name).exists() for name in (PROFILE, SECRET, PUBLIC)):
        raise ValueError(t("Already adopted; existing profile and secrets stay in place"))
    api = read_dotenv(state / "api.env")
    compose = read_dotenv(state / "compose.env")
    operator = json.loads((state / "operator.json").read_text(encoding="utf-8"))
    if operator.get("MK8DX_HOSTED_AUTH_BASE_URL") != api.get("MK8DX_HOSTED_AUTH_BASE_URL"):
        raise ValueError(t("Existing operator and API origins differ"))
    origin = valid_origin(api["MK8DX_HOSTED_AUTH_BASE_URL"])
    profile = {"schemaVersion": "mk8dx.operator.v1", "route": "A1" if api.get("MK8DX_LOCAL_DEMO") == "true" else "B1",
               "origin": origin, "project": compose["MK8DX_PROJECT_NAME"],
               "httpPort": int(compose["MK8DX_HTTP_PORT"]), "bindAddress": compose["MK8DX_BIND_ADDRESS"],
               "adminEmail": None,
               "smtp": {"host": api["MK8DX_HOSTED_SMTP_HOST"], "port": int(api["MK8DX_HOSTED_SMTP_PORT"]),
                        "secure": api["MK8DX_HOSTED_SMTP_SECURE"] == "true",
                        "username": api["MK8DX_HOSTED_SMTP_USERNAME"],
                        "fromAddress": api["MK8DX_HOSTED_SMTP_FROM_ADDRESS"]}}
    secrets_data = {key: api[key] for key in SECRET_KEYS}
    secrets_data["MK8DX_DATABASE_ROOT_PASSWORD"] = compose["MK8DX_DATABASE_ROOT_PASSWORD"]
    secrets_data["MK8DX_HOSTED_SMTP_PASSWORD"] = (api.get("MK8DX_HOSTED_SMTP_PASSWORD") or
        base64.b64decode(api.get("MK8DX_HOSTED_SMTP_PASSWORD_BASE64", "")).decode("utf-8"))
    write_json(state / PROFILE, profile)
    write_json(state / SECRET, secrets_data)
    write_json(state / PUBLIC, public_client(origin))
    print(t("Existing installation adopted without changing runtime files, keys, accounts or volumes"))


def separate_accounts(state):
    """True once this Docker installation runs the API with the runtime-only database account."""
    return (Path(state) / accounts.MIGRATION_FILE).is_file()


def database_accounts_agree(state, profile, secret_values, compose, api):
    """The API's login, the migration login and the stored secrets belong together (both layouts)."""
    if not separate_accounts(state):
        # Before the update that separates them, the API and migrations share the image's `mk8dx_app` login.
        return compose.get("MK8DX_DATABASE_PASSWORD") == api.get("MK8DX_HOSTED_MYSQL_PASSWORD")
    names = profile.get("databaseAccounts") or {}
    migration = secret_values.get(accounts.MIGRATION_PASSWORD)
    return (names.get("runtime") == api.get("MK8DX_HOSTED_MYSQL_USER") and
            names.get("migration") == compose.get("MK8DX_DATABASE_USER") and
            api.get("MK8DX_HOSTED_MYSQL_USER") != compose.get("MK8DX_DATABASE_USER") and
            migration is not None and compose.get("MK8DX_DATABASE_PASSWORD") == migration and
            migration != api.get("MK8DX_HOSTED_MYSQL_PASSWORD") and
            accounts.migration_file_matches(Path(state), api, compose["MK8DX_DATABASE_USER"], migration))


def status(state, *, allow_expired_signer=False):
    state = safe_state_dir(state, existing=True)
    profile = json.loads((state / PROFILE).read_text(encoding="utf-8"))
    secret_values = json.loads((state / SECRET).read_text(encoding="utf-8"))
    compose = read_dotenv(state / "compose.env")
    if profile["project"] != compose["MK8DX_PROJECT_NAME"]:
        raise ValueError(t("Profile and Compose project differ; refusing ambiguous installation"))
    if profile["bindAddress"] != compose["MK8DX_BIND_ADDRESS"]:
        raise ValueError(t("Profile and gateway bind address differ"))
    if profile["route"] == "A2_OFFLINE":
        from tooling.offline_lan_ca_lifecycle import validate_signer
        signer = validate_signer(state, allow_expired=allow_expired_signer)
        expected_ip = compose.get("MK8DX_LAN_IP")
        if (expected_ip != profile["bindAddress"] or
                profile["origin"] != f"https://{expected_ip}" or
                signer["rootCertificateSha256"] != profile.get("rootCertificateSha256")):
            raise ValueError(t("Offline CA, selected IP and installation profile disagree"))
    api = read_dotenv(state / "api.env")
    operator = json.loads((state / "operator.json").read_text(encoding="utf-8"))
    public = json.loads((state / PUBLIC).read_text(encoding="utf-8"))
    if (profile["origin"] != api["MK8DX_HOSTED_AUTH_BASE_URL"] or
            profile["origin"] != public["websiteOrigin"] or
            (profile["route"] != "A1" and urlsplit(profile["origin"]).hostname != compose.get("MK8DX_DOMAIN"))):
        raise ValueError(t("Profile, API, public client and gateway origins disagree"))
    smtp = profile["smtp"]
    if (smtp["host"] != api["MK8DX_HOSTED_SMTP_HOST"] or
            str(smtp["port"]) != api["MK8DX_HOSTED_SMTP_PORT"] or
            str(smtp["secure"]).lower() != api["MK8DX_HOSTED_SMTP_SECURE"] or
            smtp["username"] != api["MK8DX_HOSTED_SMTP_USERNAME"] or
            smtp["fromAddress"] != api["MK8DX_HOSTED_SMTP_FROM_ADDRESS"]):
        raise ValueError(t("Profile and API mail settings disagree"))
    saved_password = secret_values.get("MK8DX_HOSTED_SMTP_PASSWORD")
    encoded_password = api.get("MK8DX_HOSTED_SMTP_PASSWORD_BASE64")
    runtime_password = (base64.b64decode(encoded_password, validate=True).decode("utf-8")
                        if encoded_password is not None else api.get("MK8DX_HOSTED_SMTP_PASSWORD"))
    if (runtime_password != saved_password or operator.get("MK8DX_HOSTED_SMTP_PASSWORD") != saved_password or
            any(api.get(name) != secret_values.get(name) for name in SECRET_KEYS) or
            compose.get("MK8DX_DATABASE_ROOT_PASSWORD") != secret_values.get("MK8DX_DATABASE_ROOT_PASSWORD") or
            not database_accounts_agree(state, profile, secret_values, compose, api) or
            any(api.get(name) != value for name, value in operator.items()
                if name.startswith("MK8DX_HOSTED_") and name != "MK8DX_HOSTED_SMTP_PASSWORD")):
        raise ValueError(t("Private secrets or generated runtime disagree; do not reset keys"))
    displayed = {"route": profile["route"], "origin": profile["origin"],
                 "stateDir": str(state), "project": profile["project"],
                 "adminEmailConfigured": bool(profile.get("adminEmail")),
                 "smtpHost": profile["smtp"]["host"],
                 # "separate": the website's own account can only read and write rows.
                 "databaseAccounts": "separate" if separate_accounts(state) else "single (the next update separates them)"}
    if profile["route"] == "A1":
        mail_port = int(compose["MK8DX_MAILPIT_PORT"])
        if not 1 <= mail_port <= 65535:
            raise ValueError(t("Local mail port is invalid"))
        displayed["localMailInbox"] = f"http://127.0.0.1:{mail_port}"
    if profile["route"] != "A2_OFFLINE":
        from tooling import scheduled_backup
        displayed["automaticBackup"] = scheduled_backup.summary(state)
    print(json.dumps(displayed, indent=2))


def change_origin(state, origin):
    """Atomic-enough bounded change: stage all three outputs, then replace with rollback copies."""
    state = safe_state_dir(state, existing=True)
    origin = valid_origin(origin)
    profile = json.loads((state / PROFILE).read_text(encoding="utf-8"))
    if profile["route"] == "A2_OFFLINE":
        raise ValueError(t("Offline LAN origin changes require CA signer and setup-QR rotation"))
    if profile["origin"] == origin:
        print("unchanged")
        return
    if profile["route"] == "A1" and urlsplit(origin).hostname not in ("localhost", "127.0.0.1"):
        raise ValueError(t("A1 is loopback only; use a separate A2 or B1 installation"))
    paths = [state / name for name in (PROFILE, "api.env", "operator.json", PUBLIC, "compose.env")]
    old = [p.read_bytes() for p in paths]
    api = read_dotenv(paths[1])
    operator = json.loads(old[2])
    profile["origin"] = origin
    for target in (api, operator):
        target["MK8DX_HOSTED_AUTH_BASE_URL"] = origin
        target["MK8DX_HOSTED_AUTH_TRUSTED_ORIGINS_JSON"] = json.dumps([origin])
    compose_values = read_dotenv(paths[4])
    if profile["route"] == "A1":
        compose_values["MK8DX_HTTP_PORT"] = str(urlsplit(origin).port)
        profile["httpPort"] = urlsplit(origin).port
    else:
        if urlsplit(origin).port is not None:
            raise ValueError(t("LAN and public gateway currently use standard HTTPS port 443"))
        compose_values["MK8DX_DOMAIN"] = urlsplit(origin).hostname
    new = [json.dumps(profile, indent=2).encode() + b"\n",
           "".join(dotenv(api)).encode(), json.dumps(operator, indent=2).encode() + b"\n",
           json.dumps(public_client(origin), indent=2).encode() + b"\n",
           "".join(dotenv(compose_values)).encode()]
    replace_group(paths, new)
    print(t("Origin saved. Restart API/Web through the installation command and reconnect clients."))


def change_smtp(state):
    state = safe_state_dir(state, existing=True)
    paths = [state / name for name in (PROFILE, SECRET, "api.env", "operator.json")]
    profile = json.loads(paths[0].read_text(encoding="utf-8"))
    if profile["route"] == "A1":
        raise ValueError(t("A1 uses local Mailpit; choose A2/B1 with a separate profile for real users"))
    secrets_data = json.loads(paths[1].read_text(encoding="utf-8"))
    api = read_dotenv(paths[2])
    operator = json.loads(paths[3].read_text(encoding="utf-8"))
    smtp = profile["smtp"]
    print(t("Press Enter to keep each existing public value. Password stays hidden and is never printed."))
    host = input(f"SMTP host [{smtp['host']}]: ").strip() or smtp["host"]
    port = int(input(f"SMTP implicit-TLS port [{smtp['port']}]: ").strip() or smtp["port"])
    username = input(f"SMTP login [{smtp['username']}]: ").strip() or smtp["username"]
    from_address = input(f"Authorized sender [{smtp['fromAddress']}]: ").strip() or smtp["fromAddress"]
    entered_password = getpass.getpass("New SMTP password (Enter keeps current): ")
    password = entered_password or secrets_data["MK8DX_HOSTED_SMTP_PASSWORD"]
    if port != 465 or not host or " " in host or not username or " " in username or "@" not in from_address or not password:
        raise ValueError(t("SMTP needs host, port 465 implicit TLS, login, authorized sender and password"))
    smtp.update({"host": host, "port": port, "secure": True, "username": username, "fromAddress": from_address})
    updates = {"MK8DX_HOSTED_SMTP_HOST": host, "MK8DX_HOSTED_SMTP_PORT": str(port),
               "MK8DX_HOSTED_SMTP_SECURE": "true", "MK8DX_HOSTED_SMTP_USERNAME": username,
               "MK8DX_HOSTED_SMTP_FROM_ADDRESS": from_address}
    api.update(updates)
    api.pop("MK8DX_HOSTED_SMTP_PASSWORD", None)
    api["MK8DX_HOSTED_SMTP_PASSWORD_BASE64"] = base64.b64encode(password.encode("utf-8")).decode("ascii")
    operator.update(updates)
    operator.pop("MK8DX_HOSTED_SMTP_PASSWORD_BASE64", None)
    operator["MK8DX_HOSTED_SMTP_PASSWORD"] = password
    secrets_data["MK8DX_HOSTED_SMTP_PASSWORD"] = password
    replace_group(paths, [json.dumps(profile, indent=2).encode() + b"\n",
                          json.dumps(secrets_data, indent=2).encode() + b"\n",
                          "".join(dotenv(api)).encode(), json.dumps(operator, indent=2).encode() + b"\n"])
    print(t("SMTP configuration saved privately. Run apply to recreate API/Web without resetting data."))


WORLD_RECORD_REFRESH = "MK8DX_HOSTED_WORLD_RECORD_REFRESH"
APP_LINKS = "MK8DX_HOSTED_ANDROID_APP_LINK_SHA256_JSON"
FINGERPRINT = re.compile(r"^[0-9A-F]{2}(?::[0-9A-F]{2}){31}$")


def app_link_fingerprints(value):
    """'none' or 1-4 comma-separated SHA-256 certificate fingerprints (AB:CD:..., as keytool prints them)."""
    if value.strip().lower() == "none":
        return []
    fingerprints = [part.strip().upper() for part in value.split(",") if part.strip()]
    if not 1 <= len(fingerprints) <= 4 or len(set(fingerprints)) != len(fingerprints) or \
            not all(FINGERPRINT.match(part) for part in fingerprints):
        raise ValueError("Give 1-4 SHA-256 signing certificate fingerprints like AB:CD:...:EF, or 'none'")
    return fingerprints


def change_site_settings(state, world_records=None, app_links=None):
    """Optional site settings in the operator profile; unset means the public default (both off).

    world_records: "on" lets the API import the World Records from the public MKWRS pages once a day;
    "off" (default) keeps the reviewed reference snapshot. Not on the offline LAN route.
    app_links: Android App Link certificate fingerprints, or "none". Applies where the API serves the
    website itself (A3, B2); Docker routes serve the committed file from the gateway image.
    """
    state = safe_state_dir(state, existing=True)
    if world_records is None and app_links is None:
        raise ValueError("Choose --world-records on|off and/or --android-app-links FINGERPRINTS|none")
    profile = json.loads((state / PROFILE).read_text(encoding="utf-8"))
    route = profile["route"]
    native = route in ("A3", "B2")
    names = [PROFILE, "operator.json"] + ([] if native else ["api.env"])
    paths = [state / name for name in names]
    operator = json.loads(paths[1].read_text(encoding="utf-8"))
    api = None if native else read_dotenv(paths[2])
    updates = {}
    settings = dict(profile.get("siteSettings") or {})
    if world_records is not None:
        if world_records not in ("on", "off"):
            raise ValueError("--world-records is on or off")
        if world_records == "on" and route == "A2_OFFLINE":
            raise ValueError("The offline LAN route makes no internet requests; World Records stay as installed")
        settings["worldRecordRefresh"] = world_records == "on"
        updates[WORLD_RECORD_REFRESH] = "true" if world_records == "on" else None
    if app_links is not None:
        fingerprints = app_link_fingerprints(app_links)
        if fingerprints and not native:
            raise ValueError("Android App Links are configurable on A3 and B2, where the API serves the website; "
                             "Docker routes serve the committed assetlinks.json")
        settings["androidAppLinkSha256"] = fingerprints
        updates[APP_LINKS] = json.dumps(fingerprints) if fingerprints else None
    for name, value in updates.items():
        for target in (operator,) if api is None else (operator, api):
            if value is None:
                target.pop(name, None)
            else:
                target[name] = value
    profile["siteSettings"] = {key: value for key, value in settings.items() if value}
    if not profile["siteSettings"]:
        del profile["siteSettings"]
    new = [json.dumps(profile, indent=2).encode() + b"\n", json.dumps(operator, indent=2).encode() + b"\n"]
    if api is not None:
        new.append("".join(dotenv(api)).encode())
    replace_group(paths, new)
    print("Site settings saved. " + ("B2: run passenger-config, then restart the Node.js app. A3: restart MK8DX."
                                     if native else "Run apply to recreate the API without resetting data."))


def change_admin_email(state, email):
    if not email or "@" not in email or " " in email or "\n" in email:
        raise ValueError(t("Enter one valid-looking admin email"))
    path = safe_state_dir(state, existing=True) / PROFILE
    profile = json.loads(path.read_text(encoding="utf-8"))
    profile["adminEmail"] = email
    replace_group([path], [json.dumps(profile, indent=2).encode() + b"\n"])
    print(t("Target email saved. First sign in and verify it, then run the separate admin action."))


def lan_address(value):
    address = ipaddress.IPv4Address(value)
    if not address.is_private or address.is_loopback or address.is_unspecified:
        raise ValueError(t("Use the host's actual private IPv4 address"))
    return str(address)


def change_lan_address(state, value):
    state = safe_state_dir(state, existing=True)
    address = lan_address(value)
    paths = [state / PROFILE, state / "compose.env"]
    profile = json.loads(paths[0].read_text(encoding="utf-8"))
    if profile["route"] != "A2":
        raise ValueError(t("This action applies only to A2"))
    compose_values = read_dotenv(paths[1])
    profile["bindAddress"] = address
    compose_values["MK8DX_BIND_ADDRESS"] = address
    replace_group(paths, [json.dumps(profile, indent=2).encode() + b"\n", "".join(dotenv(compose_values)).encode()])
    print(t("LAN bind address saved; run apply to restart the gateway on that interface. Update client name mappings too."))


def move_offline_address(state, value):
    """A2 offline on a new LAN address (ADR-0223): same root CA, new signer, setup page and origin.

    Call with the gateway stopped. Devices keep trusting the root; they open the new address and
    sign in again, and paired apps pair again (their saved origin is the old address)."""
    state = safe_state_dir(state, existing=True)
    address = lan_address(value)
    names = (PROFILE, "api.env", "operator.json", PUBLIC, "compose.env")
    paths = [state / name for name in names]
    profile = json.loads(paths[0].read_text(encoding="utf-8"))
    if profile["route"] != "A2_OFFLINE":
        raise ValueError(t("This action applies only to A2 offline"))
    if profile["bindAddress"] == address:
        return False
    origin = f"https://{address}"
    api = read_dotenv(paths[1])
    operator = json.loads(paths[2].read_text(encoding="utf-8"))
    public = json.loads(paths[3].read_text(encoding="utf-8"))
    compose_values = read_dotenv(paths[4])
    profile["origin"], profile["bindAddress"] = origin, address
    for target in (api, operator):
        target["MK8DX_HOSTED_AUTH_BASE_URL"] = origin
        target["MK8DX_HOSTED_AUTH_TRUSTED_ORIGINS_JSON"] = json.dumps([origin])
    public["websiteOrigin"] = origin
    for name in ("MK8DX_DOMAIN", "MK8DX_LAN_IP", "MK8DX_BIND_ADDRESS"):
        compose_values[name] = address
    from tooling.offline_lan_ca_lifecycle import move_signer
    old_ip = json.loads((state / "offline-ca" / "metadata.json").read_text(encoding="utf-8"))["lanIp"]
    move_signer(state, address)
    try:
        replace_group(paths, [json.dumps(profile, indent=2).encode() + b"\n", "".join(dotenv(api)).encode(),
                              json.dumps(operator, indent=2).encode() + b"\n",
                              json.dumps(public, indent=2).encode() + b"\n", "".join(dotenv(compose_values)).encode()])
    except Exception:
        move_signer(state, old_ip)  # keep the signer and the configuration on one address
        raise
    return True


def move_offline_installation(state, value, qa_offline_candidate=False):
    """Stop the gateway, move to the new address, allow it on the network and start again."""
    if not qa_offline_candidate:
        raise ValueError(t("A2 offline is not yet qualified for general use; a QA host passes --qa-offline-candidate"))
    state = safe_state_dir(state, existing=True)
    run_compose(state, "stop", "web")
    try:
        changed = move_offline_address(state, value)
    except Exception:
        run_compose(state, "up", "-d", "--no-build", "web")
        raise
    print(t("Network: {0}", prepare_offline_network(state)))
    services = tuple(s for s in route_services("A2_OFFLINE") if s != "mysql")
    run_compose(state, "up", "-d", "--wait", "--no-build", "--force-recreate", *services)
    status(state)
    addresses = offline_addresses(state)
    print((t("Moved to the new address.") if changed else t("Address unchanged.")) + " " +
          t("Phones and other PCs open {0} and sign in again; paired apps pair again.", addresses['phoneSetup']))
    print(t("Website: {0}", addresses['website']))


ROOT = Path(__file__).resolve().parent.parent

# The console setup question, in plain words. A package offers only the routes it can install.
ROUTE_CHOICES = {
    "A1": "Try MK8DX on this computer only (Docker; sign-in mail stays on this computer)",
    "A2": "Home or club network with your own mail server (advanced; for most homes and clubs use the "
          "mk8dx-a2 package, which needs no mail server)",
    "A2O": "Home or club network without internet (the mk8dx-a2 package opens this setup in your browser)",
    "B1": "Public website on your own server (a VPS with Docker, your own domain and a mail provider)",
    "A3": "This Windows computer without Docker (XAMPP and Node.js)",
    "B2": "Public website on shared hosting with Node.js and MariaDB",
}


def package_routes(root=ROOT):
    """The routes this folder can install: a Docker host package, a package without Docker, or a source
    checkout (everything)."""
    docker = (root / "compose.yaml").is_file()
    native = (root / "Start-MK8DX-No-Docker.cmd").is_file()
    packaged = (root / "PACKAGE_MANIFEST.json").is_file()
    if packaged and native and not docker:
        return ["A3", "B2"]
    if packaged and docker:
        try:
            lan = json.loads((root / "images" / "images.json").read_text(encoding="utf-8")).get("qaOfflineCandidate") is True
        except (OSError, ValueError):
            lan = False
        return (["A2O"] if lan else []) + ["A1", "A2", "B1"]
    return ["A1", "A2", "A2O", "B1", "A3", "B2"]


def compose_command(state):
    state = safe_state_dir(state, existing=True)
    container_readable(state)
    profile = json.loads((state / PROFILE).read_text(encoding="utf-8"))
    values = read_dotenv(state / "compose.env")
    if values["MK8DX_PROJECT_NAME"] != profile["project"] or values["MK8DX_STATE_DIR"] != state.as_posix():
        raise ValueError(t("Saved profile and Compose path/project disagree"))
    route = profile["route"]
    suffix = {"A1": "compose.local.yaml", "A2": "compose.lan.yaml",
              "A2_OFFLINE": "compose.offline-lan.yaml", "B1": "compose.production.yaml"}[route]
    return ["docker", "compose", "--env-file", str(state / "compose.env"), "-f", str(ROOT / "compose.yaml"),
            "-f", str(ROOT / suffix), "-f", str(ROOT / "compose.images.yaml")]


def run_compose(state, *parts):
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "MK8DX_"))}
    command = compose_command(state)
    route = json.loads((safe_state_dir(state, existing=True) / PROFILE).read_text(encoding="utf-8"))["route"]
    arguments = list(parts)
    if route == "A2_OFFLINE" and arguments and arguments[0] in ("up", "run"):
        arguments[1:1] = ["--pull", "never"]
    subprocess.run(command + arguments, cwd=ROOT, env=clean_env, check=True)


# Caddy keeps managed leaf certificates in persistent storage. Replacing the
# intermediate and restarting Web alone leaves the old leaf chain in service.
# These commands touch only this installation's exact IP leaf directory while
# Web is stopped; the rest of Caddy's persistent storage stays intact.
_LEAF_QUARANTINE = r'''set -eu
ip="$1"; token="$2"
base=/data/caddy/certificates/mk8dx_offline
source="$base/$ip"
backup="/data/caddy/offline-ca-leaf-quarantine/$token"
test ! -e "$backup"
test ! -L "$backup"
if test -d "$source"; then
  test ! -L "$source"
  for extension in crt key json; do
    test -f "$source/$ip.$extension"
    test ! -L "$source/$ip.$extension"
  done
  test "$(find "$source" -mindepth 1 -maxdepth 1 | wc -l)" -eq 3
  mkdir -p /data/caddy/offline-ca-leaf-quarantine
  mv "$source" "$backup"
fi'''

_LEAF_RESTORE = r'''set -eu
ip="$1"; token="$2"
source="/data/caddy/certificates/mk8dx_offline/$ip"
backup="/data/caddy/offline-ca-leaf-quarantine/$token"
if test -d "$backup"; then
  test ! -L "$backup"
  if test -d "$source"; then
    test ! -L "$source"
    for extension in crt key json; do
      test -f "$source/$ip.$extension"
      test ! -L "$source/$ip.$extension"
    done
    test "$(find "$source" -mindepth 1 -maxdepth 1 | wc -l)" -eq 3
    rm "$source/$ip.crt" "$source/$ip.key" "$source/$ip.json"
    rmdir "$source"
  fi
  mv "$backup" "$source"
fi'''

_LEAF_CLEANUP = r'''set -eu
ip="$1"; token="$2"
backup="/data/caddy/offline-ca-leaf-quarantine/$token"
if test -d "$backup"; then
  test ! -L "$backup"
  for extension in crt key json; do
    test -f "$backup/$ip.$extension"
    test ! -L "$backup/$ip.$extension"
  done
  test "$(find "$backup" -mindepth 1 -maxdepth 1 | wc -l)" -eq 3
  rm "$backup/$ip.crt" "$backup/$ip.key" "$backup/$ip.json"
  rmdir "$backup"
fi'''


def leaf_storage(state, script, ip, token):
    from tooling.offline_lan_ca import private_lan_ip
    if str(private_lan_ip(ip)) != ip or not re.fullmatch(r"[0-9a-f]{16}", token):
        raise ValueError(t("Invalid offline leaf maintenance target"))
    run_compose(state, "run", "-T", "--rm", "--no-deps", "--entrypoint", "sh", "web",
                "-ec", script, "sh", ip, token)


def verify_rotated_leaf(state, ip):
    """Check the exact HTTPS leaf and stored chain against the new signer."""
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import ec

    state = safe_state_dir(state, existing=True)
    root_path = state / "offline-ca/serving/root.pem"
    signer = x509.load_pem_x509_certificate(
        (state / "offline-ca/serving/intermediate.pem").read_bytes())
    context = ssl.create_default_context(cafile=str(root_path))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=context))
    response = opener.open(f"https://{ip}/health/ready", timeout=15)
    with response:
        if response.status != 200:
            raise RuntimeError(t("Offline gateway readiness did not return 200"))
    with socket.create_connection((ip, 443), timeout=15) as connection:
        with context.wrap_socket(connection, server_hostname=ip) as tls:
            served = x509.load_der_x509_certificate(tls.getpeercert(binary_form=True))
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "MK8DX_"))}
    stored = subprocess.check_output(compose_command(state) + ["exec", "-T", "web", "cat",
        f"/data/caddy/certificates/mk8dx_offline/{ip}/{ip}.crt"], cwd=ROOT, env=clean_env)
    chains = [x509.load_pem_x509_certificate(item) for item in
              re.findall(rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", stored, re.S)]
    if len(chains) != 2 or chains[0] != served or chains[1] != signer:
        raise RuntimeError(t("Offline gateway still serves an old or unexpected certificate chain"))
    signer.public_key().verify(served.signature, served.tbs_certificate_bytes,
                               ec.ECDSA(served.signature_hash_algorithm))


OFFLINE_GATED = ("setup", "start", "apply", "upgrade", "admin", "update-package")
PACKAGE_RECORD = "package.json"


def package_images():
    """The images (and revision) this package ships, or None for a source checkout."""
    packaged = ROOT / "images" / "images.json"
    if not packaged.is_file():
        return None
    tags = json.loads(packaged.read_text(encoding="utf-8"))
    return {"api": tags["api"], "web": tags["web"], "revision": tags.get("revision")}


def revision_number(revision):
    """A comparable key for a package revision, or None when it cannot be ordered.

    QA builds are numbered rN; GitHub releases carry their tag, vX.Y.Z or vX.Y.Z-rc.N (a release
    candidate sorts before its release). Only keys of the same kind are compared with each other.
    """
    match = re.fullmatch(r"r(\d+)", revision or "")
    if match:
        return ("qa", int(match.group(1)))
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", revision or "")
    if match:
        major, minor, patch, rc = match.groups()
        return ("release", int(major), int(minor), int(patch), int(rc) if rc is not None else float("inf"))
    return None


def installed_package(state):
    """What an installation runs now: its compose images, and the package revision when one was recorded."""
    state = Path(state)
    values = read_dotenv(state / "compose.env")
    record = state / PACKAGE_RECORD
    revision = json.loads(record.read_text(encoding="utf-8")).get("revision") if record.is_file() else None
    return {"api": values.get("MK8DX_API_IMAGE"), "web": values.get("MK8DX_WEB_IMAGE"), "revision": revision}


def update_offer(state):
    """Whether this package is a different (newer) build than the installation runs. A known older
    revision is refused: its migration catalog cannot describe the newer database."""
    shipped = package_images()
    if shipped is None:
        return {"available": False}
    running = installed_package(state)
    new, old = revision_number(shipped["revision"]), revision_number(running["revision"])
    comparable = new is not None and old is not None and new[0] == old[0]
    older = comparable and new < old
    # A newer package is an update even with the same images: its launcher, wizard and guide are new, and the
    # scheduled tasks and the shortcut must move to its folder (owner 11-11, r20 -> r21 offered nothing).
    newer = comparable and new > old
    differs = (running["api"], running["web"]) != (shipped["api"], shipped["web"]) or newer
    return {"available": differs and not older, "olderPackage": differs and older,
            "from": running["revision"], "to": shipped["revision"]}


def record_package(state):
    """Remember which package revision this installation runs (shown and compared at the next update)."""
    shipped = package_images()
    if shipped is None:
        return
    path = Path(state) / PACKAGE_RECORD
    content = json.dumps({"schemaVersion": "mk8dx.installed-package.v1", **shipped}, indent=2) + "\n"
    if path.is_file():
        replace_group([path], [content.encode("utf-8")])
    else:
        write_new(path, content)


def refresh_offline_setup_page(state):
    """A2 offline: the /setup page in this package's languages (see offline_lan_ca.refresh_setup_page)."""
    from tooling.offline_lan_ca import refresh_setup_page
    if refresh_setup_page(Path(state)):
        print(t("The page phones and other PCs open first is updated to this package."))


def use_package_images(state):
    """Point the installation at this package's images; returns the previous compose values for a rollback."""
    shipped = package_images()
    if shipped is None:
        raise ValueError(t("Only a host package can update an installation"))
    for image in (shipped["api"], shipped["web"]):
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode != 0:
            raise RuntimeError(t("This package's image {0} is not loaded; start the package with its start file", image))
    path = Path(state) / "compose.env"
    before = path.read_bytes()
    values = read_dotenv(path)
    values["MK8DX_API_IMAGE"], values["MK8DX_WEB_IMAGE"] = shipped["api"], shipped["web"]
    replace_group([path], ["".join(dotenv(values)).encode("utf-8")])
    return before


def route_services(route):
    """Long-running Compose services of a route (offline LAN adds the loopback host page)."""
    return {"A1": ("mysql", "mailpit", "api", "web"),
            "A2_OFFLINE": ("mysql", "api", "web", "host-admin")}.get(route, ("mysql", "api", "web"))


def _powershell(script, *, elevated=False, timeout=180):
    if elevated:
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        script = ("$p = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -Wait -PassThru "
                  f"-ArgumentList '-NoProfile','-EncodedCommand','{encoded}'; exit $p.ExitCode")
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, timeout=timeout, check=False)


def offline_rule_name(ip):
    """One rule per host address, so reinstalling or updating never asks again."""
    return "MK8DX-A2-offline-" + ip


def _rule_probe(ip):
    # Any enabled MK8DX A2 rule (also an older per-project name) for this exact address counts.
    return (f"$i = (Get-NetIPAddress -IPAddress '{ip}' -ErrorAction Stop).InterfaceIndex;"
            "$c = (Get-NetConnectionProfile -InterfaceIndex $i -ErrorAction Stop).NetworkCategory;"
            "$r = [bool](Get-NetFirewallRule -Name 'MK8DX-A2-offline-*' -ErrorAction SilentlyContinue | "
            f"Where-Object {{ $_.Enabled -eq 'True' -and (($_ | Get-NetFirewallAddressFilter).LocalAddress -contains '{ip}') }});"
            "Write-Output \"$c|$r\"")


def offline_network_state(state):
    """(category, rule_exists) for the installation's LAN address; no elevation."""
    profile = json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))
    ip = profile["bindAddress"]
    probe = _powershell(_rule_probe(ip), timeout=60)
    category, _, exists = probe.stdout.strip().partition("|")
    if probe.returncode != 0 or not category:
        raise ValueError(t("The address {0} is not active on this computer; reconnect it or use change-lan-address", ip))
    return category, exists == "True"


def prepare_offline_network(state):
    """One UAC confirmation: mark this home network Private (if Public) and allow 80/443 for it.

    Used by the setup wizard, where the person explicitly chose 'make this home network
    private and allow MK8DX'. A Domain network is never changed. Linux/macOS: see host_platform.lan_firewall."""
    if sys.platform != "win32":
        from tooling import host_platform
        return host_platform.lan_firewall(json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))["bindAddress"])
    category, exists = offline_network_state(state)
    if category == "Private" and exists:
        return "present"
    if category not in ("Private", "Public"):
        raise ValueError(t("The network is '{0}'; ask its administrator to allow TCP 80/443", category))
    profile = json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))
    ip = profile["bindAddress"]
    rule = offline_rule_name(ip)
    script = ""
    if category == "Public":
        script += (f"$i = (Get-NetIPAddress -IPAddress '{ip}' -ErrorAction Stop).InterfaceIndex;"
                   "Set-NetConnectionProfile -InterfaceIndex $i -NetworkCategory Private -ErrorAction Stop;")
    if not exists:
        script += (f"New-NetFirewallRule -Name '{rule}' -DisplayName 'MK8DX A2 offline (HTTP/HTTPS {ip})' "
                   f"-Direction Inbound -Action Allow -Protocol TCP -LocalPort 80,443 -LocalAddress '{ip}' "
                   "-Profile Private | Out-Null")
    result = _powershell("$ErrorActionPreference='Stop';" + script, elevated=True)
    if result.returncode != 0:
        raise ValueError(t("Windows did not allow the change (the permission prompt was declined or failed)"))
    return "created"


def ensure_offline_firewall(state):
    """Open TCP 80/443 on the selected LAN address for the Windows Private profile only (ADR-0223).

    Refuses when that network is not marked Private; creating the rule asks one UAC
    confirmation. An existing rule of this installation is left as it is."""
    if sys.platform != "win32":
        from tooling import host_platform
        return host_platform.lan_firewall(json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))["bindAddress"])
    profile = json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))
    ip = profile["bindAddress"]
    rule = offline_rule_name(ip)
    probe = _powershell(_rule_probe(ip), timeout=60)
    category, _, exists = probe.stdout.strip().partition("|")
    if probe.returncode != 0 or not category:
        raise ValueError(t("The address {0} is not active on this computer; reconnect it or use change-lan-address", ip))
    if category != "Private":
        raise ValueError(t("The network of {0} is '{1}', not Private. In Windows Settings > Network & internet, "
                           "open this network and choose 'Private network', then run this step again", ip, category))
    if exists == "True":
        return "present"
    created = _powershell(
        f"New-NetFirewallRule -Name '{rule}' -DisplayName 'MK8DX A2 offline (HTTP/HTTPS {ip})' -Direction Inbound "
        f"-Action Allow -Protocol TCP -LocalPort 80,443 -LocalAddress '{ip}' -Profile Private | Out-Null", elevated=True)
    if created.returncode != 0:
        raise ValueError(t("The firewall rule was not created (the Windows permission prompt was declined or failed). "
                           "Phones and other PCs cannot reach this host until this step succeeds"))
    return "created"


def offline_addresses(state):
    profile = json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))
    host_port = read_dotenv(Path(state) / "compose.env")["MK8DX_OFFLINE_HOST_PORT"]
    return {"hostPage": f"http://127.0.0.1:{host_port}/", "phoneSetup": f"http://{profile['bindAddress']}/setup",
            "website": profile["origin"]}


def _compose_rows(output):
    """Rows of `docker compose ps --format json`: one JSON array, or one JSON object per line (older Compose)."""
    text = output.strip()
    if not text:
        return []
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def images_behind_package(state):
    """Services whose existing container runs another image than this package would start (#197).

    A host package's Compose files name its own images, so `start` from a newer package folder would run
    the new version on the installation without the checked backup and the database updates that the
    update (`upgrade`) does first; a newer MySQL also upgrades the data files for good. Only a host
    package is checked: a source checkout builds its own images under fixed names."""
    if not (ROOT / "PACKAGE_MANIFEST.json").is_file():
        return []
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "MK8DX_"))}
    command = compose_command(state)
    config = subprocess.run(command + ["config", "--format", "json"], cwd=ROOT, env=clean_env, check=True,
                            capture_output=True, text=True).stdout
    wanted = {name: service.get("image") for name, service in json.loads(config).get("services", {}).items()}
    running = subprocess.run(command + ["ps", "--all", "--format", "json"], cwd=ROOT, env=clean_env, check=True,
                             capture_output=True, text=True).stdout

    def inspect(*arguments):
        result = subprocess.run(["docker", *arguments], capture_output=True, text=True, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    behind = set()
    # Only the services the update exists for: the database and the API whose migrations it applies. Other
    # services (the gateway, Mailpit) may change their image freely at a start. Compared by image ID: `ps`
    # shows a bare ID once the container's tag points elsewhere.
    for row in _compose_rows(running):
        service = row.get("Service")
        if service not in ("mysql", "api") or not wanted.get(service) or not row.get("ID"):
            continue
        package_id = inspect("image", "inspect", "--format", "{{.Id}}", wanted[service])
        container_id = inspect("container", "inspect", "--format", "{{.Image}}", row["ID"])
        if package_id and container_id and package_id != container_id:
            behind.add(service)
    return sorted(behind)


def run_migrations(state, *, fresh):
    """Database updates and reference data with the migration login: the `migrate` service alone mounts it."""
    service = "migrate" if separate_accounts(state) else "api"
    run_compose(state, "run", "--rm", "--no-deps", service, "sh", "/app/operator-command.sh",
                "dist/composition/migration-apply-main.js", "--migration-catalog",
                "/app/infrastructure/mysql/migration-catalog-v1.json", "--confirm-database", "mk8dx",
                "--fresh-empty-database" if fresh else "--backup-verified")
    run_compose(state, "run", "--rm", "--no-deps", service, "sh", "/app/operator-command.sh",
                "dist/composition/reference-seed-main.js", "--staff-seed",
                "/app/infrastructure/mysql/reference/nintendo-staff-v1.json", "--world-record-seed",
                "/app/infrastructure/mysql/reference/world-records-v1.json")


ACCOUNT_FILES = (PROFILE, SECRET, "api.env", "operator.json")


def separate_database_accounts(state):
    """Give the API its runtime-only database login (MySQL must be running).

    A new installation already has both logins: this creates (or repairs) the `mk8dx_runtime` account. An
    installation made before this release ran the API with `mk8dx_app`; that login stays exactly as it is
    and becomes the migration login, so access is never lost. Returns the previous files for a rollback
    when it moved the API to the new login, else None. No password is printed."""
    state = Path(state)
    command = compose_command(state)
    if separate_accounts(state):
        password = json.loads((state / SECRET).read_text(encoding="utf-8"))["MK8DX_HOSTED_MYSQL_PASSWORD"]
        accounts.docker_root_sql(command, ROOT, accounts.docker_runtime_sql(password), password)
        return None
    paths = [state / name for name in ACCOUNT_FILES]
    previous = [path.read_bytes() for path in paths]
    profile, secret_values = json.loads(previous[0]), json.loads(previous[1])
    api_text, operator = previous[2].decode("utf-8"), json.loads(previous[3])
    compose = read_dotenv(state / "compose.env")
    api = read_dotenv(state / "api.env")
    migration_user, migration_password = compose["MK8DX_DATABASE_USER"], compose["MK8DX_DATABASE_PASSWORD"]
    if (api.get("MK8DX_HOSTED_MYSQL_USER") != migration_user or
            api.get("MK8DX_HOSTED_MYSQL_PASSWORD") != migration_password or
            operator.get("MK8DX_HOSTED_MYSQL_PASSWORD") != migration_password or
            secret_values.get("MK8DX_HOSTED_MYSQL_PASSWORD") != migration_password):
        raise ValueError(t("The saved database logins disagree; nothing was changed"))
    runtime_password = accounts.new_password()
    accounts.docker_root_sql(command, ROOT, accounts.docker_runtime_sql(runtime_password), runtime_password)
    connection = {"MK8DX_HOSTED_MYSQL_HOST": "mysql", "MK8DX_HOSTED_MYSQL_PORT": "3306",
                  "MK8DX_HOSTED_MYSQL_DATABASE": compose.get("MK8DX_DATABASE", "mk8dx"),
                  "MK8DX_HOSTED_MYSQL_USER": migration_user, "MK8DX_HOSTED_MYSQL_PASSWORD": migration_password}
    for name, value in (("MK8DX_HOSTED_MYSQL_USER", accounts.RUNTIME_USER),
                        ("MK8DX_HOSTED_MYSQL_PASSWORD", runtime_password)):
        api_text = accounts.set_dotenv_value(api_text, name, value)
        operator[name] = value
    secret_values["MK8DX_HOSTED_MYSQL_PASSWORD"] = runtime_password
    secret_values[accounts.MIGRATION_PASSWORD] = migration_password
    profile["databaseAccounts"] = {"runtime": accounts.RUNTIME_USER, "migration": migration_user}
    write_json(state / accounts.MIGRATION_FILE,
               accounts.migration_settings(connection, migration_user, migration_password))
    try:
        replace_group(paths, [json.dumps(profile, indent=2, ensure_ascii=False).encode() + b"\n",
                              json.dumps(secret_values, indent=2, ensure_ascii=False).encode() + b"\n",
                              api_text.encode("utf-8"), json.dumps(operator, indent=2).encode() + b"\n"])
    except Exception:
        (state / accounts.MIGRATION_FILE).unlink(missing_ok=True)
        raise
    container_readable(state)
    print(t("The website now uses its own database account, which can only read and write data; database "
            "updates keep the existing account."))
    return previous


def restore_single_account(state, previous):
    """Rollback of separate_database_accounts: the API's previous login and files, byte for byte."""
    state = Path(state)
    replace_group([state / name for name in ACCOUNT_FILES], previous)
    (state / accounts.MIGRATION_FILE).unlink(missing_ok=True)
    container_readable(state)


def start_with_accounts(state, previous, *arguments):
    """Start the new containers; when this update moved the API to its new login and it does not become
    healthy, go back to the previous login (which still works) and start again."""
    if previous is None:
        run_compose(state, *arguments)
        return
    waited = [arguments[0], *(() if "--wait" in arguments else ("--wait",)), *arguments[1:]]
    try:
        run_compose(state, *waited)
    except (subprocess.CalledProcessError, OSError) as error:
        restore_single_account(state, previous)
        run_compose(state, *arguments)
        raise RuntimeError(t("The website did not start with its new database account ({0}); it uses the "
                             "previous account again and your data is unchanged.", error)) from error


def step_up_address(profile, email=None):
    """The account for step-up-link: --admin-email, else the installation's administrator address.

    step-up-link is the break-glass for the fresh e-mail confirmation (step-up) when this installation cannot
    send e-mail. It runs on the server only, with the private operator settings; access to this host is the
    authentication and there is no HTTP route for it. The person first presses Send the link on the website or
    in the app; the command then prints a new single-use link for that one pending request, which is confirmed
    exactly like the e-mailed link and audited (backend/api/src/security/step-up-operator-main.ts)."""
    if profile.get("route") == "A2_OFFLINE":
        raise ValueError(t("An offline LAN installation sends no e-mail and asks for no e-mail confirmation"))
    address = (email or profile.get("adminEmail") or "").strip()
    if not address or "@" not in address or any(c.isspace() for c in address):
        raise ValueError(t("Name the account with --admin-email <sign-in address>"))
    return address


def operate(state, action, backup_output=None, user_account_id=None, force_ca_rotation=False,
            qa_offline_candidate=False, email=None):
    route = json.loads((safe_state_dir(state, existing=True) / PROFILE).read_text(encoding="utf-8"))["route"]
    if route == "A2_OFFLINE" and action in OFFLINE_GATED and not qa_offline_candidate:
        raise ValueError(t("A2 offline is not yet qualified for general use (fail-closed until its acceptance passes). "
                           "Only a disposable QA host may continue with --qa-offline-candidate"))
    if action in ("start", "apply") and route != "A2_OFFLINE":
        behind = images_behind_package(state)
        if behind:
            raise ValueError(t("This package is a different version than your installation runs ({0}). Choose 7 "
                               "(update) first: it makes a checked backup and applies the database updates. Your "
                               "data is unchanged.", ', '.join(behind)))
    services = route_services(route)
    recreated = tuple(s for s in services if s not in ("mysql", "mailpit"))
    if action == "maintain-ca":
        if route != "A2_OFFLINE":
            raise ValueError(t("CA maintenance applies only to offline LAN"))
        status(state, allow_expired_signer=True)
        from tooling.offline_lan_ca_lifecycle import validate_signer, rotate_intermediate
        signer = validate_signer(state, allow_expired=True)
        due = datetime.fromisoformat(signer["rotationDueAt"])
        if due.tzinfo is None:
            raise ValueError(t("Offline CA rotation date lacks a timezone"))
        if not force_ca_rotation and datetime.now(timezone.utc) < due:
            print(t("Offline CA signer is not due for rotation"))
            return
        run_compose(state, "stop", "web")
        ip = json.loads((Path(state) / PROFILE).read_text(encoding="utf-8"))["bindAddress"]
        token = secrets.token_hex(8)
        try:
            rotate_intermediate(state)
            leaf_storage(state, _LEAF_QUARANTINE, ip, token)
            run_compose(state, "up", "-d", "--wait", "--no-build", "--force-recreate", "web")
            verify_rotated_leaf(state, ip)
        except Exception:
            # Restore the previous managed leaf, if one was moved, and bring
            # HTTPS back before surfacing the rotation error.
            run_compose(state, "stop", "web")
            try:
                leaf_storage(state, _LEAF_RESTORE, ip, token)
            finally:
                run_compose(state, "up", "-d", "--wait", "--no-build", "--force-recreate", "web")
            raise
        leaf_storage(state, _LEAF_CLEANUP, ip, token)
        status(state)
        print(t("Offline CA signer and served leaf rotated; HTTPS verified"))
        return
    if action == "host-unlock":
        if route != "A2_OFFLINE":
            raise ValueError(t("Host unlock applies only to the offline LAN route"))
        if user_account_id is not None and not re.fullmatch(
                r"user_account\.[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
                user_account_id):
            raise ValueError(t("Use one canonical UserAccount ID"))
        run_compose(state, "run", "-T", "--rm", "--no-deps", "host-admin", "node",
                    "dist/administration/offline-host-unlock-main.js",
                    *(["--bootstrap"] if user_account_id is None else ["--user-account-id", user_account_id]))
        return
    if action == "check":
        status(state)
        run_compose(state, "config", "--quiet")
        run_compose(state, "ps")
    elif action == "stop":
        run_compose(state, "stop")
    elif action == "apply":
        status(state)
        run_compose(state, "config", "--quiet")
        run_compose(state, "up", "-d", "--no-build", "--force-recreate", *recreated)
    elif action == "upgrade":
        if backup_output is None:
            raise ValueError(t("Upgrade requires --backup-output in a new private directory"))
        from lifecycle import backup, verify_backup
        if route == "A2_OFFLINE":
            # The encrypted offline backup uses the recovery code the setup wizard stored.
            from tooling.auto_backup import backup_with_stored_code
            backup_with_stored_code(Path(state), Path(backup_output))
        else:
            backup(state, backup_output)
        verify_backup(backup_output)
        run_compose(state, "up", "-d", "--wait", "--no-build", "mysql")
        previous = separate_database_accounts(state)
        run_migrations(state, fresh=False)
        start_with_accounts(state, previous, "up", "-d", "--no-build", "--force-recreate", *recreated)
        status(state)
        if route != "A2_OFFLINE":
            from tooling import scheduled_backup
            scheduled_backup.after_upgrade(state)
    elif action == "update-package":
        # A2 offline: this (newer) package takes over an installation. The caller made and verified the
        # encrypted backup first (the setup wizard, phase "backup"); nothing has changed before this point.
        if route != "A2_OFFLINE":
            raise ValueError(t("Package update applies to A2 offline; other routes use upgrade"))
        if backup_output is None or not Path(backup_output).is_dir():
            raise ValueError(t("Package update requires --backup-output naming the verified backup made just before"))
        from lifecycle import verify_backup
        verify_backup(backup_output)
        offer = update_offer(state)
        if offer.get("olderPackage"):
            raise ValueError(t("This package ({0}) is older than the installation ({1})", offer['to'], offer['from']))
        before = use_package_images(state)
        try:
            run_compose(state, "config", "--quiet")
            run_compose(state, "up", "-d", "--wait", "--no-build", "mysql")
        except Exception as error:
            # No migration ran on the new images yet: go back to the old ones exactly. A newer MySQL may
            # already have upgraded the data files, which the older one cannot open; then the verified
            # backup made just before restores everything (it is a logical dump).
            replace_group([Path(state) / "compose.env"], [before])
            raise RuntimeError(t("{0}. The previous version is selected again. If it does not start, restore the "
                                 "backup made just before: {1}", error, backup_output)) from error
        print(t("Applying database updates of the new version"))
        previous = separate_database_accounts(state)
        run_migrations(state, fresh=False)
        print(t("Starting the new version"))
        start_with_accounts(state, previous, "up", "-d", "--wait", "--no-build", "--force-recreate", *recreated)
        status(state)
        record_package(state)
        # An installation made before this package keeps its old /setup page until it is written again.
        refresh_offline_setup_page(state)
        print(t("Updated to package {0}", offer['to']) if offer.get('to') else t("Updated to the package of this folder"))
    elif action in ("setup", "start"):
        run_compose(state, "config", "--quiet")
        if action == "setup":
            run_compose(state, "up", "-d", "--wait", "--no-build", "mysql", *("mailpit",) if route == "A1" else ())
            separate_database_accounts(state)
            run_migrations(state, fresh=True)
        if route == "A2_OFFLINE":
            run_compose(state, "up", "-d", "--wait", "--no-build", *services)
            status(state)
            refresh_offline_setup_page(state)
            firewall = ensure_offline_firewall(state)
            addresses = offline_addresses(state)
            # Windows makes a Private-profile rule; Linux and macOS report the firewall state ("Network:",
            # with a manual command when ufw/firewalld is active), as the A2 manual describes.
            print(t("LAN firewall rule (Private profile, 80/443): {0}", firewall) if sys.platform == "win32"
                  else t("Network: {0}", firewall))
            print(t("Host page (only on this computer): {0}", addresses['hostPage']))
            print(t("Phones and other PCs first open: {0}", addresses['phoneSetup']))
            print(t("Website after trusting the certificate: {0}", addresses['website']))
            return
        run_compose(state, "up", "-d", "--no-build", *services)
        status(state)
        if action == "setup":
            from tooling import scheduled_backup
            scheduled_backup.after_setup(state)
    elif action == "admin" and route == "A2_OFFLINE":
        # No email in A2 offline: the administrator is created on the loopback host page,
        # which the one-time host unlock opens for this computer only.
        run_compose(state, "run", "-T", "--rm", "--no-deps", "host-admin", "node",
                    "dist/administration/offline-host-unlock-main.js",
                    *(["--bootstrap"] if user_account_id is None else ["--user-account-id", user_account_id]))
        print(t("Open on this computer: {0}", offline_addresses(state)['hostPage']))
    elif action == "step-up-link":
        address = step_up_address(json.loads((Path(state) / PROFILE).read_text(encoding="utf-8")), email)
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "MK8DX_"))}
        subprocess.run(compose_command(state) + ["run", "-T", "--rm", "--no-deps", "api", "sh",
                       "/app/operator-command.sh", "dist/security/step-up-operator-main.js",
                       "--email-stdin"], input=address + "\n", text=True, cwd=ROOT, env=clean_env, check=True)
    elif action == "admin":
        profile = json.loads((state / PROFILE).read_text(encoding="utf-8"))
        address = profile.get("adminEmail")
        if not address:
            raise ValueError(t("No admin email recorded; use --admin-email when initializing or configure it first"))
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "MK8DX_"))}
        subprocess.run(compose_command(state) + ["run", "-T", "--rm", "--no-deps", "api", "sh",
                       "/app/operator-command.sh", "dist/administration/installer-administrator-main.js",
                       "--email-stdin"], input=address + "\n", text=True, cwd=ROOT, env=clean_env, check=True)
    else:
        raise ValueError(t("Unknown installation action"))


def main():
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "wizard", "adopt", "status", "change-origin", "change-lan-address", "change-smtp", "set-admin-email", "setup", "start", "stop", "serve", "maintenance", "maintain-ca", "check", "check-database", "apply", "admin", "step-up-link", "host-unlock", "upgrade", "update-package", "backup", "verify-backup", "restore-new", "restore-local", "restore-wizard", "passenger-config", "database-accounts", "site-settings",
                                           "backup-run", "backup-schedule", "backup-unschedule", "backup-new-code", "backup-status",
                                           "backup-latest", "backup-open"])
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=["local", "lan", "offline-lan", "production", "xampp", "shared"], default="local")
    parser.add_argument("--domain", help="Production DNS name; HTTPS must reach this host")
    parser.add_argument("--smtp-host")
    parser.add_argument("--smtp-port", type=int, default=465)
    parser.add_argument("--smtp-user")
    parser.add_argument("--smtp-password-file", type=Path)
    parser.add_argument("--smtp-from")
    parser.add_argument("--origin", help="New exact external origin for change-origin")
    parser.add_argument("--world-records", choices=["on", "off"],
                        help="site-settings: daily World Records import from the public MKWRS pages (default off)")
    parser.add_argument("--android-app-links", metavar="SHA256[,SHA256]|none",
                        help="site-settings (A3, B2): signing certificate fingerprints of your own Android build")
    parser.add_argument("--admin-email", help="Email you will verify before the one-time administrator step; "
                        "step-up-link: the account to confirm (default: the installation's administrator)")
    parser.add_argument("--user-account-id", help="Existing offline administrator for host-unlock; omit during first bootstrap")
    parser.add_argument("--qa-offline-candidate", action="store_true",
                        help="Allow A2 offline setup/start on a disposable QA host before its acceptance (ADR-0223)")
    parser.add_argument("--force-ca-rotation", action="store_true",
                        help="Rotate the offline signer now, before its scheduled due date")
    parser.add_argument("--backup-output", type=Path, help="New private backup directory for upgrade")
    parser.add_argument("--lan-bind-address", help="Private IPv4 interface of the Windows LAN host")
    parser.add_argument("--db-host")
    parser.add_argument("--db-port", type=int, default=3306)
    parser.add_argument("--db-name")
    parser.add_argument("--db-user")
    parser.add_argument("--db-password-file", type=Path)
    # B2: the website's own database user with only SELECT, INSERT, UPDATE and DELETE (tooling/database_accounts.py).
    parser.add_argument("--runtime-db-user", help="B2 init/database-accounts: second, limited database user for the website")
    parser.add_argument("--runtime-db-password-file", type=Path, help="File holding that user's password")
    parser.add_argument("--undo", action="store_true", help="database-accounts (B2): use the single database user again")
    parser.add_argument("--backup-input", type=Path)
    # Automatic daily backups (tooling/scheduled_backup.py; A2 offline keeps tooling/auto_backup.py).
    parser.add_argument("--no-auto-backup", action="store_true",
                        help="wizard/init/setup: do not switch on the nightly automatic backup")
    parser.add_argument("--backup-root", type=Path, help="backup-schedule: folder for the automatic backups")
    parser.add_argument("--copy-to", help="backup-schedule: second folder (other drive, NAS) for a verified copy; '' clears it")
    parser.add_argument("--backup-time", help="backup-schedule: daily time HH:MM (default 03:15)")
    parser.add_argument("--keep-daily", type=int, help="backup-schedule: days to keep (default 14)")
    parser.add_argument("--keep-weekly", type=int, help="backup-schedule: weeks to keep after those (default 4)")
    parser.add_argument("--max-backup-mb", type=int, help="backup-schedule: total size bound (default 10240, B2 1024)")
    parser.add_argument("--encrypt-backups", action="store_true", help="backup-schedule: seal backups with a recovery code")
    parser.add_argument("--recovery-phrase-file", type=Path, help="backup-open: file holding the recovery code")
    parser.add_argument("--print-path", action="store_true", help="backup-latest: print only the folder path")
    parser.add_argument("--quiet", action="store_true", help="backup-run: print only failures")
    args = parser.parse_args()
    if args.action.startswith("backup-"):
        from tooling import scheduled_backup
        raise SystemExit(scheduled_backup.command(args.action, args))
    if args.force_ca_rotation and args.action != "maintain-ca":
        raise ValueError(t("--force-ca-rotation applies only to maintain-ca"))
    if args.action == "site-settings":
        change_site_settings(args.state_dir, args.world_records, args.android_app_links)
        return
    if args.action == "restore-local":
        from native_install import restore_local
        if not args.backup_input: raise SystemExit("Restore needs --backup-input")
        restore_local(args.backup_input, args.state_dir)
        return
    if args.action == "restore-wizard":
        from native_install import restore_wizard
        if not args.backup_input: raise SystemExit("Restore needs --backup-input")
        restore_wizard(args.backup_input, args.state_dir)
        return
    if args.action == "restore-new":
        from native_install import restore_new
        if not (args.backup_input and args.db_host and args.db_name and args.db_user and args.db_password_file):
            raise SystemExit("Restore needs --backup-input and new database host/name/user/password-file")
        restore_new(args.backup_input, args.state_dir, args.db_host, args.db_port, args.db_name,
                    args.db_user, args.db_password_file.read_text(encoding="utf-8").strip(), args.origin)
        return
    if args.action == "database-accounts":
        candidate = safe_state_dir(args.state_dir, existing=True) / PROFILE
        if json.loads(candidate.read_text(encoding="utf-8")).get("route") in ("A3", "B2"):
            from native_install import database_accounts
            database_accounts(args.state_dir, args.runtime_db_user,
                              args.runtime_db_password_file.read_text(encoding="utf-8").strip()
                              if args.runtime_db_password_file else None, undo=args.undo)
        else:
            # Docker routes: create (or repair) the website's runtime-only account now; MySQL must be running.
            # setup, upgrade and update-package do this themselves.
            separate_database_accounts(args.state_dir)
            status(args.state_dir)
        return
    native_route = None
    if args.action == "wizard":
        offered = package_routes()
        print(t("Where will MK8DX run?"))
        for code in offered:
            print(f"  {code:<4} {t(ROUTE_CHOICES[code])}")
        selected = ""
        while selected not in offered:
            try:
                selected = input(t("Type {0} or {1} and press Enter: ", ', '.join(offered[:-1]), offered[-1])).strip().upper().replace(" ", "")
            except EOFError:
                raise SystemExit(t("Setup cancelled before a choice was made; nothing was created.")) from None
            if selected not in offered:
                print(t("'{0}' is not one of the choices above.", selected))
        if selected in ("A3", "B2"):
            from native_install import wizard as native_wizard
            native_wizard(args.state_dir, selected, not args.no_auto_backup)
            return
        if selected not in ("A1", "A2", "A2O", "B1"):
            raise SystemExit("Choose exactly A1, A2, A2O, A3, B1 or B2")
        args.mode = {"A1": "local", "A2": "lan", "A2O": "offline-lan", "B1": "production"}[selected]
        native_route = selected
    if args.action == "init" and args.mode in ("xampp", "shared"):
        from native_install import create as native_create
        route = "A3" if args.mode == "xampp" else "B2"
        db_host = args.db_host or ("127.0.0.1" if route == "A3" else None)
        db_port = 18306 if route == "A3" and args.db_port == 3306 else args.db_port
        if not (db_host and args.db_name and args.db_user and args.db_password_file and args.admin_email):
            raise SystemExit("Native init needs database host/name/user/password-file and admin email; use wizard for guided input")
        native_create(args.state_dir, route,
                      "http://127.0.0.1:18090" if route == "A3" else f"https://{args.domain}",
                      args.admin_email, db_host, db_port, args.db_name, args.db_user,
                      args.db_password_file.read_text(encoding="utf-8").strip(),
                      args.smtp_host, args.smtp_port, args.smtp_user,
                      (args.smtp_password_file.read_text(encoding="utf-8").strip() if args.smtp_password_file else None),
                      args.smtp_from, runtime_user=args.runtime_db_user,
                      runtime_password=(args.runtime_db_password_file.read_text(encoding="utf-8").strip()
                                        if args.runtime_db_password_file else None))
        from tooling import scheduled_backup
        scheduled_backup.record_choice(args.state_dir, not args.no_auto_backup)
        return
    if args.action in ("status", "check", "check-database", "setup", "start", "serve", "maintenance", "admin", "step-up-link", "upgrade", "backup", "verify-backup", "passenger-config", "change-origin", "change-smtp", "set-admin-email", "stop"):
        candidate = safe_state_dir(args.state_dir, existing=True) / PROFILE
        if candidate.is_file() and json.loads(candidate.read_text(encoding="utf-8")).get("route") in ("A3", "B2"):
            from native_install import operate as native_operate, change_origin as native_origin, change_smtp as native_smtp
            if args.action == "stop":
                raise SystemExit(t("This installation runs without Docker. A3: press Ctrl+C in the MK8DX window "
                                   "(Start-MK8DX-No-Docker.cmd) and stop Apache in XAMPP. B2: stop the Node.js app in "
                                   "your hosting panel."))
            if args.action == "change-origin": native_origin(args.state_dir, args.origin)
            elif args.action == "change-smtp": native_smtp(args.state_dir)
            elif args.action == "set-admin-email": change_admin_email(args.state_dir, args.admin_email)
            else:
                if args.action == "setup" and args.no_auto_backup:
                    from tooling import scheduled_backup
                    scheduled_backup.record_choice(args.state_dir, False)
                native_operate(args.state_dir, args.action, args.backup_output, args.admin_email)
            return
    if args.action == "change-smtp":
        change_smtp(args.state_dir)
        return
    if args.action == "set-admin-email":
        change_admin_email(args.state_dir, args.admin_email)
        return
    if args.action == "change-lan-address":
        if not args.lan_bind_address:
            raise SystemExit("--lan-bind-address is required")
        route = json.loads((safe_state_dir(args.state_dir, existing=True) / PROFILE).read_text(encoding="utf-8"))["route"]
        if route == "A2_OFFLINE":
            move_offline_installation(args.state_dir, args.lan_bind_address, args.qa_offline_candidate)
            return
        change_lan_address(args.state_dir, args.lan_bind_address)
        return
    if args.action in ("setup", "start", "stop", "check", "apply", "admin", "step-up-link", "host-unlock", "upgrade",
                       "update-package", "maintain-ca"):
        if args.action == "setup" and args.no_auto_backup:
            from tooling import scheduled_backup
            scheduled_backup.record_choice(args.state_dir, False)
        operate(args.state_dir, args.action, args.backup_output, args.user_account_id,
                args.force_ca_rotation, args.qa_offline_candidate, args.admin_email)
        return
    if args.action == "wizard":
        route = native_route
        args.mode = {"A1": "local", "A2": "lan", "A2O": "offline-lan", "B1": "production"}[route]
        if route == "A2O":
            from tooling.offline_lan_ca import private_lan_ip
            print(t("A2 offline needs this Windows computer to keep one private IPv4 address on your home network."))
            print(t("Tip: reserve it in your router (DHCP reservation); a new address later means a new phone setup QR."))
            args.lan_bind_address = input(t("This computer's private IPv4 address (see ipconfig, e.g. 192.168.0.50): ")).strip()
            private_lan_ip(args.lan_bind_address)
        elif route != "A1":
            if route == "A2":
                args.domain = input(t("Private website name [mk8dx.home.arpa]: ")).strip() or "mk8dx.home.arpa"
                args.lan_bind_address = input(t("This Windows host's private IPv4 address (for example 192.168.0.50): ")).strip()
            else:
                args.domain = input(t("Public website host name (without https://): ")).strip()
            print(t("Sign-in mail: MK8DX sends it through your mail provider over TLS on port 465 (implicit TLS). "
                    "A provider that only offers STARTTLS on port 587 does not work yet. The password is not shown while you type."))
            args.smtp_host = input(t("SMTP server name supplied by your mail provider: ")).strip()
            args.smtp_port = int(input(t("SMTP implicit-TLS port [465]: ")).strip() or "465")
            args.smtp_user = input(t("SMTP login (not your MK8DX admin account): ")).strip()
            args.smtp_from = input(t("Authorized sender email address: ")).strip()
            args.smtp_password = getpass.getpass(t("SMTP password (hidden): "))
        else:
            args.smtp_password = ""
        if route != "A2O":  # A2 offline has no email: the administrator is created on the host page
            args.admin_email = ""
            while "@" not in args.admin_email or " " in args.admin_email or args.admin_email.startswith("@"):
                if args.admin_email:
                    print(t("That does not look like one email address; try again."))
                args.admin_email = input(t("Your own future MK8DX administrator email: ")).strip()
    if args.action == "adopt":
        adopt(args.state_dir)
        return
    if args.action == "status":
        status(args.state_dir)
        return
    if args.action == "change-origin":
        if not args.origin:
            raise SystemExit("--origin is required")
        change_origin(args.state_dir, args.origin)
        return
    target = safe_state_dir(args.state_dir, existing=False)
    if target.exists():
        raise SystemExit("Installation directory exists; reuse it, never regenerate keys")
    offline = args.mode == "offline-lan"
    if offline:
        from tooling.offline_lan_ca import private_lan_ip
        if not (sys.platform == "win32" or sys.platform.startswith("linux") or sys.platform == "darwin"):
            raise SystemExit("Offline LAN CA provisioning needs Windows, Linux or macOS")
        if not args.lan_bind_address:
            raise SystemExit("Offline LAN needs --lan-bind-address")
        args.domain = str(private_lan_ip(args.lan_bind_address))
    if args.mode not in ("local", "offline-lan") and not all((args.domain, args.smtp_host, args.smtp_user,
                                        (getattr(args, "smtp_password", None) or args.smtp_password_file), args.smtp_from)):
        raise SystemExit("LAN/production requires address and operator SMTP settings")
    if args.mode not in ("local", "offline-lan") and args.smtp_port != 465:
        raise SystemExit("LAN/production currently requires SMTP port 465 with implicit TLS")
    if args.mode != "local" and (not args.domain.isascii() or
                                      any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-" for c in args.domain) or
                                      "." not in args.domain):
        raise SystemExit("Invalid website host name or LAN IP")
    if args.mode in ("lan", "offline-lan"):
        if not args.lan_bind_address:
            raise SystemExit("LAN needs --lan-bind-address")
        lan_address(args.lan_bind_address)
    target.mkdir(mode=0o700, parents=True)
    os.chmod(target, 0o700)
    ca_metadata = None
    if offline:
        from tooling.offline_lan_ca import provision
        ca_metadata = provision(target, args.domain)
    local = args.mode == "local"
    lan = args.mode in ("lan", "offline-lan")
    http_port = free_port(18080) if local else (443 if lan else 80)
    mailpit_port = free_port(18025) if local else None
    origin = f"http://127.0.0.1:{http_port}" if local else f"https://{args.domain}"
    valid_origin(origin)
    # Two database logins: the MySQL image's own `mk8dx_app` owns the schema and runs the migrations; the API
    # gets `mk8dx_runtime`, which may only read and write rows (created at setup, tooling/database_accounts.py).
    db_password = accounts.new_password()
    runtime_password = accounts.new_password()
    runtime = {
        "MK8DX_HOSTED_MYSQL_HOST": "mysql",
        "MK8DX_HOSTED_MYSQL_PORT": "3306",
        "MK8DX_HOSTED_MYSQL_USER": accounts.RUNTIME_USER,
        "MK8DX_HOSTED_MYSQL_PASSWORD": runtime_password,
        "MK8DX_HOSTED_MYSQL_DATABASE": "mk8dx",
        "MK8DX_HOSTED_MYSQL_CONNECTION_LIMIT": "8",
        "MK8DX_HOSTED_SCHEMA9_CATALOG_PATH": "/app/packages/assets/schema9-asset-catalog-v1.json",
        "MK8DX_HOSTED_AUTHENTICATION_LOOKUP_HMAC_KEY_BASE64": key(),
        "MK8DX_HOSTED_AUTHENTICATION_LOOKUP_KEY_VERSION": "auth-v1",
        "MK8DX_HOSTED_TIME_TRIAL_ENCRYPTION_KEY_BASE64": key(),
        "MK8DX_HOSTED_TIME_TRIAL_ENCRYPTION_KEY_VERSION": "tt-enc-v1",
        "MK8DX_HOSTED_TIME_TRIAL_LOOKUP_HMAC_KEY_BASE64": key(),
        "MK8DX_HOSTED_TIME_TRIAL_LOOKUP_KEY_VERSION": "tt-lookup-v1",
        "MK8DX_HOSTED_TIME_TRIAL_DECRYPTION_KEYS_JSON": "{}",
        "MK8DX_HOSTED_TOURNAMENT_ENCRYPTION_KEY_BASE64": key(),
        "MK8DX_HOSTED_TOURNAMENT_ENCRYPTION_KEY_VERSION": "tournament-enc-v1",
        "MK8DX_HOSTED_TOURNAMENT_LOOKUP_HMAC_KEY_BASE64": key(),
        "MK8DX_HOSTED_TOURNAMENT_LOOKUP_KEY_VERSION": "tournament-lookup-v1",
        "MK8DX_HOSTED_TOURNAMENT_DECRYPTION_KEYS_JSON": "{}",
        "MK8DX_HOSTED_WEB_CSRF_ACTIVE_KEY_VERSION": "csrf-v1",
        "MK8DX_HOSTED_WEB_CSRF_KEYS_JSON": json.dumps({"csrf-v1": key()}, separators=(",", ":")),
        "MK8DX_HOSTED_AUTH_BASE_URL": origin,
        "MK8DX_HOSTED_AUTH_TRUSTED_ORIGINS_JSON": json.dumps([origin]),
        "MK8DX_HOSTED_AUTH_SECRETS_JSON": json.dumps([{"version": 1, "value": key()}], separators=(",", ":")),
        "MK8DX_HOSTED_AUTH_CLIENT_IP_HEADERS_JSON": json.dumps(["x-real-ip"]),
        # The Compose gateway service; compose.yaml sets the same value for the API container.
        "MK8DX_HOSTED_AUTH_TRUSTED_PROXIES_JSON": json.dumps(["web"]),
        "MK8DX_HOSTED_SMTP_HOST": "mailpit" if local else ("" if offline else args.smtp_host),
        "MK8DX_HOSTED_SMTP_PORT": "1025" if local else str(args.smtp_port),
        "MK8DX_HOSTED_SMTP_SECURE": "false" if local or offline else "true",
        "MK8DX_HOSTED_SMTP_USERNAME": "" if local or offline else args.smtp_user,
        "MK8DX_HOSTED_SMTP_PASSWORD": "" if local or offline else (getattr(args, "smtp_password", None) or args.smtp_password_file.read_text(encoding="utf-8").strip()),
        "MK8DX_HOSTED_SMTP_FROM_ADDRESS": "demo@mk8dx.example" if local else ("" if offline else args.smtp_from),
        "MK8DX_HOSTED_WEB_PRODUCER_VERSION": "timetrials-web-v1",
    }
    if local:
        runtime["MK8DX_LOCAL_DEMO"] = "true"
    if offline:
        runtime["MK8DX_OFFLINE_LAN"] = "true"
    smtp_password = runtime.pop("MK8DX_HOSTED_SMTP_PASSWORD")
    runtime["MK8DX_HOSTED_SMTP_PASSWORD_BASE64"] = base64.b64encode(smtp_password.encode("utf-8")).decode("ascii")
    write_new(target / "api.env", "".join(dotenv(runtime)))
    write_new(target / "operator.json", json.dumps({k: v for k, v in runtime.items()
                                                    if k.startswith("MK8DX_HOSTED_") and k != "MK8DX_HOSTED_SMTP_PASSWORD_BASE64"} |
                                                    {"MK8DX_HOSTED_SMTP_PASSWORD": smtp_password}, indent=2) + "\n")
    write_json(target / accounts.MIGRATION_FILE,
               accounts.migration_settings(runtime, accounts.MIGRATION_USER, db_password))
    container_readable(target)
    compose = {
        "MK8DX_PROJECT_NAME": "mk8dx-os-" + secrets.token_hex(5),
        "MK8DX_STATE_DIR": target.as_posix(),
        "MK8DX_DATABASE": "mk8dx",
        "MK8DX_DATABASE_USER": accounts.MIGRATION_USER,
        "MK8DX_DATABASE_PASSWORD": db_password,
        "MK8DX_DATABASE_ROOT_PASSWORD": secrets.token_urlsafe(36),
        "MK8DX_BIND_ADDRESS": "127.0.0.1" if local else (lan_address(args.lan_bind_address) if lan else "0.0.0.0"),
        "MK8DX_HTTP_PORT": str(http_port),
    }
    if local:
        compose["MK8DX_MAILPIT_PORT"] = str(mailpit_port)
    else:
        compose["MK8DX_DOMAIN"] = args.domain
        if offline:
            compose["MK8DX_LAN_IP"] = args.domain
            compose["MK8DX_OFFLINE_HOST_PORT"] = str(free_port(19090))
            compose["MK8DX_OFFLINE_ROOT_CERT_SHA256"] = ca_metadata["root"]["certificateSha256"]
            compose["MK8DX_OFFLINE_ROOT_SPKI_SHA256"] = ca_metadata["root"]["spkiSha256"]
    packaged = ROOT / "images" / "images.json"
    if packaged.is_file():
        # A host package names the exact images it ships (for example an A2 offline candidate).
        tags = json.loads(packaged.read_text(encoding="utf-8"))
        compose["MK8DX_API_IMAGE"], compose["MK8DX_WEB_IMAGE"] = tags["api"], tags["web"]
    elif not (ROOT / "images").is_dir():
        # A source checkout builds its own images: give them their own names so a build never replaces the release
        # images an installed host package runs (compose.yaml defaults to the release tags).
        compose["MK8DX_API_IMAGE"] = "mk8dx-source/api:local"
        compose["MK8DX_WEB_IMAGE"] = "mk8dx-source/web:local"
    write_new(target / "compose.env", "".join(dotenv(compose)))
    write_json(target / PROFILE, {"schemaVersion": "mk8dx.operator.v1", "route": "A1" if local else ("A2_OFFLINE" if offline else ("A2" if lan else "B1")),
                                  "origin": origin, "project": compose["MK8DX_PROJECT_NAME"],
                                  "httpPort": http_port, "bindAddress": compose["MK8DX_BIND_ADDRESS"],
                                  "adminEmail": None if offline else args.admin_email,
                                  "databaseAccounts": {"runtime": accounts.RUNTIME_USER,
                                                       "migration": accounts.MIGRATION_USER},
                                  **({"rootCertificateSha256": ca_metadata["root"]["certificateSha256"]} if ca_metadata else {}),
                                  "smtp": {"host": runtime["MK8DX_HOSTED_SMTP_HOST"],
                                           "port": int(runtime["MK8DX_HOSTED_SMTP_PORT"]),
                                           "secure": runtime["MK8DX_HOSTED_SMTP_SECURE"] == "true",
                                           "username": runtime["MK8DX_HOSTED_SMTP_USERNAME"],
                                           "fromAddress": runtime["MK8DX_HOSTED_SMTP_FROM_ADDRESS"]}})
    write_json(target / SECRET, {**{k: runtime[k] for k in SECRET_KEYS},
                                 accounts.MIGRATION_PASSWORD: db_password,
                                 "MK8DX_HOSTED_SMTP_PASSWORD": smtp_password,
                                 "MK8DX_DATABASE_ROOT_PASSWORD": compose["MK8DX_DATABASE_ROOT_PASSWORD"]})
    write_json(target / PUBLIC, public_client(origin, offline))
    if not offline:
        # The answer to the setup question (or --no-auto-backup); `setup` switches the nightly backup on.
        from tooling import scheduled_backup
        scheduled_backup.record_choice(target, not args.no_auto_backup)
    print(t("Private installation: {0}", target))
    print(t("Web origin: {0}", origin))
    if local:
        print(t("Local mail inbox: {0}", f"http://127.0.0.1:{mailpit_port}"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as error:
        raise SystemExit(t("Installation step stopped: {0}", error)) from None
    except (EOFError, KeyboardInterrupt):
        raise SystemExit(t("Setup cancelled. Start the same file again to continue.")) from None
