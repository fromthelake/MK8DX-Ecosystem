"""Automatic daily backups and start-with-Windows for an A2 offline installation.

Plug-and-play by design (docs/install/A2_HOME_GUIDE_EN.md): the setup wizard creates a
recovery code once (shown to the person to write down or print), keeps it on this host
protected with Windows DPAPI for the scheduled backup, and registers a daily task for the
current user (no elevation). Backups are encrypted with that code, so a copied backup is
useless without it. The newest seven backups of this installation are kept; those of another
installation in the same folder are left alone.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tooling"))

PHRASE_FILE = "backup-recovery-code.dpapi"
TASK_NAME = "MK8DX backup"
KEEP = 7


def installation_id(state: Path) -> str:
    """Eight hex characters naming one installation: its state folder. A restore or update into the same folder
    keeps it; a second installation (a test, a move rehearsal, a restore drill) gets its own."""
    return hashlib.sha256(str(Path(state).resolve()).casefold().encode("utf-8")).hexdigest()[:8]


OWN_BACKUPS = "own-backups-only"


def mark_restored(state: Path) -> None:
    """Backups made up to 0.2.18 do not name their installation. A restored installation can stand next to the
    original, so it never counts or removes those: they are the original's."""
    (Path(state) / OWN_BACKUPS).touch(mode=0o600)


def owns_unnamed_backups(state: Path) -> bool:
    return not (Path(state) / OWN_BACKUPS).exists()


def task_name(base: str, state: Path) -> str:
    """Scheduled jobs carry the installation id, so two installations for one user never take over each
    other's jobs (before v0.2.14 the names were fixed: "MK8DX backup", "MK8DX certificate renewal", "MK8DX start")."""
    return f"{base} {installation_id(state)}"


def _remove_legacy_task(base: str, state: Path) -> str:
    """Remove a job under the old fixed name, but only when it runs for this installation's state folder.
    Returns "removed", "absent", "other" (it belongs to another installation and stays) or "failed"."""
    needle = f'--state-dir "{Path(state)}"'
    if sys.platform != "win32":
        from tooling import host_platform
        text = host_platform.scheduled_text(base)
        if text is None:
            return "absent"
        if str(Path(state)) not in text:
            return "other"
        return host_platform.unschedule(base)
    name = _quote(base)
    script = (f"$t=Get-ScheduledTask -TaskName {name} -ErrorAction SilentlyContinue;"
              "if (-not $t) { 'absent' } "
              f"elseif (-not ($t.Actions | Where-Object {{ $_.Arguments -and $_.Arguments.Contains({_quote(needle)}) }})) {{ 'other' }} "
              f"else {{ Unregister-ScheduledTask -TaskName {name} -Confirm:$false -ErrorAction Stop; 'removed' }}")
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, check=False)
    answer = run.stdout.strip()
    return answer if run.returncode == 0 and answer in ("removed", "absent", "other") else "failed"


def default_backup_root() -> Path:
    return Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "MK8DX-backups"


