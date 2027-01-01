"""Every exact version a Tournament package asks for must be the one in the Tools package's lock file.

The installer gives pip the lock file and the packages with their extras together. Two different exact versions of one
distribution cannot be installed: PySide6 6.12.1 in the lock against 6.12.0 in the [gui] extras made the Tools packages
v0.2.13 to v0.2.15 impossible to install, and CI installed without the Qt GUI."""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "tooling/tournament/requirements.lock.txt"
PROJECTS = ("packages/tournament-connected/python", "packages/tournament-extraction/python",
            "packages/icon-matcher/python", "apps/tournament-processor", "apps/tournament-live")


def exact(requirement):
    """(normalised name, version) of an exact pin, or None."""
    match = re.match(r"([A-Za-z0-9._-]+)(?:\[[^\]]*\])?==([^\s;#,]+)", requirement.strip())
    return (re.sub(r"[-_.]+", "-", match[1]).lower(), match[2]) if match else None


class TournamentLockPins(unittest.TestCase):
    def test_every_exact_pin_of_the_packages_is_the_locked_version(self):
        lock = dict(filter(None, map(exact, LOCK.read_text(encoding="utf-8").splitlines())))
        checked, wrong = 0, []
        for folder in PROJECTS:
            project = tomllib.loads((ROOT / folder / "pyproject.toml").read_text(encoding="utf-8"))["project"]
            wanted = [*project.get("dependencies", ()),
                      *(r for extra in project.get("optional-dependencies", {}).values() for r in extra)]
            for name, version in filter(None, map(exact, wanted)):
                if name.startswith("mk8dx-"):
                    continue  # our own wheels, built with the package
                checked += 1
                if lock.get(name) != version:
                    wrong.append(f"{folder}: {name}=={version}, lock has {lock.get(name)}")
        self.assertEqual([], wrong)
        self.assertGreater(checked, 10)


if __name__ == "__main__":
    unittest.main()
