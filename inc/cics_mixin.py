# Derived from work by Soldier of Fortran (@mainframed767), "Copyright GPL 2012".
# Modified by Adam H, 2019-2026.
# SPDX-License-Identifier: GPL-3.0-only

import logging
import sys
import time

from inc.mq_includes import (
    cicsexceptions,
    decode_entry,
    mq_basic_publish,
    mq_connect,
    que_dec,
)

logger = logging.getLogger(__name__)


class CicsMixin:
    """CICS navigation and transaction-fuzzing methods."""

    def get_to_cics(self, cics_list_dict):
        self.cics_list_dict = cics_list_dict
        self.em.send_string(self.cics_launch_command)
        self.em.send_enter()
        time.sleep(self.sleep)
        pos = self.screen_input
        self.em.send_string("CESN", pos["cesn_ypos"], pos["cesn_xpos"])
        self.em.send_enter()
        time.sleep(self.sleep)
        self.em.send_string(
            self.credentials["appcredentials"]["user"],
            pos["cesn_user_ypos"],
            pos["cesn_user_xpos"],
        )
        self.em.send_string(
            self.credentials["appcredentials"]["password"],
            pos["cesn_password_ypos"],
            pos["cesn_password_xpos"],
        )
        self.em.send_enter()

    def assess_cics_screen(self):
        # CICS takes the first four characters as the transaction; the rest is its data.
        if self.cics_region.strip()[:4].upper() in cicsexceptions:
            self.cics_response = "cics_skipped"
            return

        self.em.send_string(self.cics_region)
        self.em.send_enter()
        time.sleep(5)

        for dictionary in self.cics_list_dict:
            if self.em.string_found(
                int(dictionary["ypos"]),
                int(dictionary["xpos"]),
                dictionary["string"],
            ):
                logger.info(
                    "checking: %s != %s",
                    self.cics_region.lower(),
                    self.em.string_get(
                        int(dictionary["eypos"]),
                        int(dictionary["expos"]),
                        len(self.cics_region),
                    ).lower(),
                )

                if (
                    not self.cics_region.lower()
                    == self.em.string_get(
                        int(dictionary["eypos"]),
                        int(dictionary["expos"]),
                        len(self.cics_region),
                    ).lower()
                ):
                    # Auth and unknown return the cics region at this position.
                    # If it's not here something is wrong — screens can get
                    # stuck with a region restart.
                    self.cics_response = "cics_unknown_weird"
                    logger.error("Found unknown screen: %s", self.cics_region)
                    break
                else:
                    self.cics_response = dictionary["type"]
                break

            else:
                self.cics_response = "cics_unknown"
                logger.error("Found unknown screen: %s", self.cics_region)

        self.save_screen_specific(
            "cics/%s/%s/%s/%s.html"
            % (
                self.cics_response,
                self.cics_region[0],
                self.cics_region[1],
                self.cics_region,
            )
        )

    def check_cics_transactions(self):
        self.cics_continue = True
        connection = mq_connect(self.args.mq)
        self.channel = connection.channel()
        self.channel.basic_qos(prefetch_count=1)

        for name in ["cics_unknown", "cics_unknown_weird"]:
            self.channel = que_dec(self.channel, name)

        for dictionary in self.cics_list_dict:
            self.channel = que_dec(self.channel, dictionary["type"])

        while self.cics_continue:
            for method_frame, properties, body in self.channel.consume("cics"):
                self.cics_region, usable = decode_entry(body, 2)

                if usable:
                    self.assess_cics_screen()
                else:
                    logger.warning("Skipping unusable entry: %r", self.cics_region)
                    self.cics_response = "cics_invalid"

                self.db.record(
                    self.target, "cics", self.cics_region, self.cics_response
                )

                # Acknowledge last: if anything above fails, the entry stays queued.
                if self.cics_response in ("cics_skipped", "cics_invalid"):
                    self.channel.basic_ack(method_frame.delivery_tag)
                    break

                mq_basic_publish(
                    self.channel, routing_key=self.cics_response, body=self.cics_region
                )
                self.channel.basic_ack(method_frame.delivery_tag)

                if "unknown" in self.cics_response:
                    logger.error("Interesting transaction at %s", self.cics_region)
                    logger.error("Unknown response — screen in unknown state, stopping")
                    self.do_sleep()
                    self.cics_continue = False
                    self.terminate()
                    break

                # Process one message per outer loop iteration
                break

            self.channel.cancel()

        self.channel.close()
        connection.close()
        # Only an unknown response ends the loop.
        sys.exit(1)
