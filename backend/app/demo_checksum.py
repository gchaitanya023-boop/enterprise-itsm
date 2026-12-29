"""Planted on purpose, to show the security agents. Never merge this."""

import hashlib


def checksum(content: bytes) -> str:
    """Shows if somebody changed an attachment."""
    return hashlib.md5(content).hexdigest()
