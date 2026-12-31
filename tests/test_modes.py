import unittest
from unittest.mock import MagicMock, patch

import phosphor
from tests.test_phosphor import make_args, make_mainframe

ENVIRONMENTS = [
    {"name": "env1", "default": "true"},
    {"name": "env2", "default": "false"},
]
OVERTYPE = [{"value": "X", "ypos": "1", "xpos": "1"}]


def calls_for(**modes):
    """Run the selected modes against a mocked mainframe and return its calls."""
    with patch("phosphor.MainFrame") as frame, patch("phosphor.read_xml"):
        with patch("time.sleep", side_effect=[None] * 5 + [KeyboardInterrupt]):
            try:
                phosphor._run_target(
                    "host:23",
                    args=make_args(**modes),
                    credentials={},
                    app_list_dict=[],
                    env_list_dict=ENVIRONMENTS,
                    overtype_list_dict=OVERTYPE,
                    region_login_position_list_dict=[],
                    bad_app_codes_list=[],
                    cics_config_list=[],
                    dept_config_list=[],
                    dept_screen_list=[],
                    screen_input_list=[],
                )
            except KeyboardInterrupt:
                pass
    return frame.return_value.method_calls


class TestModeSetup(unittest.TestCase):
    def assert_set_before_login(self, calls, setter, value):
        names = [c[0] for c in calls]
        self.assertIn(setter, names)
        self.assertLess(names.index(setter), names.index("login_to_app"))
        self.assertEqual(calls[names.index(setter)].args, (value,))

    def test_environment_is_set_before_every_login(self):
        for mode in ("check_cics", "cemt_trans", "logmein", "check_app"):
            with self.subTest(mode):
                calls = calls_for(env_switch=True, **{mode: True})
                self.assert_set_before_login(calls, "set_environment", ENVIRONMENTS[1])

    def test_overtype_is_set_before_login(self):
        for mode in ("check_app", "department", "check_cics"):
            with self.subTest(mode):
                calls = calls_for(overtype=True, **{mode: True})
                self.assert_set_before_login(calls, "set_overtype", OVERTYPE)


class TestCemtScrape(unittest.TestCase):
    def test_names_are_exact_and_listed_once(self):
        mf = make_mainframe()
        screen = [
            " Tra(rTaa) Pri( 001 )   Tra(CE@1)  Sta(Ena)",
            " tra(T#$r)",
        ]
        mf.em.screen_get = MagicMock(return_value=screen)
        mf.find_cemt_transactions_on_screen()
        mf.find_cemt_transactions_on_screen()
        self.assertEqual(mf.transaction_codes, ["rTaa", "CE@1", "T#$r"])


if __name__ == "__main__":
    unittest.main()
