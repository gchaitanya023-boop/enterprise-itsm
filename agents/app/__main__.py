"""Finds security problems in the scanner reports, and fixes them with your approval.

python -m app web                     all agents, on a web page
python -m app run reports/latest      all agents, in this window

Or one agent at a time:
python -m app triage reports/latest
python -m app investigate reports/latest
python -m app fix reports/latest
python -m app verify reports/latest
"""

import argparse
import sys
from pathlib import Path

from app.apply import ApplyError, apply, check_ready, git, remember
from app.explain import explain
from app.fetch import fetch
from app.findings import Finding, ReportError, read_reports
from app.investigate import Case, investigate
from app.model import MODEL
from app.remediate import options_for, recommend
from app.show import show_check, show_step
from app.threats import load_threats
from app.triage import Problem, triage
from app.verify import VerifyError, docker_ready, prove, scan_again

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
        print("      Cause: not found in the code. A person has to look.")
        print("             Is the report older than the code? Then scan again first")
    print(f"      First: {urgent.reason} [{urgent.main.rule}]")
    if use_ai:
        print("      Asking the AI model. This can take a minute or two...", flush=True)
        answer = explain(case)
        if answer.by_ai:
            print(f"      AI ({MODEL}), please check: {answer.text}")
        else:
            print(f"      No AI text, because {answer.note}")
            print(f"      Instead: {answer.text}")


def fix(case: Case, code: Path) -> int:
    """Suggests a fix for one case, and makes it only if a person says yes."""
    show_case(1, case, use_ai=False)
    options = options_for(case)
    if not options:
        print("\nThere is no safe automatic fix for this. A person has to do it.")
        return 0
    check_ready(code)
    print("\nSafe fixes:")
    for option in options:
        print(f"  - {option.name}: {option.title}")
    print("\nAsking the AI model which one is best...", flush=True)
    advice = recommend(case, options)
    chosen = advice.option
    if advice.by_ai:
        print(f"AI ({MODEL}) recommends {chosen.name}: {advice.reason}")
    else:
        print(f"Fixed rules recommend {chosen.name}, because {advice.note}")
    print(f"\nChange in {case.cause.file}, line {case.cause.line}:")
    print(f"  - {chosen.old}")
    for line in chosen.new:
        print(f"  + {line}")

    try:
        said = input("\nType APPROVE to make this change. Anything else rejects it: ")
    except EOFError:  # nobody is there to answer
        said = ""
    approved = said.strip() == "APPROVE"
    person = git(code, "config", "user.name")
    remember(
        HERE / "data" / "decisions.jsonl",
        approved=approved,
        person=person,
        file=case.cause.file,
        option=chosen.name,
        recommended_by=MODEL if advice.by_ai else "fixed rules",
        reason=advice.reason,
    )
    if not approved:
        print("REJECTED. Nothing was changed.")
        return 0
    branch = apply(code, case.cause, chosen, person)
    print(f"DONE. Approved by {person}. The change is on the branch {branch}")
    print("It is not on main and not on GitHub. The next step is to scan it again.")
    return 0


def verify(findings: list[Finding], code: Path) -> int:
    check = prove(findings, code, HERE / "data" / "check", scan_again)
    remember(HERE / "data" / "checks.jsonl", **check)
    show_check(check)
    return 0 if check["verdict"] == "FIXED" else 1


def decide(graph, run: str, code: Path) -> int:
    """Asks the person. Without an answer, the run stays saved and keeps waiting."""
    print(f"\nThis run is saved as {run}. The last step needs Docker Desktop.")
    try:
        said = input("Type APPROVE or REJECT, or press Enter to decide later: ")
    except EOFError:  # nobody is there to answer
        said = ""
    said = said.strip()
    if said not in ("APPROVE", "REJECT"):
        print(f"Not decided. To go on later: python -m app resume {run}")
        return 0
    if said == "APPROVE" and not docker_ready():
        print("Docker is not running, so the fix could not be checked. Nothing is")
        print(f"changed yet. Open Docker Desktop, and then: python -m app resume {run}")
        return 1
    from app.workflow import answer

    person = git(code, "config", "user.name")
    state = answer(graph, run, said == "APPROVE", person, show_step)
    return 0 if state["outcome"] in ("FIXED", "REJECTED") else 1


def run_all(given: argparse.Namespace) -> int:
    # Loaded only when needed: LangGraph takes a few seconds to start.
    from app.workflow import open_workflow, start

    with open_workflow(HERE / "data") as graph:
        run, state = start(graph, given.reports, given.code, show_step)
        if state.get("outcome"):
            return 2 if state["outcome"] == "STOP" else 0
        return decide(graph, run, given.code)


def resume(run: str) -> int:
    from app.workflow import open_workflow, waiting

    with open_workflow(HERE / "data") as graph:
        state = waiting(graph, run)
        if state is None:
            print(f"STOP: no run {run} is waiting for an answer")
            return 2
        show_step("remediate", state)
        return decide(graph, run, Path(state["code"]))


