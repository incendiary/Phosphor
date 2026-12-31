import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestVersion(unittest.TestCase):
    def test_package_and_changelog_agree(self):
        package = re.search(
            r'^version = "(.+)"$', (ROOT / "pyproject.toml").read_text(), re.M
        )
        changelog = re.search(
            r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(), re.M
        )
        self.assertEqual(changelog.group(1), package.group(1))


if __name__ == "__main__":
    unittest.main()
