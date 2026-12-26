"""Joins the four agents into one workflow, with LangGraph.

    triage -> investigate -> remediate -> approve -> apply -> validate

At "approve" the workflow stops and saves itself in a small database file. It goes
on only when a person answers, even if the computer was restarted in between.
There is no way from "remediate" to "apply" that goes around the person.
"""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app import model
from app.apply import ApplyError, apply, check_ready, remember
from app.explain import explain
from app.findings import Finding, ReportError, read_reports
from app.investigate import Case, Cause, investigate
from app.remediate import Option, options_for, recommend
from app.threats import load_threats
from app.triage import triage
from app.verify import Scan, VerifyError, prove, scan_again

AGENTS = ["triage", "investigate", "remediate", "approve", "apply", "validate"]
OnStep = Callable[[str, dict], None]


class State(TypedDict, total=False):
    """What the agents pass on. Only simple values, so that it can be saved."""

    reports: str
    code: str
    summary: dict
    case: dict
    explanation: dict
    options: list[dict]
    advice: dict
    decision: dict
    branch: str
    check: dict
    outcome: str  # set by the agent after which the workflow ends
    note: str


def stops_safely(agent: Callable[[State], dict]) -> Callable[[State], dict]:
    """An expected problem ends the workflow with a message, not with a crash."""

    def run(state: State) -> dict:
        try:
            return agent(state)
        except (ReportError, ApplyError, VerifyError) as problem:
            return {"outcome": "STOP", "note": str(problem)}

    return run


def build(data: Path, saver, ask: model.Ask = model.ask, scan: Scan = scan_again):
    def findings_of(state: State) -> list[Finding]:
        return read_reports(Path(state["reports"]))[1]

    def first_case(state: State) -> Case:
        findings = findings_of(state)
        threats = load_threats({finding.rule for finding in findings}, data)
        return investigate(triage(findings, threats), Path(state["code"]))[0]

    def run_triage(state: State) -> dict:
        findings = findings_of(state)
        threats = load_threats({finding.rule for finding in findings}, data)
        problems = triage(findings, threats)
        summary = {
            "findings": len(findings),
            "problems": len(problems),
            "missing": list(threats.missing),
            "first": [
                f"[{p.priority.name}] {p.main.package or p.main.rule}: {p.reason}"
                for p in problems[:3]
            ],
        }
        if problems:
            return {"summary": summary}
        note = "the scanners found nothing to fix"
        return {"summary": summary, "outcome": "NOTHING TO DO", "note": note}

    def run_investigate(state: State) -> dict:
        case = first_case(state)
        options = options_for(case)
        if options:
            check_ready(Path(state["code"]))  # before the slow AI, not after it
        told = explain(case, ask)
        cause = asdict(case.cause or Cause("", 0, "", ""))
        update = {
            "case": {**cause, "holes": case.holes},
            "options": [{**asdict(o), "new": list(o.new)} for o in options],
            "explanation": {
                "text": told.text,
                "by": f"AI ({model.MODEL})" if told.by_ai else f"No AI ({told.note})",
            },
        }
        if options:
            return update
        note = "there is no safe automatic fix for this"
        if not case.cause:
            note += ". If the report is older than the code, scan again first"
        return {**update, "outcome": "NEEDS A PERSON", "note": note}

    def run_remediate(state: State) -> dict:
        options = [Option(**{**o, "new": tuple(o["new"])}) for o in state["options"]]
        advice = recommend(first_case(state), options, ask)
        by = f"AI ({model.MODEL})" if advice.by_ai else f"No AI ({advice.note})"
        return {
            "advice": {
                "option": advice.option.name,
                "reason": advice.reason,
                "by": by,
            }
        }

    def run_approve(state: State) -> dict:
        # Everything before interrupt() runs again after the answer, so do nothing.
        said = interrupt({"question": "Make this change?", "advice": state["advice"]})
        approved = isinstance(said, dict) and said.get("approved") is True
        person = said.get("person", "") if isinstance(said, dict) else ""
        decision = {"approved": approved, "person": person}
        remember(
            data / "decisions.jsonl",
            **decision,
            file=state["case"]["file"],
            option=state["advice"]["option"],
            recommended_by=state["advice"]["by"],
            reason=state["advice"]["reason"],
        )
        if approved:
            return {"decision": decision}
        note = "nothing was changed"
        return {"decision": decision, "outcome": "REJECTED", "note": note}

    def run_apply(state: State) -> dict:
        if state["decision"]["approved"] is not True:  # checked twice on purpose
            raise ApplyError("Nobody approved this change")
        case, chosen = state["case"], state["advice"]["option"]
        cause = Cause(case["file"], case["line"], case["text"], case["why"])
        option = next(o for o in state["options"] if o["name"] == chosen)
        option = Option(**{**option, "new": tuple(option["new"])})
        code, person = Path(state["code"]), state["decision"]["person"]
        return {"branch": apply(code, cause, option, person)}

    def run_validate(state: State) -> dict:
        model.unload()
        try:
            check = prove(findings_of(state), Path(state["code"]), data / "check", scan)
        except VerifyError as problem:
            # The change was made, so say clearly that it is not proven yet.
            note = f"{problem}\nSolve this, and then use the verify command"
            return {"outcome": "NOT PROVEN", "note": note}
        remember(data / "checks.jsonl", **check)
        note = f"{check['gone']} of {check['before']} finding(s) are gone"
        return {"check": check, "outcome": check["verdict"], "note": note}

    steps = [
        run_triage,
        run_investigate,
        run_remediate,
        run_approve,
        run_apply,
        run_validate,
    ]
    graph = StateGraph(State)
    for name, step in zip(AGENTS, steps, strict=True):
        graph.add_node(name, stops_safely(step))
    graph.add_edge(START, AGENTS[0])
    for name, following in zip(AGENTS, AGENTS[1:], strict=False):
        graph.add_conditional_edges(
            name,
            lambda state, following=following: (
                "end" if state.get("outcome") else "go on"
            ),
            {"end": END, "go on": following},
        )
    graph.add_edge(AGENTS[-1], END)
    return graph.compile(checkpointer=saver)