def web(given: argparse.Namespace) -> int:
    import uvicorn

    from app.web import Desk, SavedDesk, create_app

    if given.saved:
        desk = SavedDesk(HERE / "saved")
    elif given.host != "127.0.0.1":
        # The page has no sign-in, so nobody else may reach its buttons.
        print("STOP: another --host is only allowed together with --saved")
        return 2
    else:
        desk = Desk(given.code.resolve(), HERE / "reports", HERE / "data")
    print(f"Open http://localhost:{given.port} in your browser. Ctrl + C stops it.")
    app = create_app(desk)
    uvicorn.run(app, host=given.host, port=given.port, log_level="warning")
    return 0


def fetch_reports() -> int:
    try:
        build = fetch(HERE / "reports")
    except (VerifyError, ReportError) as problem:
        print(f"STOP: {problem}")
        return 2
    print(f"The reports of build {build} are in reports/latest")
    return 0


def make_examples(folder: Path) -> int:
    from app.examples import make

    try:
        found = make(HERE.parent, folder.resolve(), HERE / "reports")
    except (ApplyError, VerifyError) as problem:
        print(f"STOP: {problem}")
        return 2
    for name, count in found.items():
        print(f"  {name}: {count} finding(s)")
    print(f"Next: python -m app web --code {folder}")
    return 0 if all(found.values()) else 1


def ask_sonar(given: argparse.Namespace) -> int:
    from app import sonar
    from app.examples import ask_sonar

    try:
        if given.stop:
            sonar.stop()
            print("SonarQube is stopped. Its results are kept")
            return 0
        found = ask_sonar(given.code.resolve(), HERE / "reports")
    except (ApplyError, VerifyError) as problem:
        print(f"STOP: {problem}")
        return 2
    for name, count in found.items():
        print(f"  {name}: {count} finding(s)")
    mine = sonar.account(sonar.DATA)
    print(f"See them on http://localhost:9000 as {mine['user']} {mine['password']}")
    return 0


def keep_runs() -> int:
    from app.web import keep

    kept = keep(HERE / "data", HERE / "saved")
    print("\n".join(kept) or "There are no finished runs from the web page yet")
    return 0 if kept else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("web", help="the same workflow as a web page")
    command.add_argument(
        "--code", type=Path, default=HERE.parent, help="project folder"
    )
    command.add_argument("--port", type=int, default=8100)
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--saved", action="store_true", help="only show saved runs")
    command = commands.add_parser("examples", help="a copy with planted problems")
    command.add_argument("folder", type=Path, help="a new folder outside the project")
    command = commands.add_parser("sonar", help="check the code with SonarQube")
    command.add_argument(
        "code", type=Path, nargs="?", default=HERE.parent, help="project folder"
    )
    command.add_argument("--stop", action="store_true", help="give its memory back")
    commands.add_parser("fetch", help="get the newest reports from Jenkins")
    commands.add_parser("keep", help="save the newest runs, to show them elsewhere")
    command = commands.add_parser("resume", help="answer a run that is still waiting")
    command.add_argument("run", help="the number that the run command showed")
    for name, text in {
        "run": "all agents, one after the other. Asks before it changes anything",
        "triage": "what to fix first",
        "investigate": "which line of code it comes from, explained by AI",
        "fix": "suggests a fix for the first case, and asks you before changing it",
        "verify": "scans the approved fix again, to prove that it worked",
    }.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("reports", type=Path, help="folder with scanner reports")
        if name != "triage":
            command.add_argument(
                "--code", type=Path, default=HERE.parent, help="project folder"
            )
        if name == "investigate":
            command.add_argument(
                "--no-ai", action="store_true", help="skip the AI text"
            )
    given = parser.parse_args()

    if given.command == "web":
        return web(given)
    if given.command == "examples":
        return make_examples(given.folder)
    if given.command == "sonar":
        return ask_sonar(given)
    if given.command == "fetch":
        return fetch_reports()
    if given.command == "keep":
        return keep_runs()
    try:
        if given.command == "run":
            return run_all(given)
        if given.command == "resume":
            return resume(given.run)
        if given.command == "verify":
            return verify(read_reports(given.reports)[1], given.code)
        problems = load(given.reports)
    except (ReportError, ApplyError, VerifyError) as problem:
        print(f"STOP: {problem}")
        return 2
    if given.command == "triage":
        show_problems(problems)
        return 0
    if not given.code.is_dir():
        print(f"STOP: there is no folder {given.code}")
        return 2
    cases = investigate(problems, given.code)
    if given.command == "fix":
        if not cases:
            print("There is nothing to fix")
            return 0
        try:
            return fix(cases[0], given.code)
        except ApplyError as problem:
            print(f"STOP: {problem}")
            return 2
    print(f"They come from {len(cases)} place(s) in the code")
    for number, case in enumerate(cases[:SHOWN], start=1):
        # The model is slow here, so it only explains the most urgent case.
        show_case(number, case, use_ai=number == 1 and not given.no_ai)
    if len(cases) > SHOWN:
        print(f"\n...and {len(cases) - SHOWN} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
