# Derived from work by Soldier of Fortran (@mainframed767), "Copyright GPL 2012".
# Modified by Adam H, 2019-2026.
# SPDX-License-Identifier: GPL-3.0-only

import logging
import os
import string
import sys

import pika

from inc.paths import safe_path

logger = logging.getLogger(__name__)

# Buggy transactions that hang or crash CICS
cicsexceptions = [
    "AORQ",
    "CEJR",
    "CJMJ",
    "CPCT",
    "CKTI",
    "CPSS",
    "CPIR",
    "CRSY",
    "CSFU",
    "CRTP",
    "CSZI",
    "CXCU",
    "CXRE",
    "CMPX",
    "CKAM",
    "CEX2",
]


def mq_connect(host):
    """Connect to the broker with the login from the environment."""
    user = os.environ.get("PHOSPHOR_MQ_USER")
    password = os.environ.get("PHOSPHOR_MQ_PASSWORD")
    if not user or not password:
        sys.exit("[!] Set PHOSPHOR_MQ_USER and PHOSPHOR_MQ_PASSWORD for the broker")
    return pika.BlockingConnection(
        pika.ConnectionParameters(
            host=host, credentials=pika.PlainCredentials(user, password)
        )
    )


def populate_mq(args, prepend=None, apend=None):
    connection = mq_connect(args.mq)
    channel = connection.channel()

    if args.populate_users:
        char_set = string.ascii_lowercase + string.digits
        routing_key = create_mq_routing_key("users", prepend, apend)

    elif args.populate_cics:
        char_set = string.ascii_lowercase
        routing_key = create_mq_routing_key("cics", prepend, apend)

    elif args.populate_apps:
        char_set = string.ascii_lowercase + string.digits
        routing_key = create_mq_routing_key("app", prepend, apend)
    else:
        logger.error("unknown queue type")
        sys.exit()

    que_dec(channel, routing_key, args.destructive)

    for positionone in char_set:
        for positiontwo in char_set:
            for positionthree in char_set:
                if args.populate_apps:
                    resulting_string = positionone + positiontwo + positionthree
                    mq_basic_publish(channel, routing_key, resulting_string)

                elif args.populate_cics or args.populate_users:
                    for positionfour in char_set:
                        resulting_string = (
                            positionone + positiontwo + positionthree + positionfour
                        )
                        if (
                            args.populate_cics
                            and resulting_string.upper() not in cicsexceptions
                        ) or args.populate_users:
                            mq_basic_publish(channel, routing_key, resulting_string)

    channel.close()
    connection.close()


# A screen is saved as "<entry>.html", and file names stop at 255 bytes.
_MAX_ENTRY = 255 - len(".html")


def decode_entry(body, min_length):
    """Return a queue entry as text, and whether it can safely be used."""
    text = body.decode(errors="replace")
    usable = (
        len(text.strip()) >= min_length
        and len(safe_path(text)) <= _MAX_ENTRY
        and text.isprintable()
        and "\ufffd" not in text
    )
    return text, usable


def mq_basic_publish(channel, routing_key, body):
    channel.basic_publish(
        exchange="",
        routing_key=routing_key.lower(),
        body=body,
        properties=pika.BasicProperties(delivery_mode=2),
    )


def create_mq_routing_key(basename, prepend=None, apend=None):
    if prepend is not None:
        routing_key = prepend + basename
    else:
        routing_key = basename

    if apend is not None:
        routing_key += apend

    return routing_key


def que_dec(channel, name, destructive=False):
    name = name.lower()
    logger.info("Creating queue: %s", name)

    if destructive:
        channel.queue_delete(queue=name)

    channel.queue_declare(queue=name, durable=True)
    return channel


def read_queue(channel, queue):
    """Return the queue's entries as text, without acknowledging them.

    The caller acknowledges once the entries are safely written. Until then the
    broker puts them back if the connection closes.
    """
    queue = queue.lower()
    channel.queue_declare(queue=queue, durable=True)
    entries = []
    while True:
        method, _properties, body = channel.basic_get(queue, auto_ack=False)
        if method is None:
            return entries
        entries.append(body.decode(errors="backslashreplace"))
