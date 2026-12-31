import re


def safe_path(path):
    """Make a relative output path safe for the filesystem and for printtext().

    Screen paths contain values read from queues. Empty parts are dropped, "."
    and ".." are encoded, and so is anything that could end the command argument.
    """

    def encode(match):
        return "".join("%%%02X" % ord(c) for c in match.group())

    return "/".join(
        re.sub(r"^\.\.?$|[^A-Za-z0-9._@#$-]", encode, part)
        for part in path.split("/")
        if part
    )
