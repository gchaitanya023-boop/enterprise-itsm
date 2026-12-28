"""Decides if a release may go out: ALLOW, DENY or SCAN ERROR.

It reads the reports of the scanners and the written policy, and nothing else. The AI
has no part in it. When anything is missing, old or broken, the answer is never ALLOW.

python -m app.gate reports/latest
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from fnmatch import fnmatch
from pathlib import Path

from app.findings import READERS, Finding

POLICY = Path(__file__).resolve().parent.parent / "policy"
EXIT = {"ALLOW": 0, "DENY": 1, "SCAN ERROR": 2}
SEVERITIES = ["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
# The policy file can be stricter than this, but never weaker.
ALWAYS_REQUIRED = {"gitleaks.json", "checkov.json"}


class GateError(Exception):
    """There is no safe answer, so the release has to wait."""


@dataclass
class Risk:
    """One problem, however many scanners or images it was found in."""

    issue: str
    title: str
    severity: str
    component: str  # the package, or else the file
    installed: str
    fixed: str
    scanners: set[str] = field(default_factory=set)
    places: set[str] = field(default_factory=set)
    evidence: set[str] = field(default_factory=set)  # the reports that name it
    sbom: str = ""
    rule: str = ""
    decision: str = "OPEN"
    owner: str = ""
    expires: str = ""
    note: str = ""


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as problem:
        raise GateError(f"{path.name} cannot be read: {problem}") from problem


def read_policy(folder: Path) -> dict:
    policy = read_json(folder / "policy.json")
    try:
        required = set(policy["required_reports"])
        safe = (
            required >= ALWAYS_REQUIRED
            and any(name.startswith("trivy-") for name in required)
            and any(name.startswith("sbom-") for name in required)
            and "CRITICAL" in policy["blocked_severities"]
            and {"gitleaks", "checkov"} <= set(policy["blocked_scanners"])
            and 0 < policy["max_age_hours"] <= 24
            and 0 < policy["exception_max_days"] <= 30
            and policy["exception_approvers"]
            and policy["risk_owner"]
        )
    except (KeyError, TypeError) as problem:
        raise GateError(f"policy.json is not complete: {problem!r}") from problem
    if not safe:
        raise GateError("policy.json is weaker than the gate allows")
    return policy


def check_report(name: str, report) -> None:
    """A scanner that broke can leave a file that looks like good news."""
    if name == "gitleaks.json":
        good = isinstance(report, list)
    elif name == "checkov.json":
        parts = report if isinstance(report, list) else [report]
        sums = [part.get("summary", {}) for part in parts]
        good = sum(s.get("passed", 0) + s.get("failed", 0) for s in sums) > 0
    elif name.startswith("trivy-"):
        good = "SchemaVersion" in report and "ArtifactName" in report
    elif name.startswith("sbom-"):
        good = report.get("bomFormat") == "CycloneDX" and bool(report["components"])
    else:
        good = True
    if not good:
        raise ValueError("the scanner did not finish its work")


def made_at(path: Path, report) -> datetime:
    """The oldest time that is known, because copying a file can make it look new."""
    times = [datetime.fromtimestamp(path.stat().st_mtime, UTC)]
    if isinstance(report, dict) and report.get("CreatedAt"):
        said = datetime.fromisoformat(report["CreatedAt"])
        times.append(said if said.tzinfo else said.replace(tzinfo=UTC))
    return min(times)


def components(report: dict) -> dict[str, dict[str, str]]:
    """Package name -> version -> its address in the SBOM."""
    found: dict[str, dict[str, str]] = {}
    for part in report["components"]:
        name = part["name"]
        if part.get("group"):
            name = f"{part['group']}/{name}"
        address = part.get("purl") or part.get("bom-ref") or name
        found.setdefault(name, {})[part.get("version", "")] = address
    return found


def read_all(folders: list[Path], policy: dict, now: datetime):
    """Everything in the reports, and every reason not to trust them."""
    paths = [path for folder in folders for path in sorted(folder.glob("*.json"))]
    there = {path.name for path in paths}
    errors = [
        f"{name} is missing: the scan did not run"
        for name in policy["required_reports"]
        if name not in there
    ]
    findings: list[tuple[str, Finding]] = []
    sbom: dict[str, dict[str, str]] = {}
    for path in paths:
        reader = next((r for p, r in READERS.items() if fnmatch(path.name, p)), None)
        is_sbom = path.name.startswith("sbom-")
        if not reader and not is_sbom:
            continue
        try:
            report = read_json(path)
            check_report(path.name, report)
            if now - made_at(path, report) > timedelta(hours=policy["max_age_hours"]):
                errors.append(f"{path.name} is too old. Scan again")
            if is_sbom:
                for name, versions in components(report).items():
                    sbom.setdefault(name, {}).update(versions)
            else:
                findings += [(path.name, finding) for finding in reader(report)]
        except GateError as problem:
            errors.append(str(problem))
        except (ValueError, KeyError, TypeError, AttributeError) as problem:
            errors.append(f"{path.name} is not a complete report: {problem}")
    return findings, sbom, errors


def combine(findings: list[tuple[str, Finding]], sbom: dict) -> list[Risk]:
    """The same hole in the same package is one risk, wherever it was found."""
    risks: dict[tuple, Risk] = {}
    for report, f in findings:
        key = (f.rule, f.package) if f.package else (f.rule, f.target, f.line)
        severity = f.severity if f.severity in SEVERITIES else "UNKNOWN"
        risk = risks.setdefault(
            key,
            Risk(
                f.rule, f.title, severity, f.package or f.target, f.installed, f.fixed
            ),
        )
        risk.severity = max(risk.severity, severity, key=SEVERITIES.index)
        risk.scanners.add(f.scanner)
        risk.evidence.add(report)
        place = f.image or f.target
        risk.places.add(f"{place}:{f.line}" if f.line else place)
        if f.package:
            versions = sbom.get(f.package, {})
            risk.sbom = risk.sbom or versions.get(f.installed, "")
    return sorted(
        risks.values(), key=lambda r: (-SEVERITIES.index(r.severity), r.issue)
    )


def broken_rule(risk: Risk, policy: dict) -> str:
    if "gitleaks" in risk.scanners:
        return "SEC-01"
    if risk.severity in policy["blocked_severities"]:
        return "SEC-02"
    if risk.scanners & set(policy["blocked_scanners"]):
        return "SEC-03"
    return ""


def refused(exception: dict, policy: dict, today: date) -> str:
    """Why an exception does not count. Empty if it does."""
    for name in ("issue", "where", "reason", "owner", "approved_by"):
        if not str(exception.get(name) or "").strip():
            return f"it has no {name}"
    try:
        start = date.fromisoformat(exception["approved_on"])
        end = date.fromisoformat(exception["expires"])
    except (KeyError, TypeError, ValueError):
        return "it needs the dates approved_on and expires"
    if exception["approved_by"] not in policy["exception_approvers"]:
        return f"{exception['approved_by']} may not approve exceptions"
    if exception["approved_by"] == exception["owner"]:
        return "nobody can approve their own exception"
    if start > today:
        return "it is not approved yet"
    if end < today:
        return f"it expired on {end}"
    if end - start > timedelta(days=policy["exception_max_days"]):
        return f"it is longer than {policy['exception_max_days']} days"
    return ""


def decide(risks: list[Risk], exceptions: list, policy: dict, today: date) -> None:
    if not isinstance(exceptions, list) or not all(
        isinstance(exception, dict) for exception in exceptions
    ):
        raise GateError("The exceptions must be a list")
    for risk in risks:
        risk.owner = policy["risk_owner"]
        risk.rule = broken_rule(risk, policy)
        if not risk.rule:
            risk.note = "Below the limit of the policy. Fix it when possible"
            continue
        risk.decision = "BLOCKED"
        risk.note = policy["rules"][risk.rule]
        for exception in exceptions:
            wanted = (exception.get("issue"), exception.get("where"))
            if wanted != (risk.issue, risk.component):
                continue
            if risk.rule == "SEC-01":
                risk.note = "A secret can never have an exception"
                break
            problem = refused(exception, policy, today)
            if problem:
                risk.note = f"The exception does not count: {problem}"
                continue
            risk.decision = "ACCEPTED"
            risk.owner = exception["owner"]
            risk.expires = exception["expires"]
            risk.note = f"{exception['reason']} (by {exception['approved_by']})"
            break


COLUMNS = {
    "Issue": lambda r: r.issue,
    "Severity": lambda r: r.severity,
    "Component": lambda r: r.component,
    "Installed": lambda r: r.installed,
    "Fixed in": lambda r: r.fixed,
    "Problem": lambda r: r.title,
    "Found in": lambda r: "; ".join(sorted(r.places)),
    "Component in SBOM": lambda r: r.sbom,
    "Found by": lambda r: "; ".join(sorted(r.scanners)),
    "Evidence": lambda r: "; ".join(sorted(r.evidence)),
    "Decision": lambda r: r.decision,
    "Policy rule": lambda r: r.rule,
    "Owner": lambda r: r.owner,
    "Expires": lambda r: r.expires,
    "Note": lambda r: r.note,
}


def safe_cell(text: str) -> str:
    """Excel runs a cell that starts like a formula. This makes it plain text."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def save(folder: Path, answer: dict, risks: list[Risk]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(answer, indent=2)
    (folder / "gate.json").write_text(text + "\n", encoding="utf-8")
    register = folder / "risk-register.csv"
    with register.open("w", encoding="utf-8-sig", newline="") as file:
        table = csv.writer(file)
        table.writerow(["Risk", *COLUMNS])
        for number, risk in enumerate(risks, start=1):
            cells = [safe_cell(read(risk)) for read in COLUMNS.values()]
            table.writerow([f"R-{number:03}", *cells])


