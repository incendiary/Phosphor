import os
import unittest
from unittest.mock import MagicMock

from inc.public_includes import read_xml
from phosphor import _SCREEN_INPUT_DEFAULTS
from tests.test_phosphor import make_mainframe

CONFIG = os.path.join(os.path.dirname(__file__), "..", "default.xml")


class TestScreenConfig(unittest.TestCase):
    def test_default_config_lists_every_screen_input(self):
        block = read_xml(CONFIG, "screen_input")[0]
        self.assertEqual(block.keys(), _SCREEN_INPUT_DEFAULTS.keys())

    def test_login_uses_configured_tab_count(self):
        mf = make_mainframe()
        mf.em = MagicMock()
        mf.set_screen_input({"vtam_password_tabs": "7"})
        mf.vtam_login()
        sent = [c.args for c in mf.em.exec_command.call_args_list]
        self.assertEqual(sent, [("Tab()",)] * 7)

    def test_user_code_width_follows_configured_columns(self):
        mf = make_mainframe()
        mf.set_department_screen_config(read_xml(CONFIG, "department_screen")[0])
        screen = [" " * 80] * 24
        screen[5] = " " * 10 + "ABC123    EXAMPLE USER".ljust(70)
        mf.em.screen_get = MagicMock(return_value=screen)
        mf.search_user_info()
        self.assertEqual(
            mf.disclosed_accounts, [{"code": "ABC123", "name": "EXAMPLE USER"}]
        )


if __name__ == "__main__":
    unittest.main()
