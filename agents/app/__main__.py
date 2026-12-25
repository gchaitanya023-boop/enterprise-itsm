"""Usage: python -m app <folder with scanner reports>"""

import sys
from pathlib import Path

from app.findings import ReportError, read_reports
from app.threats import load_threats
from app.triage import Problem, triage

SHOWN = 10


def describe(problem: Problem) -> str:
    first = problem.main
    count = len(problem.findings)
    if first.package:
        what = f"{first.package} {first.installed}: {count} known hole(s)"
    else:
        what = f"{first.rule}: {first.title}"
    where = f"{first.target}:{first.line}" if first.line else first.target
    # EPSS is never exactly 0, so 0 means that there is no data.
    chance = f"{problem.chance:.1%}" if problem.chance else "unknown"
    if problem.chance > 0.999:
        chance = "over 99.9%"  # never certain, so never "100%"
    return (
        f"[{problem.priority.name}] {what}\n"
        f"      Where: {where}\n"
        f"      Why:   {problem.reason} [{first.rule}]\n"
        f"      Worst: {problem.severity}, attack chance {chance}"
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    try:
        names, findings = read_reports(Path(sys.argv[1]))
    except ReportError as problem:
        print(f"STOP: {problem}")
        return 2
    threats = load_threats({finding.rule for finding in findings}, Path("data"))
    problems = triage(findings, threats)

    print(f"Read {len(names)} report(s): {', '.join(names)}")
    print(f"{len(findings)} finding(s), grouped into {len(problems)} problem(s)")
    if threats.missing:
        print(
            f"WARNING: no {' or '.join(threats.missing)} data. The order may be wrong."
        )
    for number, problem in enumerate(problems[:SHOWN], start=1):
        print(f"\n{number:>2}. {describe(problem)}")
    if len(problems) > SHOWN:
        print(f"\n...and {len(problems) - SHOWN} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