def new_recovery_code() -> str:
    """Five groups of four unambiguous characters (100 bits), easy to write down."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(5))


def has_recovery_code(state: Path) -> bool:
    return (state / PHRASE_FILE).is_file()


def store_recovery_code(state: Path, code: str) -> None:
    from tooling.offline_lan_ca import _restrict, protect_root
    target = state / PHRASE_FILE
    if target.exists():
        raise FileExistsError("A recovery code already exists for this installation")
    target.write_bytes(protect_root(code.encode("utf-8")))
    _restrict(target, directory=False)


def read_recovery_code(state: Path) -> str:
    from tooling.offline_lan_ca import unprotect_root
    return unprotect_root((state / PHRASE_FILE).read_bytes()).decode("utf-8")


def rotate_recovery_code(state: Path) -> str:
    """A new recovery code in place of the stored one (for example after it was seen by someone else).

    Backups made from now on are sealed with the new code. Backups made before are not touched: they still
    open only with the old code, so that paper stays with them. Returns the new code, to be shown once."""
    from tooling import host_platform
    from tooling.offline_lan_ca import _restrict, protect_root
    target = Path(state) / PHRASE_FILE
    if not target.is_file():
        raise ValueError("This installation has no recovery code yet; switch on the nightly backup first")
    code = new_recovery_code()
    host_platform.replace_secret_file(target, code.encode("utf-8"), protect_with=protect_root,
                                      restrict=lambda path: _restrict(path, directory=False))
    if read_recovery_code(Path(state)) != code:
        raise RuntimeError("The new recovery code could not be read back")
    return code


def _quote(value: str) -> str:
    """A PowerShell single-quoted literal."""
    return "'" + str(value).replace("'", "''") + "'"


def _register_task(name: str, execute: str, arguments: str, trigger: str, *, delay: str = "") -> bool:
    """A task for the signed-in user (no stored password, no elevation).

    Docker Desktop only runs in that user's session, so the user's own interactive task is the
    identity that can reach it. A run missed while the computer was off, asleep or nobody was
    signed in starts as soon as possible afterwards, and laptops on battery still run it."""
    if sys.platform != "win32":
        return False
    script = (
        "$ErrorActionPreference='Stop';"
        "$who=\"$env:USERDOMAIN\\$env:USERNAME\";"
        f"$a=New-ScheduledTaskAction -Execute {_quote(execute)} -Argument {_quote(arguments)};"
        f"$t={trigger};"
        + (f"$t.Delay={_quote(delay)};" if delay else "") +
        "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries "
        "-DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2);"
        "$p=New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited;"
        f"Register-ScheduledTask -TaskName {_quote(name)} -Action $a -Trigger $t -Settings $s "
        "-Principal $p -Force | Out-Null")
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, check=False)
    return run.returncode == 0


def _windowless_python(python: str) -> str | None:
    """pythonw.exe avoids the empty console shown by a scheduled python.exe."""
    sibling = Path(python).with_name("pythonw.exe")
    return str(sibling) if sibling.is_file() else None


def _windows_task(action: str, state: Path, python: str) -> tuple[str, str] | None:
    quiet = _windowless_python(python)
    if quiet is None:
        return None
    arguments = (f'"{ROOT / "tooling" / "windows_startup.py"}" {action} '
                 f'--state-dir "{state}" --python "{python}"')
    return quiet, arguments


def _daily(when: str) -> str:
    if not re.fullmatch(r"[0-2]\d:[0-5]\d", when):
        raise ValueError("Use HH:MM for a daily task")
    return f"New-ScheduledTaskTrigger -Daily -At {_quote(when)}"


def register_daily_task(state: Path, python: str, when: str = "03:00") -> bool:
    """The nightly encrypted backup (catches up after a missed night)."""
    if sys.platform != "win32":
        from tooling import host_platform
        made = host_platform.schedule(task_name(TASK_NAME, state), [python, str(ROOT / "tooling" / "auto_backup.py"),
                                      "run", "--state-dir", str(state)], daily=when)
    else:
        trigger = _daily(when)
        task = _windows_task("backup", state, python)
        made = bool(task and _register_task(task_name(TASK_NAME, state), *task, trigger))
    if made:
        _remove_legacy_task(TASK_NAME, state)
    return made


CA_TASK_NAME = "MK8DX certificate renewal"


def register_ca_renewal(state: Path, python: str, when: str = "03:30") -> bool:
    """Daily `maintain-ca`: does nothing until the signer is due, then renews it and the served
    certificate with HTTPS verification (ADR-0223)."""
    if sys.platform != "win32":
        from tooling import host_platform
        made = host_platform.schedule(task_name(CA_TASK_NAME, state), [python, str(ROOT / "tooling" / "install.py"),
                                      "maintain-ca", "--qa-offline-candidate", "--state-dir", str(state)], daily=when)
    else:
        trigger = _daily(when)
        task = _windows_task("ca", state, python)
        made = bool(task and _register_task(task_name(CA_TASK_NAME, state), *task, trigger))
    if made:
        _remove_legacy_task(CA_TASK_NAME, state)
    return made


START_TASK_NAME = "MK8DX start"


def ensure_docker_autostart(state: Path, python: str) -> str:
    """Check Docker at sign-in after Windows settles; report actual service readiness.

    MK8DX keeps its own sign-in task instead of relying on Docker Desktop's "start when you sign
    in" entry: that entry can be switched off in Docker's settings or in Windows' startup apps
    (a host restarted by Windows Update then stayed offline, 2026-11-11). The task starts Docker
    Desktop only when its Linux engine is not ready. Linux/macOS: host_platform.docker_autostart."""
    if sys.platform != "win32":
        from tooling import host_platform
        return host_platform.docker_autostart()
    task = _windows_task("start", state, python)
    if task is None:
        return "pythonw-not-found"
    registered = _register_task(task_name(START_TASK_NAME, state), *task,
                                "New-ScheduledTaskTrigger -AtLogOn -User $who", delay="PT2M")
    if registered:
        _remove_legacy_task(START_TASK_NAME, state)
    return "enabled" if registered else "failed"


def disable_docker_autostart(state: Path) -> str:
    """The wizard's off choice also removes this installation's MK8DX sign-in task (and its old fixed-name one)."""
    if sys.platform != "win32":
        return "off"
    name = _quote(task_name(START_TASK_NAME, state))
    script = (f"$t=Get-ScheduledTask -TaskName {name} -ErrorAction SilentlyContinue;"
              f"if ($t) {{ Unregister-ScheduledTask -TaskName {name} -Confirm:$false -ErrorAction Stop }}")
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, check=False)
    legacy = _remove_legacy_task(START_TASK_NAME, state)
    return "off" if run.returncode == 0 and legacy != "failed" else "failed"


def wait_for_docker(timeout_s: float = 900.0, poll_s: float = 10.0) -> bool:
    """At sign-in Docker Desktop needs a few minutes; a caught-up backup waits instead of failing."""
    deadline = time.monotonic() + timeout_s
    while True:
        ready = subprocess.run(["docker", "info"], capture_output=True, check=False).returncode == 0
        if ready or time.monotonic() >= deadline:
            return ready
        time.sleep(poll_s)


def enable(state: Path, python: str) -> dict:
    """Create the recovery code (only once) and the daily task. Returns the code only when new."""
    code = None
    if not has_recovery_code(state):
        code = new_recovery_code()
        store_recovery_code(state, code)
    return {"recoveryCode": code, "task": register_daily_task(state, python), "folder": str(default_backup_root())}


def remove_daily_task(state: Path) -> str:
    """Undo `register_daily_task` for this installation: "removed", "absent" or "failed". A2 schedules only this
    one nightly job (Windows task, systemd user timer or LaunchAgent); it never uses cron. An old fixed-name job
    for this state folder goes too; one for another installation stays."""
    legacy = _remove_legacy_task(TASK_NAME, state)
    if legacy == "failed":
        return "failed"
    if sys.platform != "win32":
        from tooling import host_platform
        answer = host_platform.unschedule(task_name(TASK_NAME, state))
        return "removed" if legacy == "removed" and answer == "absent" else answer
    name = _quote(task_name(TASK_NAME, state))
    script = (f"$t=Get-ScheduledTask -TaskName {name} -ErrorAction SilentlyContinue;"
              f"if (-not $t) {{ 'absent' }} else {{ Unregister-ScheduledTask -TaskName {name} -Confirm:$false "
              "-ErrorAction Stop; 'removed' }")
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         capture_output=True, text=True, check=False)
    answer = run.stdout.strip()
    if run.returncode != 0 or answer not in ("removed", "absent"):
        return "failed"
    return "removed" if legacy == "removed" else answer


def disable(state: Path) -> dict:
    """The box "Make a backup every night" unticked: no nightly job any more. The stored recovery code stays, so
    the backups made so far still open and ticking it again later keeps the same code."""
    return {"task": remove_daily_task(state), "folder": str(default_backup_root())}


def backup_with_stored_code(state: Path, output: Path) -> Path:
    """One encrypted backup into `output`, using the recovery code the wizard stored."""
    from lifecycle import backup
    if not has_recovery_code(state):
        raise RuntimeError("No stored recovery code: finish the setup wizard (or run lifecycle.py backup "
                           "with --recovery-phrase-file) before backing up or updating")
    secret = state / ("backup-code-" + secrets.token_hex(6) + ".tmp")
    try:
        secret.write_text(read_recovery_code(state), encoding="utf-8")
        from tooling.offline_lan_ca import _restrict
        _restrict(secret, directory=False)
        backup(state, output, secret)
    finally:
        secret.unlink(missing_ok=True)
    return output


def backup_folder(root: Path, state: Path, label: str = "") -> Path:
    """Date first, so the folders sort by age; the installation id last, so retention knows whose it is."""
    return root / (time.strftime("%Y%m%d-%H%M%S") + label + "-" + installation_id(state))


def own_backups(root: Path, state: Path) -> list[Path]:
    """This installation's backups in `root`, oldest first: those with its id, and the A2 backups from before the
    names carried an id unless this installation was restored. Anything else in the folder is not ours."""
    found = []
    for item in root.iterdir():
        match = re.fullmatch(r"\d{8}-\d{6}(?:-before-update)?(?:-([0-9a-f]{8}))?", item.name)
        if not match or not item.is_dir() or item.is_symlink():
            continue
        if match.group(1):
            if match.group(1) == installation_id(state):
                found.append(item)
        elif owns_unnamed_backups(state):
            try:
                manifest = json.loads((item / "manifest.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if manifest.get("route") == "A2_OFFLINE":
                found.append(item)
    return sorted(found, key=lambda p: p.name)


def run(state: Path, root: Path | None = None) -> Path:
    root = root or default_backup_root()
    root.mkdir(parents=True, exist_ok=True)
    if not wait_for_docker():
        raise RuntimeError("Docker is not running; the backup runs again at the next scheduled time")
    output = backup_with_stored_code(state, backup_folder(root, state))
    for old in own_backups(root, state)[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["run", "new-code"])
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--backup-root", type=Path)
    args = parser.parse_args(argv)
    if args.action == "new-code":
        # The same as `install.py backup-new-code` and MK8DX beheer's "Make a new recovery code".
        code = rotate_recovery_code(args.state_dir.resolve())
        print(f"New recovery code (shown only once, write it down): {code}")
        print("Backups made from now on need this new code. Backups made before still open only with the old "
              "code: keep that paper with them.")
        return 0
    print(f"Backup written: {run(args.state_dir.resolve(), args.backup_root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
