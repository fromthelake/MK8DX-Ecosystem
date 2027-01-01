"""The torch and torchvision versions of the Tournament tools are named in three files that must agree.

setup_torch.py installs the hardware-specific wheels first; the lock file then constrains the same base
versions, and the extraction package's [vision] extra requires them. Dependabot changes only the last two."""
import importlib.util
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "packages/tournament-extraction/python"
LOCK = ROOT / "tooling/tournament/requirements.lock.txt"
SELECTOR = PACKAGE / "src/mk8dx_tournament_extraction/setup_torch.py"


def pins(lines):
    """{'torch': version, 'torchvision': version} of the exact pins in requirement lines."""
    found = {}
    for line in lines:
        match = re.fullmatch(r"(torch|torchvision)==([^\s;#]+)", line.strip())
        if match:
            found[match[1]] = match[2]
    return found


def selector():
    spec = importlib.util.spec_from_file_location("_setup_torch_pins", SELECTOR)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    return {"torch": module.TORCH_VERSION, "torchvision": module.TORCHVISION_VERSION}


class TournamentTorchPins(unittest.TestCase):
    def test_pyproject_lock_and_selector_name_the_same_versions(self):
        project = tomllib.loads((PACKAGE / "pyproject.toml").read_text(encoding="utf-8"))
        wanted = selector()
        self.assertEqual(pins(project["project"]["optional-dependencies"]["vision"]), wanted,
                         "pyproject.toml [vision] differs from setup_torch.py")
        self.assertEqual(pins(LOCK.read_text(encoding="utf-8").splitlines()), wanted,
                         "requirements.lock.txt differs from setup_torch.py")


if __name__ == "__main__":
    unittest.main()
