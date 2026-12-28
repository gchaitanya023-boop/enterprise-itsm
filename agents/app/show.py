"""Prints what each agent did."""

SHOWN = 10


def show_check(check: dict) -> None:
    print(f"\n{check['verdict']} on {check['branch']}")
    print(f"  Before: {check['before']} finding(s)")
    print(f"  Gone:   {check['gone']}")
    print(f"  Left:   {check['left']}")
    print(f"  New:    {check['new']}")
    for line in check["open"][:SHOWN]:
        print(f"  - {line}")
    if check.get("scanner", "trivy") == "trivy":
        print("This counts HIGH and CRITICAL holes that have a fix, as Jenkins does.")
    else:
        print(
            f"Checked again with {check['scanner'].capitalize()}, in the changed file."
        )


def show_triage(state: dict) -> None:
    summary = state["summary"]
    print("\n[1/4] TRIAGE: what should be fixed first?")
    print(f"  {summary['findings']} finding(s), {summary['problems']} problem(s)")
    if summary["missing"]:
        missing = " or ".join(summary["missing"])
        print(f"  WARNING: no {missing} data. The order may be wrong.")
    for line in summary["first"]:
        print(f"  - {line}")


def show_investigate(state: dict) -> None:
    case, text = state["case"], state["explanation"]
    print("\n[2/4] INVESTIGATOR: where does it come from?")
    print(f"  {case['holes']} finding(s) come from the same place:")
    if case["file"]:
        print(f"  {case['file']}, line {case['line']}")
        print(f"  {case['text'] or '(hidden, because it is a secret)'}")
    else:
        print("  not found in the code")
    print(f"  {text['by']}: {text['text']}")


def show_remediate(state: dict) -> None:
    advice = state["advice"]
    option = next(o for o in state["options"] if o["name"] == advice["option"])
    print("\n[3/4] REMEDIATION: how can it be fixed?")
    for other in state["options"]:
        print(f"  - {other['name']}: {other['title']}")
    print(f"  {advice['by']} recommends {advice['option']}: {advice['reason']}")
    print(f"\n  Change in {state['case']['file']}, line {state['case']['line']}:")
    print(f"  - {option['old']}")
    for line in option["new"]:
        print(f"  + {line}")


def show_step(agent: str, state: dict) -> None:
    """Called after each agent, with everything that is known by then."""
    if agent == "triage" and "summary" in state:
        show_triage(state)
    elif agent == "investigate" and "case" in state:
        show_investigate(state)
    elif agent == "remediate" and "advice" in state:
        show_remediate(state)
    elif agent == "apply" and "branch" in state:
        print(f"\nAPPROVED by {state['decision']['person']}")
        print(f"  Changed on the new branch {state['branch']}, not on main")
        print("\n[4/4] VALIDATION: did it really work?", flush=True)
    elif agent == "validate" and "check" in state:
        show_check(state["check"])
        return
    if state.get("outcome"):
        print(f"\n{state['outcome']}: {state['note']}")
