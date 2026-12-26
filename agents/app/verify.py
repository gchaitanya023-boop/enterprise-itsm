"""The Validation agent: proves whether an approved fix really worked.

It builds the changed image, scans it again with the same scanner, and compares the
two reports. The scanner decides, not the AI and not the agent that made the fix.
"""

import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.apply import git
from app.findings import Finding, read_trivy

TRIVY = "aquasec/trivy:0.76.2"  # the same version as in the Jenkinsfile
CACHE = "itsm-ci-trivy-cache"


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


def docker(*command: str) -> str:
    try:
        done = subprocess.run(
            ["docker", *command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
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


def approved_file(code: Path) -> tuple[str, str]:
    """The branch, and the one file that the approved fix changed."""
    branch = git(code, "branch", "--show-current")
    if not branch.startswith("fix/agent-"):
        raise VerifyError("There is no approved fix here. Run the fix command first")
    if git(code, "status", "--porcelain"):
        raise VerifyError("There are changes that nobody approved. Undo them first")
    files = git(code, "show", "--name-only", "--format=", "HEAD").splitlines()
    if len(files) != 1:
        raise VerifyError("The last commit is not a fix by the agent")
    return branch, files[0]


def about(findings: list[Finding], file: str) -> list[Finding]:
    """Only the earlier findings that this fix was meant to solve."""
    changed = PurePosixPath(file)
    folder = changed.parent.name

    def matches(finding: Finding) -> bool:
        if finding.scanner != "trivy":
            return False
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
    try:
        print("1/3 Building the fixed image. This can take some minutes...", flush=True)
        docker("build", "--quiet", "--pull", "--tag", image, str(code / folder))
        print("2/3 Saving the image...", flush=True)
        docker("save", "--output", str(saved), image)
        print("3/3 Scanning it again with Trivy...", flush=True)
        docker(
            *("run", "--rm"),
            *("--volume", f"{CACHE}:/root/.cache/trivy"),
            *("--volume", f"{work.resolve()}:/work"),
            *(TRIVY, "image", "--quiet", "--input", "/work/image.tar"),
            *("--scanners", "vuln", "--ignore-unfixed", "--severity", "HIGH,CRITICAL"),
            *("--format", "json", "--output", "/work/trivy-after.json"),
        )
        return read_trivy(json.loads(report.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        raise VerifyError(f"The new report cannot be read: {problem!r}") from problem
    finally:
        saved.unlink(missing_ok=True)


Scan = Callable[[Path, str, Path], list[Finding]]


def prove(
    findings: list[Finding], code: Path, work: Path, scan: Scan = scan_again
) -> dict:
    """Scans the fixed code again, and tells what is gone and what is not."""
    branch, file = approved_file(code)
    before = about(findings, file)
    if not before:
        raise VerifyError(f"These reports say nothing about {file}")
    result = compare(before, scan(code, file, work))
    still_open = result.left + result.new
    return {
        "verdict": result.verdict,
        "branch": branch,
        "file": file,
        "before": len(before),
        "gone": len(result.gone),
        "left": len(result.left),
        "new": len(result.new),
        "open": [f"{f.severity} {f.package}: {f.rule}" for f in still_open],
    }
