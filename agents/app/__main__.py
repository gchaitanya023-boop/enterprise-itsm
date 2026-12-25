"""Finds out what to fix first, and where it comes from.

python -m app triage reports/latest
python -m app investigate reports/latest
"""

import argparse
import sys
from pathlib import Path

from app.explain import MODEL, explain
from app.findings import ReportError, read_reports
from app.investigate import Case, investigate
from app.threats import load_threats
from app.triage import Problem, triage

HERE = Path(__file__).resolve().parent.parent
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


def load(folder: Path) -> list[Problem]:
    names, findings = read_reports(folder)
    threats = load_threats({finding.rule for finding in findings}, HERE / "data")
    problems = triage(findings, threats)
    print(f"Read {len(names)} report(s): {', '.join(names)}")
    print(f"{len(findings)} finding(s), grouped into {len(problems)} problem(s)")
    if threats.missing:
        missing = " or ".join(threats.missing)
        print(f"WARNING: no {missing} data. The order may be wrong.")
    return problems


def show_problems(problems: list[Problem]) -> None:
    for number, problem in enumerate(problems[:SHOWN], start=1):
        print(f"\n{number:>2}. {describe(problem)}")
    if len(problems) > SHOWN:
        print(f"\n...and {len(problems) - SHOWN} more")


def show_case(number: int, case: Case, use_ai: bool) -> None:
    urgent = case.problems[0]
    names = [problem.main.package or problem.main.rule for problem in case.problems]
    more = f" and {len(names) - 3} more" if len(names) > 3 else ""
    print(f"\n{number:>2}. [{urgent.priority.name}] {case.holes} finding(s) in:")
    print(f"      {', '.join(names[:3])}{more}")
    if case.cause:
        print(f"      Cause: {case.cause.file}, line {case.cause.line}")
        print(f"             {case.cause.text or '(hidden, because it is a secret)'}")
        print(f"             {case.cause.why}")
    else:
        print("      Cause: not found in the code. A person has to look")
    print(f"      First: {urgent.reason} [{urgent.main.rule}]")
    if use_ai:
        print("      Asking the AI model. This can take a minute or two...", flush=True)
        answer = explain(case)
        if answer.by_ai:
            print(f"      AI ({MODEL}), please check: {answer.text}")
        else:
            print(f"      No AI text, because {answer.note}")
            print(f"      Instead: {answer.text}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in {
        "triage": "what to fix first",
        "investigate": "which line of code it comes from, explained by AI",
    }.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("reports", type=Path, help="folder with scanner reports")
    command.add_argument(
        "--code", type=Path, default=HERE.parent, help="project folder"
    )
    command.add_argument("--no-ai", action="store_true", help="skip the explanation")
    given = parser.parse_args()

    try:
        problems = load(given.reports)
    except ReportError as problem:
        print(f"STOP: {problem}")
        return 2
    if given.command == "triage":
        show_problems(problems)
        return 0
    if not given.code.is_dir():
        print(f"STOP: there is no folder {given.code}")
        return 2
    cases = investigate(problems, given.code)
    print(f"They come from {len(cases)} place(s) in the code")
    for number, case in enumerate(cases[:SHOWN], start=1):
        # The model is slow here, so it only explains the most urgent case.
        show_case(number, case, use_ai=number == 1 and not given.no_ai)
    if len(cases) > SHOWN:
        print(f"\n...and {len(cases) - SHOWN} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
