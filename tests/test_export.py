import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

import phosphor
from inc.mq_includes import que_dec

USERS = ["UID1", "uid2", "uid3", "uid4", "uid5"]


class FakeBroker:
    """In-memory stand-in: unacknowledged messages return when it closes."""

    def __init__(self, **queues):
        self.queues = {name: list(bodies) for name, bodies in queues.items()}
        self.unacked = []
        self.tag = self.opened = self.closed = 0

    def connect(self, *_args, **_kwargs):
        self.opened += 1
        return self

    def channel(self):
        return self

    def close(self):
        self.closed += 1
        for _tag, name, body in self.unacked:
            self.queues[name].insert(0, body)
        self.unacked = []

    def queue_declare(self, queue, durable=False, passive=False):
        if passive and queue not in self.queues:
            raise RuntimeError("no such queue")
        count = len(self.queues.setdefault(queue, []))
        return MagicMock(method=MagicMock(message_count=count))

    def basic_get(self, queue, auto_ack=False):
        if not self.queues[queue]:
            return None, None, None
        body = self.queues[queue].pop(0)
        self.tag += 1
        if not auto_ack:
            self.unacked.append((self.tag, queue, body))
        return MagicMock(delivery_tag=self.tag), None, body

    def basic_ack(self, delivery_tag=0, multiple=False):
        # As in AMQP, tag 0 with multiple=True acknowledges everything.
        if multiple and not delivery_tag:
            delivery_tag = self.tag
        self.unacked = [
            item
            for item in self.unacked
            if not (item[0] <= delivery_tag if multiple else item[0] == delivery_tag)
        ]


class ExportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        accounts = "".join(f"<account><user>{u}</user></account>" for u in USERS)
        with open("config.xml", "w") as f:
            f.write(
                f"<data>{accounts}<environment><name>env1</name>"
                "<default>true</default></environment>"
                "<application><type>app_auth</type></application></data>"
            )

    def run_main(self, broker, *argv):
        login = {"PHOSPHOR_MQ_USER": "u", "PHOSPHOR_MQ_PASSWORD": "p"}
        command = ["phosphor", "-cfg", "config.xml", "-mq", "host", *argv]
        with patch.dict(os.environ, login), patch("sys.argv", command):
            with patch("pika.BlockingConnection", broker.connect):
                try:
                    phosphor.main()
                except SystemExit as exit_:
                    return exit_.code
                finally:
                    # What a real broker does when the process ends.
                    broker.close()
                    broker.closed -= 1

    def export(self, broker, path="out.txt"):
        return self.run_main(broker, "-mane", "True", "-q", "Codes", "-fo", path)

    def excel(self, broker, *argv):
        return self.run_main(broker, "-x", "True", *argv)


class TestManualExport(ExportTest):
    def test_entries_are_written_then_removed(self):
        broker = FakeBroker(codes=[b"abc", b"def"])
        self.assertFalse(self.export(broker))
        with open("out.txt") as f:
            self.assertEqual(f.read(), "abc\ndef\n")
        self.assertEqual(broker.queues["codes"], [])

    def test_queue_is_kept_if_the_file_cannot_be_written(self):
        broker = FakeBroker(codes=[b"abc"])
        self.assertTrue(self.export(broker, "missing/out.txt"))
        self.assertEqual(broker.queues["codes"], [b"abc"])

    def test_existing_file_is_not_overwritten(self):
        with open("out.txt", "w") as f:
            f.write("earlier\n")
        broker = FakeBroker(codes=[b"abc"])
        self.assertTrue(self.export(broker))
        with open("out.txt") as f:
            self.assertEqual(f.read(), "earlier\n")
        self.assertEqual(broker.queues["codes"], [b"abc"])


