import os
import unittest
from unittest.mock import MagicMock

from py3270 import EmulatorBase
from tests.test_phosphor import make_mainframe


class TestEmulatorInput(unittest.TestCase):
    def setUp(self):
        sp = MagicMock()
        sp.stdout.readline.side_effect = ["status", "ok"] * 10
        self.em = EmulatorBase(_sp=sp)

    def test_quotes_and_backslashes_are_escaped(self):
        self.em.exec_command = MagicMock()
        self.em.send_string('a"b\\c')
        self.em.exec_command.assert_called_once_with('String("a\\"b\\\\c")')

    def test_control_characters_are_rejected(self):
        for value in ("a\nQuit", "a\rb", "a\tb", "a\x00b", "a\x7fb"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(ValueError) as ctx:
                    self.em.send_string(value)
                self.assertNotIn(value, str(ctx.exception))
        self.em.sp.stdin.write.assert_not_called()


class TestScreenPaths(unittest.TestCase):
    def setUp(self):
        self.mf = make_mainframe()
        self.mf.em = MagicMock()
        self.mf.make_path_to_file = MagicMock()

    def saved_path(self, name):
        self.mf.save_screen_specific(name)
        command = self.mf.em.exec_command.call_args.args[0]
        path = command[len("printtext(html,") : -1]
        self.mf.make_path_to_file.assert_called_with(path)
        return path

    def test_ordinary_paths_are_unchanged(self):
        for name in ("app/uid1/env1/app_error/a/b/abc.html", "localhost_3270.html"):
            self.assertEqual(self.saved_path(name), name)
        self.assertEqual(self.saved_path("login/ok/a@#$.html"), "login/ok/a@#$.html")

    def test_traversal_stays_under_the_output_directory(self):
        for name in ("login/user_valid/../../../x.html", "/etc/x.html", "cics/a/./.."):
            path = self.saved_path(name)
            self.assertFalse(os.path.isabs(path), path)
            self.assertNotIn("..", path.split("/"))

    def test_command_delimiters_are_encoded(self):
        path = self.saved_path('cics/a,b)c"d e\\f.html')
        self.assertEqual(path, "cics/a%2Cb%29c%22d%20e%5Cf.html")


if __name__ == "__main__":
    unittest.main()
