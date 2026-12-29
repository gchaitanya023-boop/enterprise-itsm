"""Planted on purpose, to show the security agents. Never merge this."""


def average_hours(hours: float, tickets: int) -> float:
    """The average time that it took to solve a ticket."""
    if not tickets == 0:
        return hours / tickets
    return 0.0
