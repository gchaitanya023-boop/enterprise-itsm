"""The Validation agent: proves whether an approved fix really worked.

It builds the changed image, scans it again with the same scanner, and compares the
two reports. The scanner decides, not the AI and not the agent that made the fix.
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app import sonar
from app.apply import git
from app.findings import (
    Finding,
    read_bandit,
    read_checkov,
    read_gitleaks,
    read_sonar,
    read_trivy,
)

TRIVY = "aquasec/trivy:0.76.2"  # the same version as in the Jenkinsfile
CACHE = "itsm-ci-trivy-cache"
GITLEAKS = "zricethezav/gitleaks:v8.30.1"
CHECKOV = "bridgecrew/checkov:3.2.510"
PYTHON = "python:3.13-slim"
BANDIT = (
    "pip install --quiet --root-user-action=ignore 'bandit>=1.8,<2' && "
    "bandit --quiet --recursive /src/backend/app --severity-level medium "
    "--exit-zero --format json --output /work/bandit.json"
)


class VerifyError(Exception):
    """The check could not be done, so nothing is proven."""


@dataclass(frozen=True)
class Result:
    gone: tuple[Finding, ...]
    left: tuple[Finding, ...]
    new: tuple[Finding, ...]

    @property
    def verdict(self) -> str:
        if self.left or self.new:
            return "NOT FULLY FIXED" if self.gone else "NOT FIXED"
        return "FIXED"


def docker(*command: str, env: dict | None = None) -> str:
    try:
        done = subprocess.run(
            ["docker", *command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=os.environ | (env or {}),
        )
    except OSError as problem:
        raise VerifyError(f"Docker did not start: {problem}") from problem
    if done.returncode:
        end = "\n".join((done.stderr or done.stdout).strip().splitlines()[-15:])
        raise VerifyError(f"docker {command[0]} failed:\n{end}")
    return done.stdout


def docker_ready() -> bool:
    try:
        docker("version", "--format", "{{.Server.Version}}")
    except VerifyError:
        return False
    return True


def approved_file(code: Path) -> tuple[str, str, str]:
    """The branch, the one file that the fix changed, and the scanner to use."""
    branch = git(code, "branch", "--show-current")
    if not branch.startswith("fix/agent-"):
        raise VerifyError("There is no approved fix here. Run the fix command first")
    if git(code, "status", "--porcelain"):
        raise VerifyError("There are changes that nobody approved. Undo them first")
    files = git(code, "show", "--name-only", "--format=", "HEAD").splitlines()
    if len(files) != 1:
        raise VerifyError("The last commit is not a fix by the agent")
    message = git(code, "log", "-1", "--format=%B")
    scanner = re.search(r"^Found by: (\w+)$", message, re.MULTILINE)
    return branch, files[0], scanner.group(1) if scanner else "trivy"


def about(findings: list[Finding], file: str, scanner: str = "trivy") -> list[Finding]:
    """Only the earlier findings that this fix was meant to solve."""
    changed = PurePosixPath(file)
    folder = changed.parent.name

    def matches(finding: Finding) -> bool:
        if finding.scanner != scanner:
            return False
        if scanner != "trivy":
            return finding.target == file
        if changed.name != "Dockerfile":
            # Newer reports name the folder too: backend/requirements.txt.
            same = finding.target in (file, changed.name)
            return finding.kind != "os-pkgs" and same
        if finding.image.endswith(".tar"):
            return PurePosixPath(finding.image).stem == folder
        return bool(finding.image)

    return [finding for finding in findings if matches(finding)]


def compare(before: list[Finding], after: list[Finding]) -> Result:
    old = {(finding.rule, finding.package): finding for finding in before}
    now = {(finding.rule, finding.package): finding for finding in after}
    return Result(
        gone=tuple(old[key] for key in old if key not in now),
        left=tuple(now[key] for key in old if key in now),
        new=tuple(now[key] for key in now if key not in old),
    )


def scan_again(code: Path, file: str, work: Path) -> list[Finding]:
    folder = PurePosixPath(file).parent
    image = f"agent-check-{folder.name}:latest"
    work.mkdir(parents=True, exist_ok=True)
    saved, report = work / "image.tar", work / "trivy-after.json"
    report.unlink(missing_ok=True)  # never read the report of an earlier check
    # A list of libraries is scanned as a list, just as in Jenkins.
    is_list = file.endswith("requirements.txt")
    where = ("fs", "/work/list") if is_list else ("image", "--input", "/work/image.tar")
    try:
        print("1/3 Building the fixed image. This can take some minutes...", flush=True)
        docker("build", "--quiet", "--pull", "--tag", image, str(code / folder))
        if is_list:  # it was built only to see that the new version installs
            print("2/3 The new version can be installed", flush=True)
            (work / "list").mkdir(exist_ok=True)
            shutil.copy(code / file, work / "list")
        else:
            print("2/3 Saving the image...", flush=True)
            docker("save", "--output", str(saved), image)
        print("3/3 Scanning it again with Trivy...", flush=True)
        docker(
            *("run", "--rm"),
            *("--volume", f"{CACHE}:/root/.cache/trivy"),
            *("--volume", f"{work.resolve()}:/work"),
            *(TRIVY, *where, "--quiet"),
            *("--scanners", "vuln", "--ignore-unfixed", "--severity", "HIGH,CRITICAL"),
            *("--format", "json", "--output", "/work/trivy-after.json"),
        )
        return read_trivy(json.loads(report.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        raise VerifyError(f"The new report cannot be read: {problem!r}") from problem
    finally:
        saved.unlink(missing_ok=True)


def scan_files(scanner: str, code: Path, work: Path) -> list[Finding]:
    """Scans the files themselves, with everything except Trivy."""
    if scanner == "sonar":
        return read_sonar(sonar.scan(code, sonar.project_of(code)))
    work.mkdir(parents=True, exist_ok=True)
    report = work / f"{scanner}.json"
    report.unlink(missing_ok=True)
    print(f"Scanning the code with {scanner.capitalize()}...", flush=True)
    folders = [
        *("--volume", f"{code.resolve()}:/src:ro"),
        *("--volume", f"{work.resolve()}:/work"),
    ]
    commands = {
        "gitleaks": [
            *(GITLEAKS, "dir", "/src", "--redact", "--exit-code", "0", "--no-banner"),
            *("--report-format", "json", "--report-path", "/work/gitleaks.json"),
        ],
        "checkov": [
            *(CHECKOV, "--directory", "/src", "--quiet", "--compact", "--soft-fail"),
            *("--framework", "dockerfile", "kubernetes", "terraform"),
            *("--output", "cli", "--output", "json"),
            *("--output-file-path", "console,/work/checkov.json"),
        ],
        "bandit": [PYTHON, "sh", "-c", BANDIT],
    }
    readers = {
        "gitleaks": read_gitleaks,
        "checkov": read_checkov,
        "bandit": read_bandit,
    }
    docker("run", "--rm", *folders, *commands[scanner])
    try:
        return readers[scanner](json.loads(report.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        raise VerifyError(f"The new report cannot be read: {problem!r}") from problem


Scan = Callable[[Path, str, Path], list[Finding]]


def prove(
    findings: list[Finding], code: Path, work: Path, scan: Scan = scan_again
) -> dict:
    """Scans the fixed code again, and tells what is gone and what is not."""
    branch, file, scanner = approved_file(code)
    before = about(findings, file, scanner)
    if not before:
        raise VerifyError(f"These reports say nothing about {file}")
    if scanner == "trivy":
        after = scan(code, file, work)
    else:
        after = about(scan_files(scanner, code, work), file, scanner)
    result = compare(before, after)
    still_open = result.left + result.new
    return {
        "verdict": result.verdict,
        "branch": branch,
        "file": file,
        "scanner": scanner,
        "before": len(before),
        "gone": len(result.gone),
        "left": len(result.left),
        "new": len(result.new),
        "open": [f"{f.severity} {f.package or f.target}: {f.rule}" for f in still_open],
    }
