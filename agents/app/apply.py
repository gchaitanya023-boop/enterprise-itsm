"""The Remediation agent, part 2: makes the change that a person approved.

It changes one line of one file, on a new branch, and commits only that. It never
touches main and never sends anything to GitHub.
"""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from app.investigate import Cause, hide_text
from app.remediate import Option


class ApplyError(Exception):
    """The change was not made."""


def git(code: Path, *command: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(code), *command],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except OSError as problem:
        raise ApplyError(f"Git did not start: {problem}") from problem
    if done.returncode:
        raise ApplyError(done.stderr.strip() or f"git {command[0]} failed")
    return done.stdout.strip()


def check_ready(code: Path) -> None:
    """Stops before anyone is asked, if the change could not be made safely."""
    if Path(git(code, "rev-parse", "--show-toplevel")).resolve() != code.resolve():
        raise ApplyError(f"{code} is not the main folder of a Git project")
    if git(code, "status", "--porcelain"):
        raise ApplyError(f"{code} has changes that are not committed yet")


def changed_text(text: str, cause: Cause, option: Option) -> str:
    end = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(end)
    line = lines[cause.line - 1] if cause.line <= len(lines) else ""
    # A line with a secret is only known with its value hidden.
    if option.old not in (line.strip(), hide_text(line)):
        raise ApplyError(f"{cause.file} has changed. Start again")
    space = line[: len(line) - len(line.lstrip())]
    lines[cause.line - 1 : cause.line] = [space + new for new in option.new]
    return end.join(lines)


def apply(code: Path, cause: Cause, option: Option, person: str) -> str:
    """Gives the name of the new branch."""
    check_ready(code)
    path = code / cause.file
    text = changed_text(path.read_bytes().decode("utf-8"), cause, option)
    branch = f"fix/agent-{option.name}-{datetime.now():%m%d-%H%M%S}"
    git(code, "switch", "--create", branch)
    path.write_bytes(text.encode("utf-8"))
    git(code, "add", "--", cause.file)
    message = f"fix: {option.title}\n\nSuggested by the Remediation agent.\n"
    message += f"Found by: {option.scanner}\n"
    git(code, "commit", "--message", f"{message}Approved by: {person}")
    return branch


def remember(log: Path, **decision: object) -> None:
    """Keeps every decision, also the rejected ones."""
    log.parent.mkdir(parents=True, exist_ok=True)
    line = {"time": datetime.now(UTC).isoformat(timespec="seconds"), **decision}
    with log.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line) + "\n")
