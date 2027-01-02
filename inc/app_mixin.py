# Derived from work by Soldier of Fortran (@mainframed767), "Copyright GPL 2012".
# Modified by Adam H, 2019-2026.
# SPDX-License-Identifier: GPL-3.0-only

import logging
import sys
import time

from inc.mq_includes import decode_entry, mq_basic_publish, mq_connect, que_dec
from py3270 import WaitError

logger = logging.getLogger(__name__)


class AppMixin:
    """Application-code discovery and bulk-auth testing methods."""

    @property
    def _bulk_prepend(self):
        return "%s_%s_" % (
            self.credentials["appcredentials"]["user"],
            self.environment["name"],
        )

    def make_and_set_folder_path(self):
        self.path_to_folder = None

        if self.environment is not None:
            self.path_to_folder = "app/%s/%s/%s/%s/%s" % (
                self.credentials["appcredentials"]["user"],
                self.environment["name"],
                self.application_response,
                self.app_code[0],
                self.app_code[1],
            )
        else:
            self.path_to_folder = "app/%s/%s/%s/%s" % (
                self.credentials["appcredentials"]["user"],
                self.application_response,
                self.app_code[0],
                self.app_code[1],
            )

    def look_for_app_code(self):
        for dict in self.application_list_dict:
            logger.debug(
                "\tLooking for %s at x:%s y:%s",
                dict["string"],
                dict["xpos"],
                dict["ypos"],
            )
            logger.debug(
                "\tfound %s",
                self.em.string_get(
                    int(dict["ypos"]), int(dict["xpos"]), len(dict["string"])
                ),
            )

            if self.em.string_found(
                int(dict["ypos"]), int(dict["xpos"]), dict["string"]
            ):
                self.application_response = dict["type"]

                if self.bulk_app_mode:
                    self.mq_queue = self._bulk_prepend + dict["type"]
                else:
                    self.mq_queue = dict["type"]

                return

    def assess_app_screen(self):
        # Reset on each assessment to avoid bleed-over from previous iteration.
        self.application_response = None
        self.mq_queue = None

        bad_codes = [str(c).strip().lower() for c in self.bad_app_codes]
        code = self.app_code.strip().lower()
        if code in bad_codes or code.partition(" ")[0] in bad_codes:
            self.application_response = "app_skipped"
            return

        self.em.send_clear()
        self.em.send_string(self.app_code)
        logger.debug("Sent App Code")
        self.em.send_enter()

        try:
            self.em.wait_for_field()
        except Exception:
            self.do_sleep()

        self.application_response = "app_unknown"
        self.mq_queue = "app_unknown"
        if self.bulk_app_mode:
            self.mq_queue = self._bulk_prepend + "app_unknown"

        try:
            if self.check_screen_for_string("DFHAC2001"):
                self.application_response = "app_stuck"
            else:
                self.look_for_app_code()
        except WaitError:
            logger.error("Screen stayed blank after %s", self.app_code)

        self.make_and_set_folder_path()
        self.save_screen_specific("%s/%s.html" % (self.path_to_folder, self.app_code))

    def check_application(self, application_list_dict):
        # The sign-on signature is checked first: nothing else may claim that screen.
        self.application_list_dict = sorted(
            application_list_dict, key=lambda d: d["type"] != "app_signon"
        )
        if not any(d["type"] == "app_signon" for d in application_list_dict):
            logger.warning(
                "No app_signon <application> in the config: a session dropped to "
                "sign-on will not be recognised"
            )

        self.app_continue = True
        connection = mq_connect(self.args.mq)
        self.channel = connection.channel()
        self.channel.basic_qos(prefetch_count=1)

        if self.bulk_app_mode:
            for dictionary in self.application_list_dict:
                self.channel = que_dec(
                    self.channel, self._bulk_prepend + dictionary["type"]
                )
            que_to_consume = self._bulk_prepend + "app"
        else:
            for dictionary in self.application_list_dict:
                self.channel = que_dec(self.channel, dictionary["type"])
            que_to_consume = "app"

        while self.app_continue:
            logger.info("Consuming: %s", que_to_consume)

            for method_frame, properties, body in self.channel.consume(
                que_to_consume.lower()
            ):
                self.app_code, usable = decode_entry(body, 2)

                if usable:
                    logger.debug("Assessing %s", self.app_code)
                    self.assess_app_screen()
                    logger.debug("Assessing complete")
                else:
                    logger.warning("Skipping unusable entry: %r", self.app_code)
                    self.application_response = "app_invalid"

                # The code was not tested, so leave it queued and record nothing.
                if self.application_response == "app_signon":
                    logger.error(
                        "Sign-on screen seen after %r: the session has dropped. "
                        "Stopping with the code still queued. If it does this again, "
                        "check the login, then add it to <bad_app_code>.",
                        self.app_code,
                    )
                    self.terminate()
                    sys.exit(1)

                logger.debug(
                    "\tresponse: %s\tcode:%r", self.application_response, self.app_code
                )

                self.db.record(
                    self.target,
                    "app",
                    self.app_code,
                    self.application_response,
                    username=self.credentials["appcredentials"]["user"],
                    environment=self.environment["name"] if self.environment else None,
                )

                # Acknowledge last: if anything above fails, the entry stays queued.
                if self.application_response in ("app_skipped", "app_invalid"):
                    self.channel.basic_ack(method_frame.delivery_tag)
                    break

                logger.debug("\tMQ: %s", self.mq_queue)
                mq_basic_publish(
                    self.channel,
                    routing_key=self.mq_queue,
                    body=self.app_code,
                )
                self.channel.basic_ack(method_frame.delivery_tag)

                # Recorded and removed first, so a restart does not meet it again.
                if self.application_response == "app_stuck":
                    logger.error(
                        "DFHAC2001 after %r: recorded, stopping. Restart to continue.",
                        self.app_code,
                    )
                    self.terminate()
                    sys.exit(1)

                if "unknown" in self.application_response:
                    logger.error("Unknown app transaction at %s", self.mq_queue)
                    logger.error("Unknown response — screen in unknown state, stopping")
                    time.sleep(self.sleep)
                    self.app_continue = False
                    self.terminate()
                    break

                if (
                    self.environment["default"].lower() == "false"
                    and "auth" in self.application_response
                ):
                    logger.error("Got Auth in secondary environment, restarting")
                    time.sleep(self.sleep)
                    self.app_continue = False
                    self.terminate()
                    break

                # Process one message per outer loop iteration
                break

            self.channel.cancel()

        self.channel.close()
        connection.close()
        # The other way out of the loop, auth in a secondary environment, is expected.
        if "unknown" in self.application_response:
            sys.exit(1)
