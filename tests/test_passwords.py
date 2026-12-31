import argparse
import logging
import os
import unittest
from unittest.mock import MagicMock, patch

from inc.public_includes import read_xml, set_creds
from py3270 import EmulatorBase
from tests.test_phosphor import make_mainframe

CONFIG = os.path.join(os.path.dirname(__file__), "..", "default.xml")
MARKER = "Marker-Pw-7"
ACCOUNT = [{"user": "uid1", "password": MARKER}]


def private_module(current):
    module = MagicMock()
    module.return_password_reset_string.return_value = current
    return {"inc.private_includes": module}


def args(**kwargs):
    values = dict(
        user="uid1", password=None, appuser=None, apppassword=None, check_app=True
    )
    values.update(kwargs)
    return argparse.Namespace(**values)


class TestPasswordsStayOutOfLogs(unittest.TestCase):
    def test_typed_strings_are_redacted(self):
        sp = MagicMock()
        sp.stdout.readline.side_effect = ["U F U C(fake) I 2 24 80 0 0 0x0 0.0", "ok"]
        em = EmulatorBase(_sp=sp)
        with self.assertLogs(level=logging.DEBUG) as logs:
            em.send_string(MARKER)
        self.assertNotIn(MARKER, "\n".join(logs.output))
        self.assertIn(MARKER, sp.stdin.write.call_args.args[0])

    def test_password_change_does_not_log_the_password(self):
        mf = make_mainframe()
        mf.sleep = 0
        mf.em = MagicMock()
        mf.add_password_reset_info(ACCOUNT)
        with patch.dict("sys.modules", private_module("current")):
            with self.assertLogs(level=logging.DEBUG) as logs:
                mf.change_passwords()
        self.assertNotIn(MARKER, "\n".join(logs.output))


class TestPasswordChangeRefusesToGuess(unittest.TestCase):
    def assert_nothing_sent(self, accounts, modules):
        mf = make_mainframe()
        mf.sleep = 0
        mf.em = MagicMock()
        mf.add_password_reset_info(accounts)
        with patch.dict("sys.modules", modules):
            with self.assertRaises(SystemExit):
                mf.change_passwords()
        self.assertEqual(mf.em.mock_calls, [])

    def test_without_the_private_module(self):
        self.assert_nothing_sent(ACCOUNT, {"inc.private_includes": None})

    def test_with_an_account_lacking_a_password(self):
        accounts = ACCOUNT + [{"user": "uid2", "password": None}]
        self.assert_nothing_sent(accounts, private_module("current"))

    def test_shipped_config_has_no_passwords(self):
        for account in read_xml(CONFIG, "account"):
            self.assertIsNone(account["password"])


class TestPasswordSources(unittest.TestCase):
    def test_environment(self):
        env = {"PHOSPHOR_PASSWORD": "one", "PHOSPHOR_APP_PASSWORD": "two"}
        with patch.dict(os.environ, env):
            creds = set_creds(args())
        self.assertEqual(creds["vtamcredentials"]["password"], "one")
        self.assertEqual(creds["appcredentials"]["password"], "two")

    def test_prompt(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("sys.stdin.isatty", return_value=True):
                with patch("getpass.getpass", return_value="typed"):
                    creds = set_creds(args())
        self.assertEqual(creds["appcredentials"]["password"], "typed")

    def test_clear_error_without_a_terminal(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("sys.stdin.isatty", return_value=False):
                with self.assertRaises(SystemExit):
                    set_creds(args())

    def test_no_prompt_for_modes_without_a_login(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("getpass.getpass") as prompt:
                set_creds(args(check_app=False))
        prompt.assert_not_called()


if __name__ == "__main__":
    unittest.main()
