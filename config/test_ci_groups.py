"""CI runs the browser tests in groups at the same time. A file in no group would never run."""

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class BrowserTestGroupTests(SimpleTestCase):
    def test_every_browser_test_is_in_one_group(self):
        root = Path(settings.BASE_DIR)
        grouped = re.findall(r"e2e\.(test_\w+(?:\.\w+)?)", (root / ".github/workflows/ci.yml").read_text())
        expected = {path.stem for path in (root / "e2e").glob("test_*.py")} - {"test_a11y"}  # the slowest file is split by class
        classes = re.findall(r"^class (\w+)", (root / "e2e/test_a11y.py").read_text(), re.MULTILINE)
        self.assertEqual(sorted(grouped), sorted(expected | {f"test_a11y.{name}" for name in classes}))
