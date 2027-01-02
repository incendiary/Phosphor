import logging
import re
import sys
import time

from py3270 import WaitError

logger = logging.getLogger(__name__)


class CemtMixin:
    """CEMT transaction enumeration methods."""

    def find_cemt_transactions_on_screen(self):
        for data_line in self.em.screen_get():
            for code in re.findall(r"tra\(\s*([^)\s]+)\s*\)", data_line, re.I):
                # Pages overlap and the last one is read twice.
                if code not in self.transaction_codes:
                    self.transaction_codes.append(code)

    def get_cemt_transactions(self):
        try:
            self._scrape_cemt_transactions()
        except WaitError:
            logger.error("Screen stayed blank: stopping, keeping what was found")
            sys.exit(1)
        finally:
            # Whatever ends the scrape, record what it collected.
            self._record_cemt_transactions()

    def _scrape_cemt_transactions(self):
        self.em.send_clear()
        self.em.send_string("cemt")
        self.em.send_enter()
        self.em.send_string("i trans")
        self.em.send_enter()
        logger.info("Should be in CEMT trans. Starting Scrape")
        logger.info("\tIdentifying Transaction Codes:")

        self.find_cemt_transactions_on_screen()
        self.em.send_pf8()

        while self.count_occurances_in_screen("+") >= 2:
            self.find_cemt_transactions_on_screen()
            time.sleep(0.05)
            self.em.send_pf8()

        else:
            if len(self.transaction_codes) > 0:
                self.find_cemt_transactions_on_screen()
            else:
                logger.error("Unexpected Screen")
                sys.exit(1)

    def _record_cemt_transactions(self):
        chunks = [
            self.transaction_codes[x : x + 5]
            for x in range(0, len(self.transaction_codes), 5)
        ]
        for code in self.transaction_codes:
            self.db.record(self.target, "cemt", code, "found")
        for chunk in chunks:
            logger.info("\t\t%s", chunk)
