"""Planted on purpose, to show the security agents. Never merge this."""

import requests


def is_online(address: str) -> bool:
    """Shows if another system answers."""
    answer = requests.get(address, verify=False, timeout=10)
    return answer.ok
