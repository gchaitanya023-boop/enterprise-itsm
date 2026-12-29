"""Planted on purpose, to show the security agents. Never merge this."""

import sqlite3


def find_tickets(database: sqlite3.Connection, title: str) -> list:
    """Finds the tickets with this title."""
    found = database.execute(f"SELECT id FROM tickets WHERE title = '{title}'")
    return found.fetchall()
