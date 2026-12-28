"""Decides what to fix first. These are fixed rules, not AI, so the same reports
always give the same order and every decision can be explained."""

from dataclasses import dataclass
from enum import IntEnum

from app.findings import Finding
from app.threats import Threats

LIKELY = 0.1  # a 10% chance of an attack in the next 30 days
SEVERITIES = ["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"]


class Priority(IntEnum):
    LATER = 1
    SOON = 2
    NOW = 3


@dataclass(frozen=True)
class Problem:
    """One or more findings that the same fix would probably solve."""

    findings: tuple[Finding, ...]
    main: Finding  # the one that decided the priority
    priority: Priority
    reason: str
    chance: float  # the highest of its findings

    @property
    def severity(self) -> str:
        return max((f.severity for f in self.findings), key=rank)


def rank(severity: str) -> int:
    return SEVERITIES.index(severity) if severity in SEVERITIES else 0


def judge(finding: Finding, threats: Threats) -> tuple[Priority, str]:
    chance = threats.chance.get(finding.rule, 0)
    if finding.scanner == "gitleaks":
        return Priority.NOW, "A secret was leaked. Replace it, then remove it"
    if finding.kind == "quality":
        return Priority.LATER, "Poor code quality. It is not a security hole"
    if finding.rule in threats.attacked:
        return Priority.NOW, "Attackers are using this hole right now (CISA KEV)"
    if finding.severity == "CRITICAL":
        return Priority.NOW, "Critical severity"
    if chance >= LIKELY:
        return Priority.NOW, f"{chance:.0%} chance of an attack within 30 days (EPSS)"
    if finding.severity == "HIGH":
        known = finding.rule in threats.chance
        reason = "High severity, but an attack looks unlikely so far"
        return Priority.SOON, reason if known else "High severity"
    if finding.severity == "MEDIUM":
        return Priority.SOON, "Medium severity"
    if finding.scanner == "checkov":
        return Priority.SOON, "An unsafe setting"
    return Priority.LATER, "Low risk"


def triage(findings: list[Finding], threats: Threats) -> list[Problem]:
    groups: dict[tuple, list[Finding]] = {}
    for finding in findings:
        # Holes in one package need one update. Other problems stand alone.
        what = finding.package or (finding.rule, finding.line)
        groups.setdefault((finding.scanner, finding.target, what), []).append(finding)

    problems = []
    for group in groups.values():
        # max() keeps the first of equals, so the order never changes by chance.
        main = max(
            group,
            key=lambda finding: (
                judge(finding, threats)[0],
                finding.rule in threats.attacked,
                threats.chance.get(finding.rule, 0),
                rank(finding.severity),
            ),
        )
        priority, reason = judge(main, threats)
        chance = max(threats.chance.get(finding.rule, 0) for finding in group)
        problems.append(Problem(tuple(group), main, priority, reason, chance))
    return sorted(
        problems,
        key=lambda p: (-p.priority, -p.chance, -rank(p.severity), -len(p.findings)),
    )
