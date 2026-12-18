"""Setup wizard: loopback-only access, per-launch secret, escaped manual, one-UAC network step."""

import http.client
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tooling import install, setup_wizard

ROOT = Path(__file__).resolve().parents[2]


class WizardServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wizard = setup_wizard.Wizard(Path(self.tmp.name) / "state", qa_candidate=True)
        self.server = setup_wizard.ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.host = f"127.0.0.1:{self.server.server_port}"
        self.token = "test-token-123"
        self.server.RequestHandlerClass = setup_wizard.make_handler(self.wizard, self.token, self.host)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read(), response.getheader("Content-Security-Policy")
        finally:
            connection.close()

    def test_page_carries_secret_and_strict_csp(self):
        status, body, csp = self.request("GET", "/", {"Host": self.host})
        self.assertEqual(status, 200)
        self.assertIn(self.token.encode(), body)
        self.assertIn("script-src 'self'", csp)

    def test_api_requires_exact_host_and_secret(self):
        self.assertEqual(self.request("GET", "/api/status", {"Host": self.host})[0], 403)
        self.assertEqual(self.request("GET", "/api/status", {"Host": "evil.example", "X-MK8DX-Wizard": self.token})[0], 403)
        status, body, _ = self.request("GET", "/api/status", {"Host": self.host, "X-MK8DX-Wizard": self.token})
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["installed"])

    def test_post_requires_same_origin(self):
        headers = {"Host": self.host, "X-MK8DX-Wizard": self.token, "Content-Type": "application/json"}
        self.assertEqual(self.request("POST", "/api/install", headers, b'{"ip":"192.168.0.2"}')[0], 403)
        with patch.object(self.wizard, "start_install") as start:
            status, _, _ = self.request("POST", "/api/install", {**headers, "Origin": f"http://{self.host}"},
                                        b'{"ip":"192.168.0.2"}')
            self.assertEqual(status, 200)
            start.assert_called_once_with("192.168.0.2")

    def test_install_refused_without_candidate_and_bad_ip(self):
        plain = setup_wizard.Wizard(Path(self.tmp.name) / "other", qa_candidate=False)
        with self.assertRaisesRegex(ValueError, "not the A2 offline candidate"):
            plain.start_install("192.168.0.2")
        with self.assertRaises(ValueError):
            self.wizard.start_install("not-an-ip")

    def _backup_folder(self):
        folder = Path(self.tmp.name) / "usb"
        for name, schema, created in (("20261101-030000", "mk8dx.install-backup.v3", "2026-11-01T02:00:00+00:00"),
                                      ("20261110-030000", "mk8dx.install-backup.v3", "2026-11-10T02:00:00+00:00"),
                                      ("20260901-030000", "mk8dx.install-backup.v2", "2026-09-01T02:00:00+00:00")):
            (folder / name).mkdir(parents=True)
            (folder / name / "manifest.json").write_text(json.dumps(
                {"schemaVersion": schema, "route": "A2_OFFLINE", "createdUtc": created}), encoding="utf-8")
        (folder / "notes").mkdir()
        return folder

    def test_restore_lists_sealed_backups_newest_first(self):
        folder = self._backup_folder()
        found = self.wizard.backups(str(folder))
        # Only sealed A2 backups are offered; the old plaintext format is not.
        self.assertEqual([b["name"] for b in found["backups"]], ["20261110-030000", "20261101-030000"])
        headers = {"Host": self.host, "X-MK8DX-Wizard": self.token}
        from urllib.parse import quote
        status, body, _ = self.request("GET", "/api/backups?folder=" + quote(str(folder)), headers)
        self.assertEqual((status, len(json.loads(body)["backups"])), (200, 2))

    def test_restore_is_refused_on_an_installed_computer_and_for_bad_input(self):
        folder = self._backup_folder()
        code = "ABCD-EFGH-JKLM-NPQR-STUV"
        with self.assertRaisesRegex(ValueError, "listed backups"):
            self.wizard.start_restore(str(folder), "../20261110-030000", code, "192.168.0.2")
        with self.assertRaisesRegex(ValueError, "whole recovery code"):
            self.wizard.start_restore(str(folder), "20261110-030000", "ABCD", "192.168.0.2")
        with self.assertRaises(ValueError):
            self.wizard.start_restore(str(folder), "20261110-030000", code, "not-an-ip")
        self.wizard.state.mkdir()
        with self.assertRaisesRegex(ValueError, "already installed"):
            self.wizard.start_restore(str(folder), "20261110-030000", code, "192.168.0.2")

    def test_restore_job_restores_stores_code_and_starts(self):
        folder = self._backup_folder()
        calls = []
        with patch("tooling.lifecycle.restore_new", side_effect=lambda *a: calls.append(("restore", *a))
                   or a[1].mkdir()), \
                patch("tooling.auto_backup.store_recovery_code", side_effect=lambda s, c: calls.append(("code", c))), \
                patch.object(install, "prepare_offline_network", return_value="private"), \
                patch.object(install, "record_package", side_effect=lambda s: calls.append(("record", s))), \
                patch.object(self.wizard, "run_cli", side_effect=lambda *a: calls.append(("cli", *a))):
            self.wizard.start_restore(str(folder), "20261110-030000", "abcd efgh-JKLM-NPQR-STUV", "192.168.0.9")
            for _ in range(100):
                if self.wizard.job.done or self.wizard.job.error:
                    break
                threading.Event().wait(0.05)
        self.assertTrue(self.wizard.job.done, self.wizard.job.error)
        restore = calls[0]
        self.assertEqual((restore[1], restore[2], restore[4]), (folder / "20261110-030000", self.wizard.state, "192.168.0.9"))
        self.assertIn(("code", "ABCD-EFGH-JKLM-NPQR-STUV"), calls)
        self.assertIn(("cli", "start", "--qa-offline-candidate"), calls)
        self.assertNotIn(("cli", "setup", "--qa-offline-candidate"), calls)
        # The restored installation records its package, so a later update is offered and relocation accepts it.
        self.assertGreater(calls.index(("record", self.wizard.state)), calls.index(("cli", "start", "--qa-offline-candidate")))

    def test_wrong_code_sets_the_half_restore_aside(self):
        folder = self._backup_folder()

        def wrong(*args):
            args[1].mkdir()
            raise RuntimeError("The recovery code does not open this backup")
        with patch("tooling.lifecycle.restore_new", side_effect=wrong), \
                patch.object(setup_wizard, "compose", return_value=""):
            self.wizard.start_restore(str(folder), "20261110-030000", "ABCD-EFGH-JKLM-NPQR-STUV", "192.168.0.9")
            for _ in range(100):
                if self.wizard.job.error:
                    break
                threading.Event().wait(0.05)
        self.assertEqual(self.wizard.job.error, "wrong-recovery-code")
        self.assertFalse(self.wizard.state.exists())
        self.assertFalse(self.wizard.job.restored)

    def _installed(self, ip):
        self.wizard.state.mkdir()
        (self.wizard.state / install.PROFILE).write_text(json.dumps({"route": "A2_OFFLINE", "bindAddress": ip,
                                                                     "origin": f"https://{ip}"}))
        (self.wizard.state / "compose.env").write_text("MK8DX_OFFLINE_HOST_PORT='19090'\n")

    def test_status_offers_the_move_when_the_address_is_gone(self):
        self._installed("192.168.50.30")
        with patch.object(self.wizard, "addresses", return_value=[{"ip": "192.168.1.50"}]):
            status = self.wizard.status()
        self.assertEqual((status["addressActive"], status["boundAddress"]), (False, "192.168.50.30"))
        with patch.object(self.wizard, "addresses", return_value=[{"ip": "192.168.50.30"}]):
            self.assertTrue(self.wizard.status()["addressActive"])

    def test_finish_without_nightly_backup_removes_an_existing_backup_task(self):
        from tooling import auto_backup
        with patch.object(self.wizard, "installed", return_value=True), \
                patch.object(auto_backup, "ensure_docker_autostart", return_value="present"), \
                patch.object(auto_backup, "register_ca_renewal", return_value=True), \
                patch.object(auto_backup, "enable", return_value={"task": True, "recoveryCode": None}) as enable, \
                patch.object(auto_backup, "disable", return_value={"task": "removed", "folder": "x"}) as disable:
            off = self.wizard.finish(shortcut=False, backups=False)
            self.assertEqual((off["backupTask"], off["certificateRenewal"]), ("removed", True))
            enable.assert_not_called()
            disable.assert_called_once_with(self.wizard.state)
            on = self.wizard.finish(shortcut=False, backups=True)
            self.assertNotIn("backupTask", on)
            enable.assert_called_once()
            disable.assert_called_once_with(self.wizard.state)

    def test_finish_with_a_new_recovery_code_shows_it_once_and_only_replaces_an_existing_one(self):
        from tooling import auto_backup
        with patch.object(self.wizard, "installed", return_value=True), \
                patch.object(auto_backup, "ensure_docker_autostart", return_value="present"), \
                patch.object(auto_backup, "register_ca_renewal", return_value=True), \
                patch.object(auto_backup, "enable", return_value={"task": True, "recoveryCode": None}), \
                patch.object(auto_backup, "rotate_recovery_code", return_value="AAAA-BBBB-CCCC-DDDD-EEEE") as rotate:
            with patch.object(auto_backup, "has_recovery_code", return_value=True):
                rotated = self.wizard.finish(shortcut=False, new_code=True)
                self.assertEqual((rotated["recoveryCode"], rotated["recoveryCodeRotated"]),
                                 ("AAAA-BBBB-CCCC-DDDD-EEEE", True))
                self.assertNotIn("recoveryCode", {k: v for k, v in self.wizard.finish(shortcut=False).items() if v})
            with patch.object(auto_backup, "has_recovery_code", return_value=False):
                self.assertNotIn("recoveryCodeRotated", self.wizard.finish(shortcut=False, new_code=True))
            rotate.assert_called_once_with(self.wizard.state)

    def test_update_is_its_own_route_and_moves_the_tasks_itself(self):
        # Owner 11-11: no clicking through people and cards after an update; the start window says it worked.
        import io
        import contextlib
        sys.path.insert(0, str(setup_wizard.ROOT / "tooling"))
        import lifecycle  # noqa: F401  (the job imports verify_backup from it)
        from tooling import auto_backup
        offer = {"available": True, "olderPackage": False, "from": "r10", "to": "r20"}
        calls, printed = [], io.StringIO()
        with patch.object(self.wizard, "installed", return_value=True),                 patch.object(install, "update_offer", return_value=offer),                 patch.object(auto_backup, "default_backup_root", return_value=Path(self.tmp.name) / "backups"),                 patch.object(auto_backup, "backup_with_stored_code", side_effect=lambda state, out: out),                 patch("lifecycle.verify_backup", return_value=None),                 patch.object(self.wizard, "run_cli", side_effect=lambda *a: calls.append(a)),                 patch.object(self.wizard, "finish", return_value={"task": True, "certificateRenewal": True}) as finish,                 contextlib.redirect_stdout(printed):
            self.wizard.start_update()
            for _ in range(100):
                if self.wizard.job.done or self.wizard.job.error:
                    break
                threading.Event().wait(0.05)
        snapshot = self.wizard.job.snapshot()
        self.assertTrue(snapshot["done"], snapshot["error"])
        self.assertEqual(calls[0][0], "update-package")
        finish.assert_called_once_with(shortcut=True)
        self.assertEqual((snapshot["updated"]["from"], snapshot["updated"]["to"], snapshot["updated"]["tasks"]),
                         ("r10", "r20", True))
        self.assertIn("MK8DX update completed: r10 -> r20", printed.getvalue())

    def test_a_failed_update_says_so_in_the_start_window(self):
        import io
        import contextlib
        sys.path.insert(0, str(setup_wizard.ROOT / "tooling"))
        from tooling import auto_backup
        offer = {"available": True, "olderPackage": False, "from": "r10", "to": "r20"}
        printed = io.StringIO()
        with patch.object(self.wizard, "installed", return_value=True),                 patch.object(install, "update_offer", return_value=offer),                 patch.object(auto_backup, "default_backup_root", return_value=Path(self.tmp.name) / "backups"),                 patch.object(auto_backup, "backup_with_stored_code", side_effect=RuntimeError("Docker is not running")),                 patch.object(self.wizard, "finish") as finish, contextlib.redirect_stdout(printed):
            self.wizard.start_update()
            for _ in range(100):
                if self.wizard.job.done or self.wizard.job.error:
                    break
                threading.Event().wait(0.05)
        self.assertIn("Docker is not running", self.wizard.job.snapshot()["error"])
        finish.assert_not_called()
        self.assertIn("MK8DX update FAILED: Docker is not running", printed.getvalue())

    def test_move_runs_the_installer_address_change(self):
        with self.assertRaisesRegex(ValueError, "not installed"):
            self.wizard.start_move("192.168.1.50")
        self._installed("192.168.50.30")
        with self.assertRaises(ValueError):
            self.wizard.start_move("not-an-ip")
        calls = []
        with patch.object(self.wizard, "run_cli", side_effect=lambda *a: calls.append(a)):
            self.wizard.start_move("192.168.1.50")
            for _ in range(100):
                if self.wizard.job.done or self.wizard.job.error:
                    break
                threading.Event().wait(0.05)
        self.assertTrue(self.wizard.job.done, self.wizard.job.error)
        self.assertEqual(calls, [("change-lan-address", "--lan-bind-address", "192.168.1.50", "--qa-offline-candidate")])

    def test_sign_out_calls_the_host_page_and_explains_own_account(self):
        host = type("Host", (), {})()
        calls = []
        host.call = lambda method, path, body=None: (calls.append((method, path, body))
                                                     or (200, {"sessions": 2, "invitations": 1}))
        self.wizard.host = host
        self.assertEqual(self.wizard.sign_out("offline_account.1"), {"sessions": 2, "invitations": 1})
        self.assertEqual(calls, [("POST", "/api/accounts/sign-out", {"accountKey": "offline_account.1"})])
        # The host page refuses one's own account with a code (an empty 403 would mean "no session").
        host.call = lambda method, path, body=None: (403, {"code": "sign_out_forbidden"})
        with self.assertRaisesRegex(ValueError, "own-account"):
            self.wizard.sign_out("offline_account.self")
        host.call = lambda method, path, body=None: (404, {})
        with self.assertRaisesRegex(RuntimeError, "could not be signed out"):
            self.wizard.sign_out("offline_account.gone")

    def test_an_expired_host_session_signs_in_again_once(self):
        # groep3: back to the cards after 15 idle minutes showed "Setup information unavailable".
        expired, fresh = type("Host", (), {})(), type("Host", (), {})()
        expired.call = lambda method, path, body=None: (401, {})
        fresh.call = lambda method, path, body=None: (200, {"setupUrl": "http://192.168.1.50/setup", "qrDataUrl": "data:",
                                                            "origin": "https://192.168.1.50",
                                                            "rootCertificateSha256": "ab" * 32})
        self.wizard.host = expired
        with patch.object(self.wizard, "ensure_host", side_effect=lambda: self.wizard.host or fresh):
            self.assertEqual(self.wizard.setup_info()["setupUrl"], "http://192.168.1.50/setup")
        # A session that stays refused is reported, not retried forever.
        self.wizard.host = expired
        with patch.object(self.wizard, "ensure_host", side_effect=lambda: expired):
            with self.assertRaisesRegex(RuntimeError, "Setup information unavailable"):
                self.wizard.setup_info()

    def test_setup_info_passes_the_pairing_link_for_copy_address(self):
        # The Android app refuses the bare /setup address; Copy address copies the QR's full link instead.
        link = "http://192.168.1.50/setup#mk8dx-pair=1&origin=https%3A%2F%2F192.168.1.50&spki=" + "cd" * 32
        host = type("Host", (), {})()
        host.call = lambda method, path, body=None: (200, {"setupUrl": "http://192.168.1.50/setup", "pairingUrl": link,
                                                           "qrDataUrl": "data:", "origin": "https://192.168.1.50",
                                                           "rootCertificateSha256": "ab" * 32})
        self.wizard.host = host
        with patch.object(self.wizard, "ensure_host", side_effect=lambda: host):
            info = self.wizard.setup_info()
        self.assertEqual(info["setupUrl"], "http://192.168.1.50/setup")
        self.assertEqual(info["pairingUrl"], link)
        static = (Path(__file__).resolve().parents[1] / "setup_wizard_static" / "wizard.js").read_text(encoding="utf-8")
        self.assertIn("copyButton(T.copySetup, setup.pairingUrl || setup.setupUrl)", static)

    def test_revoke_card_calls_the_host_page(self):
        host = type("Host", (), {})()
        calls = []
        host.call = lambda method, path, body=None: (calls.append((method, path, body)) or (200, {"revoked": True}))
        self.wizard.host = host
        self.assertEqual(self.wizard.revoke_card("invitation.1"), {"revoked": True})
        self.assertEqual(calls, [("POST", "/api/invitations/revoke", {"invitationId": "invitation.1"})])
        host.call = lambda method, path, body=None: (404, {})
        with self.assertRaisesRegex(RuntimeError, "could not be revoked"):
            self.wizard.revoke_card("invitation.2")

    def test_help_opens_the_illustrated_guide_and_serves_only_its_files(self):
        headers = {"Host": self.host}
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET", "/help?lang=nl", headers=headers)
            response = connection.getresponse()
            response.read()
            self.assertEqual((response.status, response.getheader("Location")), (302, "/guide/nl.html"))
        finally:
            connection.close()
        status, body, csp = self.request("GET", "/guide/nl.html", headers)
        self.assertEqual(status, 200)
        self.assertIn(b'<script src="guide.js" defer></script>', body)
        self.assertIn("script-src 'self'", csp)
        self.assertEqual(self.request("GET", "/guide/guide.js", headers)[0], 200)
        for path in ("/guide/../tooling/install.py", "/guide/secrets.json", "/guide/img/../../x.png", "/guide/nl.html.bak"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path, headers)[0], 404)

    def test_language_script_and_catalogs_are_served_and_nothing_else(self):
        headers = {"Host": self.host}
        status, body, csp = self.request("GET", "/language.js", headers)
        self.assertEqual(status, 200)
        self.assertIn(b"MK8DXLanguage", body)
        status, body, _ = self.request("GET", "/i18n/de.json", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["language"], "de")
        self.assertEqual(self.request("GET", "/i18n/es-419.json", headers)[0], 200)
        for path in ("/i18n/xx.json", "/i18n/../wizard.js", "/i18n/de.json.bak", "/i18n/nl.json", "/i18n/"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path, headers)[0], 404)
        page = self.request("GET", "/", headers)[1]
        self.assertIn(b'<script src="/language.js" defer></script>', page)
        self.assertNotIn(b"<script>", page)
        self.assertNotIn(b"style=", page)

    def test_help_follows_the_browser_language_unless_the_link_names_one(self):
        cases = ((None, "de-CH,de;q=0.9,en;q=0.5"), ("nl", "de-DE,de"), (None, "xx-YY, *"))
        for query, accept in cases:
            expected = setup_wizard.guide_language(query, accept)
            headers = {"Host": self.host, "Accept-Language": accept}
            connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
            try:
                connection.request("GET", "/help" + (f"?lang={query}" if query else ""), headers=headers)
                response = connection.getresponse()
                body = response.read()
                with self.subTest(query=query, accept=accept):
                    if response.status == 302:
                        self.assertEqual(response.getheader("Location"), f"/guide/{expected}.html")
                    else:
                        self.assertEqual(response.status, 200)
                        self.assertIn(f'<html lang="{expected}"'.encode(), body)
            finally:
                connection.close()
        self.assertEqual(setup_wizard.guide_language("nl", "de-DE,de"), "nl")

    def test_guide_language_exact_then_regional_then_base_then_english(self):
        every = set(setup_wizard.GUIDE_LOCALES)
        choose = setup_wizard.guide_language
        self.assertEqual(len(every), 15)
        self.assertEqual(choose(None, "fr-CA,fr;q=0.8", every), "fr-CA")
        self.assertEqual(choose(None, "fr-BE", every), "fr")
        self.assertEqual(choose(None, "en-us", every), "en-US")
        self.assertEqual(choose(None, "en-GB,en;q=0.9", every), "en")
        self.assertEqual(choose(None, "es-MX", every), "es-419")
        self.assertEqual(choose(None, "es-ES", every), "es")
        self.assertEqual(choose(None, "zh-Hant-HK", every), "zh-TW")
        self.assertEqual(choose(None, "zh", every), "zh-CN")
        self.assertEqual(choose(None, "pt-BR", every), "pt")
        self.assertEqual(choose(None, "ja;q=0.2, ko;q=0.9", every), "ko")
        self.assertEqual(choose(None, "ru;q=0, sv, *", every), "en")
        self.assertEqual(choose(None, None, every), "en")
        # An explicit ?lang= wins; an unknown one falls back to the browser, then English.
        self.assertEqual(choose("nl", "de", every), "nl")
        self.assertEqual(choose("zh_TW", None, every), "zh-TW")
        self.assertEqual(choose("xx", "it-IT", every), "it")
        # A language whose guide is not bundled falls back to its base language or English.
        self.assertEqual(choose(None, "fr-CA", {"en", "nl", "fr"}), "fr")
        self.assertEqual(choose(None, "ja", {"en", "nl"}), "en")

    def test_manual_is_escaped_and_both_languages_exist(self):
        for lang in {"nl", "en"} | setup_wizard.guide_languages():
            page = setup_wizard.manual_html(lang).decode()
            self.assertIn(f'<html lang="{lang}">', page)
            self.assertIn("<h1>", page)
            self.assertNotIn("<script", page)
        with patch.object(setup_wizard.Path, "read_text", return_value="# <img src=x onerror=alert(1)>\n- **a** `b`"):
            page = setup_wizard.manual_html("en").decode()
        self.assertIn("&lt;img", page)
        self.assertIn("<strong>a</strong>", page)