class TestExcelExport(ExportTest):
    def queues(self, **extra):
        return FakeBroker(**extra)

    def rows(self, path="Example.xlsx"):
        sheet = load_workbook(path)["env1"]
        return [list(row) for row in sheet.iter_rows(values_only=True)]

    def test_queue_text_is_never_a_formula(self):
        codes = ["=1+1", "+1+1", "-1+1", "@SUM(A1)", "#N/A"]
        broker = FakeBroker(uid2_env1_app_auth=[c.encode() for c in codes])
        self.excel(broker)
        sheet = load_workbook("Example.xlsx")["env1"]
        cells = [sheet.cell(row=row, column=1) for row in range(3, sheet.max_row + 1)]
        self.assertEqual([c.value for c in cells], codes)
        self.assertEqual({c.data_type for c in cells}, {"s"})

    def test_adding_results_does_not_rescan_the_sheet(self):
        # Count the openpyxl calls: one that grows with the square of the
        # results makes a full queue take many minutes.
        codes = [b"%03d" % n for n in range(300)]
        broker = FakeBroker(uid1_env1_app_auth=codes, uid2_env1_app_auth=codes)
        calls = []

        def counted(real):
            def wrapper(*args, **kwargs):
                calls.append(1)
                return real(*args, **kwargs)

            return wrapper

        with patch.object(Worksheet, "cell", counted(Worksheet.cell)):
            for name in ("max_row", "max_column"):
                real = getattr(Worksheet, name).fget
                patcher = patch.object(Worksheet, name, property(counted(real)))
                patcher.start()
                self.addCleanup(patcher.stop)
            self.assertFalse(self.excel(broker))
        self.assertLess(len(calls), 10 * 600)
        self.assertEqual(len(self.rows()), 302)
        self.assertEqual(self.rows()[-1][:3], ["299", "app_auth", "app_auth"])

    def test_codes_differing_only_in_capitals_share_a_row(self):
        broker = FakeBroker(uid1_env1_app_auth=[b"abc"], uid2_env1_app_auth=[b"ABC"])
        self.excel(broker)
        self.assertEqual(
            self.rows()[2:], [["abc", "app_auth", "app_auth", None, None, None]]
        )

    def test_an_account_with_no_name_does_not_hide_later_users(self):
        with open("config.xml") as f:
            config = f.read().replace("<user>uid2</user>", "<user></user>")
        with open("config.xml", "w") as f:
            f.write(config)
        self.assertFalse(self.excel(FakeBroker(uid3_env1_app_auth=[b"abc"])))
        self.assertEqual(self.rows()[2][:4], ["abc", None, None, "app_auth"])

    def test_users_share_a_row_and_every_user_is_written(self):
        broker = FakeBroker(
            uid1_env1_app_auth=[b"abc"],
            uid2_env1_app_auth=[b"abc"],
            uid5_env1_app_auth=[b"abc"],
        )
        self.assertFalse(self.excel(broker))
        self.assertEqual(self.rows()[1][1:], USERS)
        self.assertEqual(
            self.rows()[2:],
            [["abc", "app_auth", "app_auth", None, None, "app_auth"]],
        )
        self.assertEqual([q for q in broker.queues.values() if q], [])

    def test_second_run_leaves_the_first_workbook_alone(self):
        broker = FakeBroker(uid2_env1_app_auth=[b"abc"])
        self.excel(broker)
        first = self.rows()
        broker.queues["uid2_env1_app_auth"] = [b"xyz"]
        self.assertTrue(self.excel(broker))
        self.assertEqual(self.rows(), first)
        self.assertEqual(broker.queues["uid2_env1_app_auth"], [b"xyz"])

    def test_output_name_can_be_chosen(self):
        self.excel(FakeBroker(uid2_env1_app_auth=[b"abc"]), "-fo", "mine.xlsx")
        self.assertEqual(self.rows("mine.xlsx")[2][0], "abc")

    def test_queue_is_kept_if_the_workbook_cannot_be_written(self):
        broker = FakeBroker(uid2_env1_app_auth=[b"abc"])
        self.assertTrue(self.excel(broker, "-fo", "missing/out.xlsx"))
        self.assertEqual(broker.queues["uid2_env1_app_auth"], [b"abc"])

    def test_one_connection_is_opened_and_closed(self):
        broker = FakeBroker(uid2_env1_app_auth=[b"abc", b"def"])
        self.excel(broker)
        self.assertEqual((broker.opened, broker.closed), (1, 1))

    def test_test_data_generator_is_gone(self):
        broker = FakeBroker(uid2_env1_app_auth=[b"abc"])
        self.assertEqual(self.excel(broker, "-xgen", "True"), 2)
        self.assertEqual(broker.queues["uid2_env1_app_auth"], [b"abc"])


class TestQueueNames(unittest.TestCase):
    def test_destructive_delete_uses_the_same_name_as_declare(self):
        channel = MagicMock()
        que_dec(channel, "UID1_env1_app", destructive=True)
        channel.queue_delete.assert_called_once_with(queue="uid1_env1_app")


if __name__ == "__main__":
    unittest.main()
