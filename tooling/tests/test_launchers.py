"""The launchers people double-click: they must parse, stay ASCII where Windows reads them as ANSI, and use CRLF."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CMD_FILES = ("Start-MK8DX.cmd", "Start-MK8DX-LAN.cmd", "Start-MK8DX-No-Docker.cmd", "Manage-MK8DX-No-Docker.cmd")


class LauncherTest(unittest.TestCase):
    def test_cmd_files_are_ascii_with_crlf(self):
        for name in CMD_FILES:
            data = (ROOT / name).read_bytes()
            with self.subTest(name):
                data.decode("ascii")
                self.assertNotIn(b"\n", data.replace(b"\r\n", b""), "bare LF line ending")

    def test_cmd_files_give_windows_powershell_its_own_modules(self):
        # Started from a PowerShell 7 terminal, powershell.exe inherits PowerShell 7's PSModulePath and then
        # cannot load Get-FileHash or Get-Date. Each launcher clears it before it starts powershell.exe.
        for name in CMD_FILES:
            lines = [line.strip() for line in (ROOT / name).read_text(encoding="ascii").splitlines()
                     if not line.strip().lower().startswith("rem ")]
            with self.subTest(name):
                self.assertIn('set "PSModulePath="', lines)
                first_powershell = next(i for i, line in enumerate(lines) if "powershell" in line.lower())
                self.assertLess(lines.index('set "PSModulePath="'), first_powershell)

    def test_powershell_launcher_is_ascii_and_parses(self):
        for name in ("start-mk8dx.ps1", "mk8dx-ui.ps1"):
            script = ROOT / "tooling" / name
            script.read_bytes().decode("ascii")  # Windows PowerShell 5.1 reads a BOM-less file as ANSI
            shell = shutil.which("pwsh") or shutil.which("powershell")
            if shell is None:
                self.skipTest("no PowerShell on this host")
            check = ("$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
                     f"'{script}',[ref]$t,[ref]$e);$e.Count")
            result = subprocess.run([shell, "-NoProfile", "-Command", check], capture_output=True, text=True,
                                    timeout=120)
            with self.subTest(name):
                self.assertEqual(result.stdout.strip().splitlines()[-1], "0", result.stdout + result.stderr)

    def test_launcher_ui_is_plain_when_redirected(self):
        # Captured output (a log, a CI job) gets no animation, no colour codes and the same words the guides quote.
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell is None:
            self.skipTest("no PowerShell on this host")
        result = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 str(ROOT / "tooling" / "mk8dx-ui.ps1"), "-Demo"],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        for words in ("T I M E   T R I A L S", "[LAP 1/4] Checking Python", "The spinner returned 42.",
                      "OK  Done.", "!!  That step did not finish.", "FINISH"):
            self.assertIn(words, result.stdout)
        self.assertNotIn("\x1b", result.stdout)
        self.assertNotIn("\r", result.stdout.replace("\r\n", "\n"))

    def test_shell_launcher_parses(self):
        shell = shutil.which("sh")
        if shell is None:
            self.skipTest("no sh on this host")
        for name in ("start-mk8dx.sh", "mk8dx-ui.sh"):
            script = ROOT / "tooling" / name
            script.read_bytes().decode("ascii")
            result = subprocess.run([shell, "-n", str(script)], capture_output=True, text=True)
            with self.subTest(name):
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_shell_ui_is_plain_when_redirected(self):
        # The Linux/macOS counterpart of the PowerShell demo test: same words, no escape codes, no carriage returns.
        shell = shutil.which("sh")
        if shell is None:
            self.skipTest("no sh on this host")
        result = subprocess.run([shell, str(ROOT / "tooling" / "mk8dx-ui.sh"), "--demo"],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        for words in ("T I M E   T R I A L S", "[LAP 1/4] Checking Python", "OK  Done.",
                      "!!  That step did not finish.", "FINISH"):
            self.assertIn(words, result.stdout)
        self.assertNotIn("\x1b", result.stdout)
        self.assertNotIn("\r", result.stdout)


class PackageVersionTest(unittest.TestCase):
    """The header names the release the package was made for (PACKAGE_MANIFEST.json); a source checkout has none."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.package = Path(self.temporary.name) / "package"
        (self.package / "tooling").mkdir(parents=True)
        for name in ("start-mk8dx.sh", "mk8dx-ui.sh", "mk8dx-ui.ps1"):
            shutil.copyfile(ROOT / "tooling" / name, self.package / "tooling" / name)
        (self.package / "PACKAGE_MANIFEST.json").write_text(json.dumps(
            {"schemaVersion": "mk8dx.host-bundle.v1", "revision": "v9.8.7", "files": {}}, indent=2) + "\n",
            encoding="utf-8")
        self.environment = {**os.environ, "MK8DX_LANGUAGE": "en", "MK8DX_PLAIN": "1", "MK8DX_SKIP_COUNTDOWN": "1"}

    def tearDown(self):
        self.temporary.cleanup()

    def test_windows_header(self):
        shells = [shell for shell in (shutil.which("pwsh"), shutil.which("powershell")) if shell]
        if not shells:
            self.skipTest("no PowerShell on this host")
        for shell in dict.fromkeys(shells):
            command = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                       str(self.package / "tooling" / "mk8dx-ui.ps1"), "-Show", "Header", "-ShowSubtitle", "test"]
            with self.subTest(shell):
                shown = subprocess.run(command, capture_output=True, text=True, timeout=120, env=self.environment)
                self.assertIn("package v9.8.7", shown.stdout, shown.stderr)
        (self.package / "PACKAGE_MANIFEST.json").unlink()
        shown = subprocess.run(command, capture_output=True, text=True, timeout=120, env=self.environment)
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertNotIn("package", shown.stdout)

    def test_linux_and_macos_header(self):
        shell = shutil.which("sh")
        if shell is None or os.name == "nt":
            self.skipTest("the sh launcher is for Linux and macOS")
        stub = Path(self.temporary.name) / "bin"
        stub.mkdir()
        # The launcher stops at its first check, right after the header.
        (stub / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (stub / "python3").chmod(0o755)
        self.environment["PATH"] = f"{stub}{os.pathsep}{self.environment['PATH']}"
        shown = subprocess.run([shell, str(self.package / "tooling" / "start-mk8dx.sh"),
                                str(Path(self.temporary.name) / "state")],
                               capture_output=True, text=True, timeout=120, env=self.environment)
        self.assertNotEqual(shown.returncode, 0)
        self.assertIn("package v9.8.7", shown.stdout, shown.stderr)


if __name__ == "__main__":
    unittest.main()