def state_with_profile(folder: Path) -> Path:
    (folder / install.PROFILE).write_text(json.dumps({"route": "A2_OFFLINE", "bindAddress": "192.168.50.20",
                                                      "project": "p", "origin": "https://192.168.50.20"}))
    return folder


def ps(stdout="", code=0):
    return subprocess.CompletedProcess([], code, stdout, "")


@unittest.skipUnless(sys.platform == "win32", "Windows network step")
class PrepareNetworkTest(unittest.TestCase):
    def test_public_network_becomes_private_and_rule_added_in_one_elevation(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = state_with_profile(Path(temporary))
            with patch.object(install, "_powershell", side_effect=[ps("Public|False"), ps()]) as run:
                self.assertEqual(install.prepare_offline_network(state), "created")
                script = run.call_args_list[1].args[0]
                self.assertTrue(run.call_args_list[1].kwargs["elevated"])
                self.assertIn("Set-NetConnectionProfile", script)
                self.assertIn("MK8DX-A2-offline-192.168.50.20", script)
                self.assertEqual(run.call_count, 2)

    def test_existing_private_rule_needs_no_prompt_and_domain_is_never_changed(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = state_with_profile(Path(temporary))
            with patch.object(install, "_powershell", side_effect=[ps("Private|True")]) as run:
                self.assertEqual(install.prepare_offline_network(state), "present")
                self.assertEqual(run.call_count, 1)
            with patch.object(install, "_powershell", side_effect=[ps("DomainAuthenticated|False")]):
                with self.assertRaisesRegex(ValueError, "administrator"):
                    install.prepare_offline_network(state)


if __name__ == "__main__":
    unittest.main()
