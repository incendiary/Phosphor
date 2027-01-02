import sqlite3
import unittest
from unittest.mock import MagicMock, patch

from inc import mq_includes
from py3270 import EmulatorBase, WaitError
from tests.test_phosphor import make_args, make_mainframe

SIGNATURE = {"string": "Signed Off", "type": "app_auth", "xpos": "1", "ypos": "1"}
UNUSABLE = [b"", b"   ", b"ab\nQuit", b"\xff\xfe"]


class QueueDrained(Exception):
    pass


def queue_of(bodies):
    """A broker connection whose queue holds the given entries."""
    entries = iter(enumerate(bodies, 1))

    def consume(_name):
        for tag, body in entries:
            yield MagicMock(delivery_tag=tag), None, body
            return
        raise QueueDrained

    connection = MagicMock()
    connection.channel.return_value.consume.side_effect = consume
    return connection


class LoopTest(unittest.TestCase):
    def setUp(self):
        self.mf = make_mainframe()
        self.mf.sleep = 0
        self.mf.em = MagicMock()
        self.mf.db = MagicMock()
        self.mf.save_screen_specific = MagicMock()
        self.mf.environment = {"name": "env1", "default": "true"}
        self.mf.username_field_location_dict = {"xpos": "1", "ypos": "1"}
        self.mf.username_responses_list_dict = [
            dict(SIGNATURE, type="user_valid", string="Known")
        ]
        self.mf.em.string_get.return_value = "Known"
        self.mf.em.string_found.return_value = True
        self.mf.em.screen_get.return_value = ["text"]

    def run_loop(self, module, bodies, call):
        connection = queue_of(bodies)
        with patch(module + ".mq_connect", return_value=connection):
            with patch("time.sleep"):
                with self.assertRaises(QueueDrained):
                    call()
        return connection.channel.return_value

    def apps(self, bodies):
        return self.run_loop(
            "inc.app_mixin",
            bodies,
            lambda: self.mf.check_application([SIGNATURE]),
        )

    def cics(self, bodies):
        self.mf.cics_list_dict = [
            dict(SIGNATURE, type="cics_auth", eypos="1", expos="1")
        ]
        self.mf.em.string_get.return_value = "abcd"
        return self.run_loop("inc.cics_mixin", bodies, self.mf.check_cics_transactions)

    def users(self, bodies):
        return self.run_loop("inc.auth_mixin", bodies, self.mf.check_login)

    def responses(self):
        return [c.args[3] for c in self.mf.db.record.call_args_list]

    def published(self, channel):
        return [c.kwargs["body"] for c in channel.basic_publish.call_args_list]

    def test_bad_app_code_is_skipped_and_the_scan_continues(self):
        self.mf.set_bad_app_codes(["BAD"])
        channel = self.apps([b"bad", b"abc"])
        self.assertEqual(self.responses(), ["app_skipped", "app_auth"])
        self.assertEqual(self.published(channel), ["abc"])
        self.assertEqual(channel.basic_ack.call_count, 2)
        self.mf.em.send_string.assert_called_once_with("abc")

    def test_unusable_app_entries_are_recorded_and_skipped(self):
        channel = self.apps(UNUSABLE + [b"a", b"abc"])
        self.assertEqual(self.responses(), ["app_invalid"] * 5 + ["app_auth"])
        self.assertEqual(self.published(channel), ["abc"])
        self.assertEqual(channel.basic_ack.call_count, 6)

    def test_unusable_cics_entries_are_recorded_and_skipped(self):
        channel = self.cics(UNUSABLE + [b"a", b"abcd"])
        self.assertEqual(self.responses(), ["cics_invalid"] * 5 + ["cics_auth"])
        self.assertEqual(self.published(channel), ["abcd"])

    def test_unusable_user_entries_are_recorded_and_skipped(self):
        channel = self.users(UNUSABLE + [b"a"])
        self.assertEqual(self.responses(), ["user_invalid_entry"] * 4 + ["user_valid"])
        self.assertEqual(channel.basic_ack.call_count, 5)

    def test_listed_cics_transaction_is_never_typed(self):
        channel = self.cics([b"aorq", b"abcd"])
        self.assertEqual(self.responses(), ["cics_skipped", "cics_auth"])
        self.assertEqual(self.published(channel), ["abcd"])
        self.mf.em.send_string.assert_called_once_with("abcd")

    def test_spaces_do_not_get_a_listed_transaction_typed(self):
        self.mf.set_bad_app_codes(["BAD "])
        self.apps([b"bad  ", b" bad"])
        self.assertEqual(self.responses(), ["app_skipped", "app_skipped"])
        self.mf.db.record.reset_mock()
        self.cics([b"aorq ", b" AORQ"])
        self.assertEqual(self.responses(), ["cics_skipped", "cics_skipped"])
        self.mf.em.send_string.assert_not_called()

    def test_text_after_a_listed_transaction_does_not_get_it_typed(self):
        self.mf.set_bad_app_codes(["BAD"])
        self.apps([b"bad x"])
        self.assertEqual(self.responses(), ["app_skipped"])
        self.mf.db.record.reset_mock()
        self.cics([b"AORQ X", b"aorqx", b"aorq,x"])
        self.assertEqual(self.responses(), ["cics_skipped"] * 3)
        self.mf.em.send_string.assert_not_called()

    def test_sign_on_screen_stops_the_scan_and_keeps_the_entry(self):
        # Listed last, and the screen also matches an earlier signature.
        signon = dict(SIGNATURE, type="app_signon")
        connection = queue_of([b"abc", b"def"])
        with patch("inc.app_mixin.mq_connect", return_value=connection):
            with patch("time.sleep"), self.assertLogs("inc.app_mixin", "ERROR") as log:
                with self.assertRaises(SystemExit) as caught:
                    self.mf.check_application([SIGNATURE, signon])
        self.assertEqual(caught.exception.code, 1)
        self.assertIn("Sign-on screen", log.output[0])
        self.mf.db.record.assert_not_called()
        channel = connection.channel.return_value
        channel.basic_publish.assert_not_called()
        channel.basic_ack.assert_not_called()

    def assert_stops_non_zero(self, module, call, body, response):
        connection = queue_of([body, body])
        with patch(module + ".mq_connect", return_value=connection):
            with patch("time.sleep"):
                with self.assertRaises(SystemExit) as caught:
                    call()
        self.assertEqual(caught.exception.code, 1)
        self.assertEqual(self.responses(), [response])
        channel = connection.channel.return_value
        self.assertEqual(self.published(channel), [body.decode()])
        channel.basic_ack.assert_called_once()
        channel.close.assert_called_once()
        connection.close.assert_called_once()
        self.mf.em.terminate.assert_called_once()

    def test_unknown_app_response_stops_non_zero(self):
        self.mf.em.string_found.return_value = False
        self.assert_stops_non_zero(
            "inc.app_mixin",
            lambda: self.mf.check_application([SIGNATURE]),
            b"abc",
            "app_unknown",
        )

    def test_unknown_cics_response_stops_non_zero(self):
        self.mf.cics_list_dict = [
            dict(SIGNATURE, type="cics_auth", eypos="1", expos="1")
        ]
        cases = (("cics_unknown", False), ("cics_unknown_weird", True))
        for response, signature_seen in cases:
            with self.subTest(response):
                self.mf.db.reset_mock()
                self.mf.em.reset_mock()
                self.mf.em.string_found.return_value = signature_seen
                self.mf.em.string_get.return_value = "zzzz"
                self.assert_stops_non_zero(
                    "inc.cics_mixin",
                    self.mf.check_cics_transactions,
                    b"abcd",
                    response,
                )

    def test_unknown_user_response_stops_non_zero(self):
        self.mf.em.string_get.return_value = "something else"
        self.assert_stops_non_zero(
            "inc.auth_mixin", self.mf.check_login, b"uid1", "user_unknown"
        )

    def test_unexpected_cemt_screen_stops_non_zero(self):
        with self.assertRaises(SystemExit) as caught:
            self.mf.get_cemt_transactions()
        self.assertEqual(caught.exception.code, 1)

    def test_blank_screen_is_recorded_as_unknown(self):
        self.mf.em.screen_get.side_effect = WaitError("screen stayed blank")
        connection = queue_of([b"abc"])
        with patch("inc.app_mixin.mq_connect", return_value=connection):
            with patch("time.sleep"), self.assertRaises(SystemExit) as caught:
                self.mf.check_application([SIGNATURE])
        self.assertEqual(caught.exception.code, 1)
        self.assertEqual(self.responses(), ["app_unknown"])
        connection.channel.return_value.basic_ack.assert_called_once()

    def test_entry_stays_queued_if_the_result_cannot_be_stored(self):
        self.mf.db.record.side_effect = sqlite3.OperationalError("disk full")
        for name, call in (("app", self.apps), ("cics", self.cics)):
            with self.subTest(name):
                self.assert_not_acknowledged(call, b"abcd")
        with self.subTest("user"):
            self.assert_not_acknowledged(self.users, b"abcd")

    def assert_not_acknowledged(self, call, body):
        connections = []
        real = queue_of

        def remember(bodies):
            connections.append(real(bodies))
            return connections[-1]

        with patch(__name__ + ".queue_of", remember):
            with self.assertRaises(sqlite3.OperationalError):
                call([body])
        connections[-1].channel.return_value.basic_ack.assert_not_called()


