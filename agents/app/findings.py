"""Turns the reports of the scanners into one simple list."""

import json
from dataclasses import dataclass
from pathlib import Path


class ReportError(Exception):
    """A report is missing or cannot be read."""


@dataclass(frozen=True)
class Finding:
    scanner: str  # trivy, gitleaks, checkov, bandit or sonar
    rule: str  # the scanner's name for the problem, such as CVE-2026-1234
    title: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW or UNKNOWN
    target: str  # the image or file it was found in
    line: int | None = None
    package: str = ""
    installed: str = ""
    fixed: str = ""  # the version that solves it, if there is one
    image: str = ""  # the container image it was found in, if any
    kind: str = ""  # Trivy: os-pkgs or lang-pkgs. SonarQube: security or quality


def read_trivy(report: dict) -> list[Finding]:
    is_image = report.get("ArtifactType") == "container_image"
    return [
        Finding(
            scanner="trivy",
            rule=hole["VulnerabilityID"],
            title=hole.get("Title") or hole["VulnerabilityID"],
            severity=hole.get("Severity", "UNKNOWN"),
            target=result["Target"],
            package=hole["PkgName"],
            installed=hole.get("InstalledVersion", ""),
            fixed=hole.get("FixedVersion", ""),
            image=report.get("ArtifactName", "") if is_image else "",
            kind=result.get("Class", ""),
        )
        for result in report.get("Results") or []
        for hole in result.get("Vulnerabilities") or []
    ]


def read_gitleaks(report: list) -> list[Finding]:
    # "Secret" and "Match" are left out on purpose: they can hold a real password.
    return [
        Finding(
            scanner="gitleaks",
            rule=leak["RuleID"],
            title=leak.get("Description") or leak["RuleID"],
            severity="CRITICAL",
            target=leak["File"].removeprefix("/src/"),
            line=leak.get("StartLine"),
        )
        for leak in report
    ]


def read_checkov(report: dict | list) -> list[Finding]:
    # One kind of file gives one report. Several kinds give a list of reports.
    # With nothing to check, there are no "results" at all.
    parts = report if isinstance(report, list) else [report]
    return [
        Finding(
            scanner="checkov",
            rule=check["check_id"],
            title=check["check_name"],
            # The free version of Checkov does not say how serious a problem is.
            severity=(check.get("severity") or "UNKNOWN").upper(),
            target=check["file_path"].lstrip("/"),
            line=(check.get("file_line_range") or [None])[0],
        )
        for part in parts
        for check in part.get("results", {}).get("failed_checks", [])
    ]


def read_bandit(report: dict) -> list[Finding]:
    """Bandit looks for mistakes in our own Python code."""
    return [
        Finding(
            scanner="bandit",
            rule=issue["test_id"],
            title=issue["issue_text"],
            severity=issue["issue_severity"],
            target=issue["filename"].removeprefix("/src/"),
            line=issue["line_number"],
        )
        for issue in report["results"]
    ]


SONAR = {
    "BLOCKER": "HIGH",
    "CRITICAL": "HIGH",
    "HIGH": "HIGH",
    "MAJOR": "MEDIUM",
    "MEDIUM": "MEDIUM",
    "MINOR": "LOW",
    "LOW": "LOW",
    "INFO": "LOW",
}


def read_sonar(report: dict) -> list[Finding]:
    """SonarQube finds security mistakes and poor quality in our own code."""
    findings = []
    for issue in report["issues"]:
        impacts = {
            i["softwareQuality"]: i["severity"] for i in issue.get("impacts") or []
        }
        secure = "SECURITY" in impacts or issue.get("type") == "VULNERABILITY"
        worst = impacts.get("SECURITY") or issue.get("severity")
        worst = worst or next(iter(impacts.values()), "")
        findings.append((issue, issue["rule"], worst, secure))
    for spot in report["hotspots"]:
        findings.append((spot, spot["ruleKey"], spot["vulnerabilityProbability"], True))
    return [
        Finding(
            scanner="sonar",
            rule=rule,
            title=found["message"],
            severity=SONAR.get(severity, "UNKNOWN"),
            target=found["component"].split(":", 1)[-1],
            line=found.get("line"),
            kind="security" if secure else "quality",
        )
        for found, rule, severity, secure in findings
    ]


READERS = {
    "trivy-*.json": read_trivy,
    "gitleaks.json": read_gitleaks,
    "checkov.json": read_checkov,
    "bandit.json": read_bandit,
    "sonar.json": read_sonar,
}


def read_reports(folder: Path) -> tuple[list[str], list[Finding]]:
    """Gives the names of the reports that were read, and everything they found."""
    names: list[str] = []
    findings: list[Finding] = []
    for pattern, reader in READERS.items():
        for path in sorted(folder.glob(pattern)):
            try:
                report = json.loads(path.read_text(encoding="utf-8-sig"))
                findings += reader(report)
            except (ValueError, KeyError, TypeError, AttributeError) as problem:
                # Stop. Skipping a broken report would make it look like good news.
                raise ReportError(f"Cannot read {path.name}: {problem!r}") from problem
            names.append(path.name)
    if not names:
        raise ReportError(f"There are no scanner reports in {folder}")
    return names, findings
