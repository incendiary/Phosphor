import contextlib
import io
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

import phosphor
from inc.mq_includes import decode_entry
from inc.public_includes import do_setup, read_xml
from tests.test_phosphor import make_mainframe
from tests.test_scan_loops import SIGNATURE, queue_of

BROKER = {"PHOSPHOR_MQ_USER": "u", "PHOSPHOR_MQ_PASSWORD": "p"}
DEFAULT_CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "default.xml"
)
SCAN = ["-t", "host:23", "-u", "uid1", "-mq", "broker", "-app", "True"]


def parse(argv, env=BROKER):
    with patch.dict(os.environ, env, clear=True):
        with patch("sys.argv", ["phosphor"] + argv), patch("sys.stderr"):
            return do_setup()


def without(flag):
    i = SCAN.index(flag)
    return SCAN[:i] + SCAN[i + 2 :]


class TestUsageErrors(unittest.TestCase):
    def assert_refused(self, argv, env=BROKER):
        with self.assertRaises(SystemExit) as caught:
            parse(argv, env)
        self.assertNotIn(caught.exception.code, (0, None), argv)

    def test_a_complete_command_is_accepted(self):
        self.assertEqual(parse(SCAN).target, "host:23")

    def test_target_needs_a_host_and_a_port(self):
        for target in ("host", "host:", ":23", "host:abc", "host:0", "host:70000"):
            with self.subTest(target):
                self.assert_refused(["-t", target] + without("-t"))

    def test_missing_values(self):
        for flag in ("-t", "-u", "-mq", "-app"):
            with self.subTest(flag):
                self.assert_refused(without(flag))

    def test_two_modes(self):
        self.assert_refused(SCAN + ["-cics", "True"])
        self.assert_refused(SCAN + ["-popa", "True"])

    def test_bulk_auth_with_app_is_one_mode(self):
        self.assertTrue(parse(SCAN + ["-ba", "True"]).bulk_auth)

    def test_queue_modes_need_their_files(self):
        self.assert_refused(["-mq", "broker", "-mane", "True", "-q", "codes"])
        self.assert_refused(["-mq", "broker", "-man", "True", "-f", "in.txt"])

    def test_targets_flag_is_gone(self):
        self.assert_refused(without("-t") + ["--targets", "a:23", "b:23"])

    def test_missing_broker_login_is_reported_before_any_login(self):
        self.assert_refused(SCAN, env={})

    def test_missing_environment_is_reported_before_any_login(self):
        xml = {"environment": []}
        with patch("phosphor.do_setup", return_value=parse(SCAN)):
            with patch("phosphor.read_xml", lambda _f, name: xml.get(name, [])):
                with patch("phosphor.MainFrame") as frame:
                    with patch("phosphor.set_creds"):
                        with self.assertRaises(SystemExit) as caught:
                            phosphor.main()
        self.assertTrue(caught.exception.code)
        frame.assert_not_called()


class TestFailedConnection(unittest.TestCase):
    def test_exits_non_zero_and_says_why(self):
        mf = make_mainframe()
        mf.em = MagicMock()
        mf.em.connect.side_effect = RuntimeError("Connection refused")
        with self.assertLogs("phosphor", "ERROR") as logs:
            with self.assertRaises(SystemExit) as caught:
                mf.connect_to_zos()
        self.assertEqual(caught.exception.code, 1)
        self.assertIn("Connection refused", logs.output[0])


class TestEntryLength(unittest.TestCase):
    def test_entry_must_fit_in_a_file_name(self):
        self.assertTrue(decode_entry(b"a" * 250, 1)[1])
        self.assertFalse(decode_entry(b"a" * 251, 1)[1])
        # Encoded characters take more room in the name.
        self.assertFalse(decode_entry(b"," * 100, 1)[1])


class TestStuckScreen(unittest.TestCase):
    def test_entry_is_recorded_and_removed_before_exiting(self):
        mf = make_mainframe()
        mf.em = MagicMock()
        mf.em.screen_get.return_value = ["DFHAC2001 Transaction not recognised"]
        mf.db = MagicMock()
        mf.save_screen_specific = MagicMock()
        mf.environment = {"name": "env1", "default": "true"}
        connection = queue_of([b"abc"])
        with patch("inc.app_mixin.mq_connect", return_value=connection):
            with self.assertRaises(SystemExit) as caught:
                mf.check_application([SIGNATURE])
        self.assertEqual(caught.exception.code, 1)
        self.assertEqual(mf.db.record.call_args.args[3], "app_stuck")
        channel = connection.channel.return_value
        channel.basic_ack.assert_called_once()
        self.assertEqual(channel.basic_publish.call_args.kwargs["body"], "abc")


class TestScreenInputRequired(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)

    def run_main(self, screen_input, *argv):
        """Run main() with these <screen_input> values; None means no block."""
        config = ET.parse(DEFAULT_CONFIG)
        root = config.getroot()
        root.remove(root.find("screen_input"))
        if screen_input is not None:
            block = ET.SubElement(root, "screen_input")
            for key, value in screen_input.items():
                ET.SubElement(block, key).text = value
        config.write("config.xml")
        command = ["phosphor", "-cfg", "config.xml", "-t", "host:23", *argv]
        environ = {
            "PHOSPHOR_PASSWORD": "p",
            "PHOSPHOR_MQ_USER": "u",
            "PHOSPHOR_MQ_PASSWORD": "p",
        }
        with patch.dict(os.environ, environ), patch("sys.argv", command):
            with patch("phosphor._run_target") as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        phosphor.main()
                    except SystemExit as exit_:
                        return run.called, str(exit_.code)
        return run.called, ""

    def test_missing_positions_stop_the_run_before_connecting(self):
        modes = {
            "-chg": "reset_new_password_ypos",
            "-l": "vtam_password_tabs",
            "-app": "app_password_tabs",
            "-cics": "cesn_password_ypos",
            "-ct": "cesn_user_xpos",
            "-dept": "dept_code_xpos",
        }
        for flag, key in modes.items():
            with self.subTest(flag):
                argv = [flag, "True", "-u", "uid1", "-mq", "host"]
                ran, message = self.run_main(None, *argv)
                self.assertFalse(ran)
                self.assertIn(key, message)

    def test_one_empty_value_is_refused(self):
        values = read_xml(DEFAULT_CONFIG, "screen_input")[0]
        values["reset_new_password_xpos"] = None
        ran, message = self.run_main(values, "-chg", "True")
        self.assertFalse(ran)
        self.assertTrue(message.endswith(": reset_new_password_xpos"), message)

    def test_a_mode_only_needs_its_own_positions(self):
        values = {"reset_current_password_tabs": "1", "reset_new_password_tabs": "2"}
        values.update(reset_new_password_ypos="4", reset_new_password_xpos=" 10 ")
        self.assertEqual(self.run_main(values, "-chg", "True"), (True, ""))
        self.assertEqual(self.run_main(None, "-users", "True", "-mq", "h"), (True, ""))


if __name__ == "__main__":
    unittest.main()
