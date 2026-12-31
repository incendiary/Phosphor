import logging
import re
import sys
import time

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
                chunks = [
                    self.transaction_codes[x : x + 5]
                    for x in range(0, len(self.transaction_codes), 5)
                ]
                for code in self.transaction_codes:
                    self.db.record(self.target, "cemt", code, "found")
                for chunk in chunks:
                    logger.info("\t\t%s", chunk)
            else:
                logger.error("Unexpected Screen")
                sys.exit()
