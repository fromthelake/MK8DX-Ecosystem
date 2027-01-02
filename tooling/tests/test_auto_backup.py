"""Automatic backups: one-time recovery code, temporary secret cleanup, retention."""

import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from tooling import auto_backup


class AutoBackupTest(unittest.TestCase):
    def test_recovery_code_shape(self):
        code = auto_backup.new_recovery_code()
        self.assertRegex(code, r"^[A-HJ-NP-Z2-9]{4}(-[A-HJ-NP-Z2-9]{4}){4}$")
        self.assertNotEqual(code, auto_backup.new_recovery_code())

    def test_code_is_created_once_and_task_registered(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary)
            fake = types.SimpleNamespace(protect_root=lambda b: b"P" + b, unprotect_root=lambda b: b[1:],
                                         _restrict=lambda *a, **k: None)
            with patch.dict(sys.modules, {"tooling.offline_lan_ca": fake}), \
                    patch.object(auto_backup, "register_daily_task", return_value=True) as task:
                first = auto_backup.enable(state, "python.exe")
                second = auto_backup.enable(state, "python.exe")
                self.assertRegex(first["recoveryCode"], r"^[A-Z2-9-]{24}$")
                self.assertIsNone(second["recoveryCode"])
                self.assertEqual(task.call_count, 2)
                self.assertEqual(auto_backup.read_recovery_code(state), first["recoveryCode"])

    def _registered(self, call):
        with tempfile.TemporaryDirectory() as temporary:
            calls = []
            with patch.object(auto_backup.sys, "platform", "win32"), \
                    patch.object(auto_backup, "_windowless_python", return_value="pyw.exe"), \
                    patch.object(auto_backup.subprocess, "run",
                                 side_effect=lambda args, **k: calls.append(args)
                                 or types.SimpleNamespace(returncode=0, stdout="absent\n")):
                result = call(Path(temporary))
                name = auto_backup.installation_id(Path(temporary))
            return result, calls, name

    def test_tasks_run_for_the_current_user_and_catch_up(self):
        for call, name, needle in (
                (lambda s: auto_backup.register_ca_renewal(s, "py.exe"), "MK8DX certificate renewal", " ca "),
                (lambda s: auto_backup.register_daily_task(s, "py.exe"), "MK8DX backup", " backup ")):
            result, calls, ident = self._registered(call)
            self.assertTrue(result)
            self.assertEqual(len(calls), 2)  # register this installation's task, then look for an old fixed-name one
            script = calls[0][-1]
            self.assertEqual(calls[0][:4], ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"])
            self.assertIn(f"-TaskName '{name} {ident}'", script)
            self.assertIn(f"Get-ScheduledTask -TaskName '{name}'", calls[1][-1])
            self.assertIn(needle, script)
            self.assertIn("pyw.exe", script)
            self.assertIn("windows_startup.py", script)
            # Missed nights (computer off, nobody signed in, on battery) still run afterwards.
            for setting in ("-StartWhenAvailable", "-AllowStartIfOnBatteries", "-DontStopIfGoingOnBatteries",
                            "-LogonType Interactive", "-RunLevel Limited", "-Daily"):
                self.assertIn(setting, script)
            self.assertNotIn("-Password", script)  # current user: no stored password, no elevation

    def test_unticking_removes_the_nightly_task_on_every_platform(self):
        # Windows: the "MK8DX backup" task goes; a missing task is "absent", a refusal "failed".
        state = Path("C:/MK8DX/LAN")
        ident = auto_backup.installation_id(state)
        for stdout, code, expected in (("removed\n", 0, "removed"), ("absent\n", 0, "absent"), ("", 1, "failed")):
            calls = []
            answers = iter([types.SimpleNamespace(returncode=0, stdout="absent\n"),
                            types.SimpleNamespace(returncode=code, stdout=stdout)])
            with patch.object(auto_backup.sys, "platform", "win32"), \
                    patch.object(auto_backup.subprocess, "run", side_effect=lambda args, **k: calls.append(args)
                                 or next(answers)):
                self.assertEqual(auto_backup.remove_daily_task(state), expected)
            script = calls[1][-1]
            self.assertIn(f"Unregister-ScheduledTask -TaskName 'MK8DX backup {ident}' -Confirm:$false", script)
            self.assertNotIn("certificate renewal", script)
        # Linux and macOS: the systemd user timer / LaunchAgent of that same job.
        for platform in ("linux", "darwin"):
            with patch.object(auto_backup.sys, "platform", platform), \
                    patch("tooling.host_platform.scheduled_text", return_value=None), \
                    patch("tooling.host_platform.unschedule", return_value="removed") as unschedule:
                with tempfile.TemporaryDirectory() as temporary:
                    with patch.object(auto_backup, "default_backup_root", return_value=Path(temporary)):
                        self.assertEqual(auto_backup.disable(state), {"task": "removed", "folder": temporary})
            unschedule.assert_called_once_with(f"MK8DX backup {ident}")

    def test_task_time_is_validated(self):
        with self.assertRaises(ValueError):
            auto_backup.register_daily_task(Path("."), "py.exe", when="3am; Remove-Item x")

    def test_quotes_survive_paths_with_apostrophes(self):
        self.assertEqual(auto_backup._quote("C:\\Users\\O'Neil"), "'C:\\Users\\O''Neil'")

    def test_backup_waits_for_docker_and_gives_up_cleanly(self):
        with patch.object(auto_backup, "wait_for_docker", return_value=False):
            with tempfile.TemporaryDirectory() as temporary:
                with self.assertRaisesRegex(RuntimeError, "Docker is not running"):
                    auto_backup.run(Path(temporary), Path(temporary) / "backups")
        answers = iter([1, 1, 0])
        with patch.object(auto_backup.subprocess, "run",
                          side_effect=lambda *a, **k: types.SimpleNamespace(returncode=next(answers))), \
                patch.object(auto_backup.time, "sleep"):
            self.assertTrue(auto_backup.wait_for_docker(timeout_s=60, poll_s=0))

    @staticmethod
    def sealed(folder, route="A2_OFFLINE"):
        folder.mkdir()
        (folder / "manifest.json").write_text(json.dumps({"route": route}), encoding="utf-8")

    def test_run_removes_temporary_secret_and_keeps_seven(self):
        with tempfile.TemporaryDirectory() as temporary:
            state, root = Path(temporary) / "state", Path(temporary) / "backups"
            state.mkdir()
            root.mkdir()
            for day in range(1, 10):
                self.sealed(root / f"2026110{day}-030000")
            # Not this installation's: a manual A1 backup with the same kind of name, and another A2's backup.
            self.sealed(root / "20261101-120000", route="A1")
            self.sealed(root / "20261101-030000-0a1b2c3d")
            seen = {}

            def fake_backup(state_dir, output, secret_file):
                seen["secret"] = Path(secret_file).read_text(encoding="utf-8")
                output.mkdir()

            fake_ca = types.SimpleNamespace(unprotect_root=lambda b: b"CODE-CODE-CODE-CODE-CODE",
                                            _restrict=lambda *a, **k: None)
            (state / auto_backup.PHRASE_FILE).write_bytes(b"x")
            with patch.dict(sys.modules, {"tooling.offline_lan_ca": fake_ca,
                                          "lifecycle": types.SimpleNamespace(backup=fake_backup)}):
                with patch.object(auto_backup, "wait_for_docker", return_value=True):
                    written = auto_backup.run(state, root)
            self.assertEqual(seen["secret"], "CODE-CODE-CODE-CODE-CODE")
            self.assertFalse(any(p.name.endswith(".tmp") for p in state.iterdir()))
            self.assertTrue(written.name.endswith("-" + auto_backup.installation_id(state)))
            self.assertTrue((root / "20261101-120000").is_dir())
            self.assertTrue((root / "20261101-030000-0a1b2c3d").is_dir())
            remaining = [p.name for p in auto_backup.own_backups(root, state)]
            self.assertEqual(len(remaining), auto_backup.KEEP)
            self.assertEqual(len(list(root.iterdir())), auto_backup.KEEP + 2)
            # A restored installation leaves the backups without an id to the original.
            auto_backup.mark_restored(state)
            self.assertEqual(auto_backup.own_backups(root, state), [written])
            self.assertIn(written.name, remaining)
            self.assertTrue(all(re.match(r"\d{8}-\d{6}", name) for name in remaining))


if __name__ == "__main__":
    unittest.main()


class DockerAutostartTest(unittest.TestCase):
    def test_sign_in_task_is_delayed_and_has_no_console(self):
        with tempfile.TemporaryDirectory() as temporary:
            calls = []
            with patch.object(auto_backup.sys, "platform", "win32"), \
                    patch.object(auto_backup, "_windowless_python", return_value="pythonw.exe"), \
                    patch.object(auto_backup.subprocess, "run",
                                 side_effect=lambda args, **k: calls.append(args)
                                 or types.SimpleNamespace(returncode=0, stdout="absent\n")):
                self.assertEqual(auto_backup.ensure_docker_autostart(Path(temporary), "python.exe"), "enabled")
            script = calls[0][-1]
            self.assertIn(f"-TaskName 'MK8DX start {auto_backup.installation_id(Path(temporary))}'", script)
            self.assertIn("-AtLogOn -User $who", script)
            self.assertIn("$t.Delay='PT2M'", script)
            self.assertIn("-MultipleInstances IgnoreNew", script)
            self.assertIn("pythonw.exe", script)
            self.assertIn("windows_startup.py", script)

    def test_missing_windowless_python_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(auto_backup.sys, "platform", "win32"), \
                    patch.object(auto_backup, "_windowless_python", return_value=None):
                self.assertEqual(auto_backup.ensure_docker_autostart(Path(temporary), "python.exe"),
                                 "pythonw-not-found")

    def test_turning_off_start_removes_old_task(self):
        calls = []
        with patch.object(auto_backup.sys, "platform", "win32"), \
                patch.object(auto_backup.subprocess, "run",
                             side_effect=lambda args, **k: calls.append(args)
                             or types.SimpleNamespace(returncode=0, stdout="removed\n")):
            self.assertEqual(auto_backup.disable_docker_autostart(Path("C:/MK8DX/LAN")), "off")
        ident = auto_backup.installation_id(Path("C:/MK8DX/LAN"))
        self.assertIn(f"Unregister-ScheduledTask -TaskName 'MK8DX start {ident}'", calls[0][-1])
        self.assertIn("Get-ScheduledTask -TaskName 'MK8DX start'", calls[1][-1])  # old fixed name, this state only


class TaskNamePerInstallationTest(unittest.TestCase):
    """R7: two A2 installations for one Windows user must not take over each other's scheduled jobs."""

    def test_two_state_folders_get_two_names_and_one_folder_keeps_its_name(self):
        first, second = Path("C:/Users/a/AppData/Local/MK8DX/LAN"), Path("C:/Users/a/AppData/Local/MK8DX/LAN-test")
        self.assertNotEqual(auto_backup.task_name("MK8DX backup", first), auto_backup.task_name("MK8DX backup", second))
        self.assertEqual(auto_backup.task_name("MK8DX backup", first), auto_backup.task_name("MK8DX backup", Path(str(first))))
        self.assertRegex(auto_backup.task_name("MK8DX start", first), r"^MK8DX start [0-9a-f]{8}$")

    def test_old_fixed_name_task_goes_only_when_it_runs_for_this_state(self):
        state = Path("C:/MK8DX/LAN")
        for stdout, expected in (("removed\n", "removed"), ("other\n", "other"), ("absent\n", "absent")):
            calls = []
            with patch.object(auto_backup.sys, "platform", "win32"), \
                    patch.object(auto_backup.subprocess, "run", side_effect=lambda args, **k: calls.append(args)
                                 or types.SimpleNamespace(returncode=0, stdout=stdout)):
                self.assertEqual(auto_backup._remove_legacy_task("MK8DX backup", state), expected)
            script = calls[0][-1]
            self.assertIn(f'--state-dir "{state}"', script)
            self.assertLess(script.index("'other'"), script.index("Unregister-ScheduledTask"))

    def test_old_job_of_another_installation_stays_on_linux_and_macos(self):
        state = Path("/home/a/.local/share/mk8dx/lan")
        for platform in ("linux", "darwin"):
            with patch.object(auto_backup.sys, "platform", platform), \
                    patch("tooling.host_platform.scheduled_text", return_value="ExecStart=run --state-dir /other"), \
                    patch("tooling.host_platform.unschedule") as unschedule:
                self.assertEqual(auto_backup._remove_legacy_task("MK8DX backup", state), "other")
            unschedule.assert_not_called()
            with patch.object(auto_backup.sys, "platform", platform), \
                    patch("tooling.host_platform.scheduled_text", return_value=f"ExecStart=run --state-dir {state}"), \
                    patch("tooling.host_platform.unschedule", return_value="removed") as unschedule:
                self.assertEqual(auto_backup._remove_legacy_task("MK8DX backup", state), "removed")
            unschedule.assert_called_once_with("MK8DX backup")
