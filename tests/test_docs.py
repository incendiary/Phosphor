import os
import re
import shlex
import stat
import unittest
from pathlib import Path
from unittest.mock import patch

from inc.public_includes import do_setup
from tests.test_export import ExportTest, FakeBroker

ROOT = Path(__file__).resolve().parent.parent
BROKER = {"PHOSPHOR_MQ_USER": "u", "PHOSPHOR_MQ_PASSWORD": "p"}


def documented_commands():
    """Every Phosphor command line in the README and the compose file."""
    readme = (ROOT / "README.md").read_text()
    lines = []
    for block in re.findall(r"^```\w*\n(.*?)^```", readme, re.M | re.S):
        lines += block.replace("\\\n", " ").splitlines()
    compose = (ROOT / "docker-compose.yml").read_text()
    lines += re.findall(r"#\s+(docker compose .*)", compose)

    for line in lines:
        line = line.replace("<host>:<port>", "host:23")
        line = re.sub(r"<[^>]+>", "x", line).split("#")[0].rstrip(" &")
        words = shlex.split(line)
        for index in reversed(range(len(words))):
            if words[index] in ("phosphor", "phosphor.py"):
                argv = words[index + 1 :]
                if argv and argv[0].startswith("-") and argv != ["--help"]:
                    yield argv
                break


class TestDocumentedCommands(unittest.TestCase):
    def test_every_command_is_accepted(self):
        commands = list(documented_commands())
        self.assertGreater(len(commands), 8)
        for argv in commands:
            with self.subTest(" ".join(argv)):
                with patch.dict(os.environ, BROKER), patch("sys.stderr"):
                    with patch("sys.argv", ["phosphor"] + argv):
                        do_setup()

    def test_help_says_the_port_is_required(self):
        with patch("sys.argv", ["phosphor", "--help"]), patch("sys.stdout") as out:
            with self.assertRaises(SystemExit):
                do_setup()
        text = "".join(c.args[0] for c in out.write.call_args_list)
        self.assertIn("HOST:PORT", text)
        self.assertNotIn("[:PORT]", text)


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.text = " ".join((ROOT / "README.md").read_text().split())

    def test_states_the_terms_and_limits(self):
        for phrase in (
            "Authorised use only",
            "no warranty",
            "responsibility",
            "TLS is not built in",
            "stunnel",
            "does not confirm that the host accepted",
        ):
            self.assertIn(phrase, self.text)

    def test_no_compose_scaling_without_a_command(self):
        self.assertNotIn("--scale", self.text)
        self.assertNotIn("--scale", (ROOT / "docker-compose.yml").read_text())

    def test_compose_keeps_the_results(self):
        compose = (ROOT / "docker-compose.yml").read_text()
        for folder in ("app", "cics", "login", "dept", "results"):
            self.assertIn(f"./output/{folder}:/app/{folder}", compose)


class TestOutputIsPrivate(ExportTest):
    def test_files_are_readable_by_the_owner_only(self):
        self.addCleanup(os.umask, os.umask(0o022))
        self.export(FakeBroker(codes=[b"abc"]))
        self.assertEqual(stat.S_IMODE(os.stat("out.txt").st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
