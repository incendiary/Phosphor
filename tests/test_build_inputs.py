import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_FILES = {
    "requirements.txt",
    "phosphor.py",
    "inc/",
    "py3270/",
    "default.xml",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
}


class TestImageContents(unittest.TestCase):
    def test_only_runtime_files_are_copied_from_the_build_context(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        runtime = dockerfile[dockerfile.rindex("\nFROM ") :]
        copied = set()
        for line in re.findall(r"^COPY (?!--from)(.+)$", runtime, re.M):
            copied.update(line.split()[:-1])
        self.assertEqual(copied, RUNTIME_FILES)


class TestPinnedInputs(unittest.TestCase):
    def test_base_images_are_pinned_by_digest(self):
        images = re.findall(r"^FROM (\S+)", (ROOT / "Dockerfile").read_text(), re.M)
        self.assertEqual(len(images), 2)
        for image in images:
            self.assertRegex(image, r"@sha256:[0-9a-f]{64}$")

    def test_actions_are_pinned_to_a_commit(self):
        for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
            for action in re.findall(r"uses:\s+(\S+)", workflow.read_text()):
                with self.subTest(workflow=workflow.name, action=action):
                    self.assertRegex(action, r"@[0-9a-f]{40}$")


class TestOneLintAndSecretTool(unittest.TestCase):
    def read(self, name):
        return (ROOT / name).read_text()

    def test_ci_and_hooks_use_ruff_and_gitleaks_only(self):
        for name in (".github/workflows/ci.yml", ".pre-commit-config.yaml"):
            text = self.read(name)
            self.assertIn("ruff", text, name)
            for old in ("flake8", "isort", "detect-secrets", "detect_secrets"):
                self.assertNotIn(old, text, name)
        self.assertIn("ruff check", self.read(".github/workflows/ci.yml"))
        self.assertIn("gitleaks", self.read(".github/workflows/secret-scan.yml"))

    def test_development_dependencies_are_listed_once(self):
        self.assertFalse((ROOT / "requirements-dev.txt").exists())
        self.assertIn('"ruff==', self.read("pyproject.toml"))

    def test_dependabot_updates_the_base_images(self):
        config = self.read(".github/dependabot.yml")
        self.assertIn('package-ecosystem: "docker"', config)


if __name__ == "__main__":
    unittest.main()