class TestSignatureCase(unittest.TestCase):
    def test_signature_matches_whatever_the_capitals(self):
        mf = make_mainframe()
        mf.em = EmulatorBase(_sp=MagicMock())
        mf.em.string_get = MagicMock(return_value="SIGNED OFF")
        mf.application_list_dict = [SIGNATURE]
        mf.look_for_app_code()
        self.assertEqual(mf.application_response, "app_auth")


class TestBlankScreen(unittest.TestCase):
    def test_gives_up_instead_of_recursing(self):
        em = EmulatorBase(_sp=MagicMock())
        em.exec_command = MagicMock(return_value=MagicMock(data=["   "]))
        with patch("time.sleep"):
            with self.assertRaises(WaitError):
                em.screen_get()


class TestPopulate(unittest.TestCase):
    def test_listed_cics_transactions_are_not_queued(self):
        args = make_args(populate_cics=True)
        queued = set()
        with patch("inc.mq_includes.mq_connect"):
            with patch(
                "inc.mq_includes.mq_basic_publish",
                lambda _channel, _key, body: queued.add(body.upper()),
            ):
                mq_includes.populate_mq(args)
        self.assertIn("ABCD", queued)
        self.assertEqual(queued & set(mq_includes.cicsexceptions), set())


if __name__ == "__main__":
    unittest.main()
