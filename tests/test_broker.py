import os
import re
import unittest
from unittest.mock import patch

from inc.mq_includes import mq_connect

COMPOSE = os.path.join(os.path.dirname(__file__), "..", "docker-compose.yml")
LOGIN = {"PHOSPHOR_MQ_USER": "tester", "PHOSPHOR_MQ_PASSWORD": "not-a-real-one"}


class TestBrokerLogin(unittest.TestCase):
    def test_login_comes_from_the_environment(self):
        with patch.dict(os.environ, LOGIN), patch("pika.BlockingConnection") as conn:
            mq_connect("broker")
        credentials = conn.call_args.args[0].credentials
        self.assertEqual(credentials.username, "tester")
        self.assertEqual(credentials.password, "not-a-real-one")

    def test_no_default_login(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("pika.BlockingConnection") as conn:
                with self.assertRaises(SystemExit):
                    mq_connect("broker")
        conn.assert_not_called()


class TestComposeFile(unittest.TestCase):
    def setUp(self):
        with open(COMPOSE) as f:
            self.text = f.read()

    def test_ports_are_published_on_loopback_only(self):
        ports = re.findall(r'^\s*- "([\d.:]+)"', self.text, re.M)
        self.assertEqual(len(ports), 2)
        for port in ports:
            self.assertTrue(port.startswith("127.0.0.1:"), port)

    def test_broker_login_has_no_default(self):
        for name in ("RABBITMQ_DEFAULT_USER", "RABBITMQ_DEFAULT_PASS"):
            self.assertRegex(self.text, name + r": \$\{PHOSPHOR_MQ_\w+:\?")


if __name__ == "__main__":
    unittest.main()