@contextmanager
def open_workflow(data: Path, **parts) -> Iterator:
    data.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(data / "runs.sqlite", check_same_thread=False)
    try:
        yield build(data, SqliteSaver(database), **parts)
    finally:
        database.close()


def settings(run: str) -> dict:
    return {"configurable": {"thread_id": run}}


def go(graph, run: str, given, on_step: OnStep) -> dict:
    known = dict(graph.get_state(settings(run)).values)
    if isinstance(given, dict):
        known |= given
    for update in graph.stream(given, settings(run), stream_mode="updates"):
        for agent, news in update.items():
            if agent in AGENTS:  # and not the "waiting for a person" message
                known |= news or {}
                on_step(agent, known)
    return known


def new_run() -> str:
    return f"{datetime.now():%m%d-%H%M%S}"


def start(
    graph, reports: Path, code: Path, on_step: OnStep, run: str = ""
) -> tuple[str, dict]:
    """Runs until a person has to answer, or until there is nothing more to do."""
    run = run or new_run()
    first = {"reports": str(reports.resolve()), "code": str(code.resolve())}
    return run, go(graph, run, first, on_step)


def waiting(graph, run: str) -> dict | None:
    """What a run knows so far, or None if it does not wait for an answer."""
    saved = graph.get_state(settings(run))
    return saved.values if "approve" in saved.next else None


def answer(graph, run: str, approved: bool, person: str, on_step: OnStep) -> dict:
    if waiting(graph, run) is None:
        raise ApplyError(f"Run {run} is not waiting for an answer")
    said = Command(resume={"approved": approved, "person": person})
    return go(graph, run, said, on_step)