def run(folders: list[Path], policy_folder: Path, exceptions: Path, now: datetime):
    """The answer, and every risk behind it."""
    risks: list[Risk] = []
    findings: list[tuple[str, Finding]] = []
    sbom: dict = {}
    try:
        policy = read_policy(policy_folder)
        findings, sbom, errors = read_all(folders, policy, now)
        risks = combine(findings, sbom)
        decide(risks, read_json(exceptions), policy, now.date())
    except (GateError, KeyError, TypeError) as problem:
        errors = [str(problem)]
    count = {name: 0 for name in ("BLOCKED", "ACCEPTED", "OPEN")}
    for risk in risks:
        count[risk.decision] += 1
    # An error comes first: "nothing found" means nothing when a scan is missing.
    result = "SCAN ERROR" if errors else "DENY" if count["BLOCKED"] else "ALLOW"
    answer = {
        "result": result,
        "decided_at": now.isoformat(timespec="seconds"),
        "decided_by": "app/gate.py and policy/policy.json, without AI",
        "scan_errors": errors,
        "findings": len(findings),
        "risks": len(risks),
        **{name.lower(): number for name, number in count.items()},
        "sbom_components": sum(len(versions) for versions in sbom.values()),
    }
    return answer, risks


def show(answer: dict, risks: list[Risk]) -> None:
    print("RELEASE GATE (fixed rules, no AI)")
    print(f"Components in the SBOM: {answer['sbom_components']}")
    print(f"Findings: {answer['findings']}, which are {answer['risks']} risk(s)")
    for error in answer["scan_errors"]:
        print(f"  [SCAN ERROR] {error}")
    for risk in risks:
        if risk.decision != "OPEN":
            print(f"  [{risk.decision}] {risk.rule} {risk.issue} in {risk.component}")
            print(f"      {risk.note}")
            if risk.expires:
                print(f"      Owner: {risk.owner}. Ends on {risk.expires}")
    if answer["open"]:
        print(f"  [OPEN] {answer['open']} risk(s) below the limit, in the register")
    if answer["scan_errors"]:
        print("This is not a clean result. A scan failed, so nothing is proven.")
    print(f"RESULT: {answer['result']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Decides if a release may go out")
    parser.add_argument("reports", type=Path, nargs="+", help="one or more folders")
    parser.add_argument("--exceptions", type=Path, default=POLICY / "exceptions.json")
    parser.add_argument("--out", type=Path, help="where to save the answer")
    given = parser.parse_args()
    answer, risks = run(given.reports, POLICY, given.exceptions, datetime.now(UTC))
    show(answer, risks)
    out = given.out or given.reports[0]
    save(out, answer, risks)
    print(f"Saved: {out / 'gate.json'} and {out / 'risk-register.csv'}")
    return EXIT[answer["result"]]


if __name__ == "__main__":
    sys.exit(main())
