"""An attribute without its "=" is no error in a browser: LiveTrial's update link simply had no address."""
import re
import unittest
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[2] / "apps/timetrials-desktop"


class DashboardAttributes(unittest.TestCase):
    def test_every_link_has_an_equals_sign_before_its_address(self):
        pages = sorted(DESKTOP.glob("*/livetrial/dashboard/index.html"))
        self.assertEqual(2, len(pages))
        for page in pages:
            self.assertEqual([], re.findall(r'<\w+\s+\w+"[^\n]{0,60}', page.read_text(encoding="utf-8")), page)


if __name__ == "__main__":
    unittest.main()
