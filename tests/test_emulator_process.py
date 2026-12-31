import os
import stat
import sys
import tempfile
import threading
import unittest

from py3270 import EmulatorBase

# Stands in for s3270: answers each command line with a status line and "ok".
FAKE_S3270 = """#!{python}
import sys
for line in iter(sys.stdin.readline, ""):
    print("U F U C(fake) I 2 24 80 0 0 0x0 0.0")
    print("ok", flush=True)
"""


class TestEmulatorProcess(unittest.TestCase):
    def test_command_reaches_the_emulator(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "s3270")
            with open(fake, "w") as f:
                f.write(FAKE_S3270.format(python=sys.executable))
            os.chmod(fake, stat.S_IRWXU)

            class Emulator(EmulatorBase):
                s3270_executable = fake

            em = Emulator()
            worker = threading.Thread(
                target=em.connect, args=("localhost:3270",), daemon=True
            )
            try:
                worker.start()
                worker.join(5)
                self.assertFalse(worker.is_alive(), "connect() hung")
            finally:
                em.sp.kill()
                worker.join(5)
                em.sp.communicate()


if __name__ == "__main__":
    unittest.main()
