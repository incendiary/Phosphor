# Derived from work by Soldier of Fortran (@mainframed767), "Copyright GPL 2012".
# Modified by Adam H, 2019-2026.
# SPDX-License-Identifier: GPL-3.0-only

import logging
import sys
import time

logger = logging.getLogger(__name__)


class PasswordMixin:
    """Password-reset automation methods."""

    def add_password_reset_info(self, info):
        self.password_reset_accounts = info

    def change_passwords(self):
        # Check everything before touching the host: a guessed current password
        # or an empty new one can lock accounts out.
        try:
            from inc.private_includes import return_password_reset_string
        except ImportError:
            logger.error("-chg needs inc/private_includes.py (see the README)")
            sys.exit(1)
        if not all(a.get("password") for a in self.password_reset_accounts):
            logger.error("Give every <account> in the config a new password")
            sys.exit(1)
        daily_password_reset = return_password_reset_string()
        new_ypos = self.screen_input["reset_new_password_ypos"]
        new_xpos = self.screen_input["reset_new_password_xpos"]

        self.connect_to_zos()
        for account in self.password_reset_accounts:
            logger.info("connected")
            self.em.wait_for_field()
            logger.info("Changing password for: %s", account["user"])

            self.em.send_string(account["user"])
            self.send_tab_x_times(self.screen_input["reset_current_password_tabs"])
            self.em.send_string(daily_password_reset)
            time.sleep(self.sleep)
            self.send_tab_x_times(self.screen_input["reset_new_password_tabs"])
            self.em.send_string(account["password"], ypos=new_ypos, xpos=new_xpos)
            time.sleep(self.sleep)
            self.em.send_enter()
            self.em.send_string(account["password"], ypos=new_ypos, xpos=new_xpos)
            time.sleep(self.sleep)
            self.em.send_enter()
            time.sleep(self.sleep)
            self.em.reconnect()
