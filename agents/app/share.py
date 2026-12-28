"""Sends an approved and proven fix to GitHub, as a branch for a pull request.

It uploads the branch and gives the address of the pull request page. A person opens
the pull request and merges it. So this program needs no GitHub token, and it can
never change main.
"""

import re
from pathlib import Path

from app.apply import ApplyError, git


def repository(address: str) -> str:
    """owner/name. Anything else in the address, such as a token, is left out."""
    match = re.search(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", address)
    if not match:
        raise ApplyError("This code does not come from GitHub")
    return "/".join(match.groups())


def base_of(code: Path, branch: str) -> str:
    """The branch on GitHub that the fix started from, or else main."""
    start = git(code, "rev-parse", f"{branch}~1")
    form = "--format=%(objectname) %(refname:lstrip=3)"
    found = [
        line.split(" ", 1)[1]
        for line in git(code, "for-each-ref", form, "refs/remotes/origin").splitlines()
        if line.startswith(start)
    ]
    others = [name for name in found if name not in ("HEAD", "main", branch)]
    return others[0] if others and "main" not in found else "main"


def share(code: Path, branch: str) -> dict:
    if not re.fullmatch(r"fix/agent-[\w-]+", branch):
        raise ApplyError("Only a fix by the agents can be sent")
    name = repository(git(code, "remote", "get-url", "origin"))
    base = base_of(code, branch)
    if base == "main" and git(code, "branch", "-r", "--list", "origin/main"):
        try:
            git(code, "merge-base", "--is-ancestor", f"{branch}~1", "origin/main")
        except ApplyError as problem:
            # Otherwise the pull request would bring the unfinished work into main.
            raise ApplyError(
                "First push the branch that this fix started from"
            ) from problem
    git(code, "push", "origin", f"refs/heads/{branch}:refs/heads/{branch}")
    page = f"https://github.com/{name}/compare/{base}...{branch}?expand=1"
    return {"url": page, "into": base}
