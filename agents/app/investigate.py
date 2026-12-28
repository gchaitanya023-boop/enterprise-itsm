"""The Investigator, part 1: finds the line of code that a problem comes from.

This part is ordinary code, not AI. A file name or line number has to be right,
so it is looked up and never guessed. What cannot be found is reported as unknown.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.findings import Finding
from app.triage import Problem

FROM = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", re.IGNORECASE)


@dataclass(frozen=True)
class Cause:
    file: str
    line: int
    text: str  # the line itself, or empty when it must stay secret
    why: str


@dataclass(frozen=True)
class Case:
    """All the problems that come from the same line."""

    cause: Cause | None
    problems: tuple[Problem, ...]

    @property
    def holes(self) -> int:
        return sum(len(problem.findings) for problem in self.problems)


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig").splitlines()


def base_image(lines: list[str]) -> tuple[int, str] | None:
    """The FROM line that the finished image is built on."""
    stages: dict[str, tuple[int, str]] = {}
    last = None
    for number, line in enumerate(lines, start=1):
        if match := FROM.match(line):
            image, name = match.groups()
            # "FROM base" can point to an earlier part of the same file.
            last = stages.get(image.lower(), (number, image))
            if name:
                stages[name.lower()] = last
    return last


def dockerfiles(finding: Finding, code: Path) -> Iterator[Path]:
    if finding.image.endswith(".tar"):
        # Jenkins saves the image of the folder "backend" as backend.tar.
        yield code / PurePosixPath(finding.image).stem / "Dockerfile"
    else:
        yield from sorted(code.glob("*/Dockerfile"))


def in_image(finding: Finding, code: Path) -> Cause | None:
    for path in dockerfiles(finding, code):
        lines = read_lines(path) if path.is_file() else []
        base = base_image(lines)
        if base is None:
            continue
        number, image = base
        if finding.image.endswith(".tar") or image == finding.image:
            file = path.relative_to(code).as_posix()
            why = "This line chooses the base image, which brings the package along"
            return Cause(file, number, lines[number - 1].strip(), why)
    return None


def in_library_list(finding: Finding, code: Path) -> Cause | None:
    name = re.escape(finding.package)
    # Python treats "-", "_" and "." in a library name as the same thing.
    loose = re.sub(r"(\\-|_|\\\.)", "[-_.]", name)
    places = [
        ("requirements.txt", rf"^\s*{loose}\s*(\[|[=<>~!]=|[<>]|$)"),
        ("package.json", rf'^\s*"{name}"\s*:'),
        ("package-lock.json", rf'^\s*"node_modules/{name}"\s*:'),
    ]
    is_python = finding.target.endswith(("requirements.txt", "Python"))
    if finding.image:
        folder = PurePosixPath(finding.image).stem
    else:
        folder = PurePosixPath(finding.target).parent.name or "*"
    for file_name, pattern in places[:1] if is_python else places[1:]:
        found = []
        for path in sorted(code.glob(f"{folder}/{file_name}")):
            for number, line in enumerate(read_lines(path), start=1):
                if re.match(pattern, line, re.IGNORECASE):
                    file = path.relative_to(code).as_posix()
                    why = "This line chooses the version of the library"
                    found.append(Cause(file, number, line.strip(), why))
        # Two parts of the project can use the same library. Then do not guess.
        if found:
            return found[0] if len(found) == 1 else None
    return None


def hide_text(line: str) -> str:
    """Keeps the name of a setting, and hides its value. Empty if that is not sure."""
    match = re.fullmatch(r"(\w+\s*=\s*)([\"']).+\2", line.strip())
    return f'{match.group(1)}"(hidden)"' if match else ""


# Checkov often names a whole file. These rules belong to one line of it.
LINES = {
    "CKV_DOCKER_3": (
        r"^\s*(CMD|ENTRYPOINT)\b",
        "The program starts here, still as root",
    ),
}


def is_secret(finding: Finding) -> bool:
    # S2068 and S6418 are the names that SonarQube uses for passwords in the code.
    number = finding.rule.rpartition(":")[2]
    return finding.scanner == "gitleaks" or number in ("S2068", "S6418")


def in_named_file(finding: Finding, code: Path) -> Cause | None:
    path = (code / finding.target).resolve()
    if not path.is_relative_to(code.resolve()):
        return None
    lines = read_lines(path) if path.is_file() else []
    number = finding.line or 1
    if is_secret(finding):
        # Old commits are scanned too, so the file may be gone. Never show the value.
        text = hide_text(lines[number - 1]) if number <= len(lines) else ""
        why = "The secret was saved here, now or in an older commit"
        return Cause(finding.target, number, text, why)
    why = "The scanner reported this part of the file"
    if finding.rule == "B608":
        why = "It builds a database query out of text"
        if "import sqlite3" in lines:
            why += ", for sqlite3"
    if finding.rule in LINES:
        pattern, why = LINES[finding.rule]
        found = [n for n, line in enumerate(lines, 1) if re.match(pattern, line)]
        if not found:
            return None
        number = found[-1]
    if number > len(lines):
        return None
    return Cause(finding.target, number, lines[number - 1].strip(), why)


def find_cause(finding: Finding, code: Path) -> Cause | None:
    if finding.scanner != "trivy":
        return in_named_file(finding, code)
    if finding.kind == "os-pkgs":
        return in_image(finding, code)
    return in_library_list(finding, code)


def investigate(problems: list[Problem], code: Path) -> list[Case]:
    """Groups problems by cause. The most urgent problem still comes first."""
    groups: dict[object, tuple[Cause | None, list[Problem]]] = {}
    for number, problem in enumerate(problems):
        cause = find_cause(problem.main, code)
        # Problems without a known cause may have nothing in common.
        groups.setdefault(cause or number, (cause, []))[1].append(problem)
    return [Case(cause, tuple(found)) for cause, found in groups.values()]
