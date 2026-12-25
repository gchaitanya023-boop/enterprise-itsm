import json

import pytest

from app.explain import explain, facts
from app.findings import Finding
from app.investigate import Case, Cause
from app.threats import Threats
from app.triage import triage

hole = Finding("trivy", "CVE-2026-1", "Memory bug", "CRITICAL", "x", package="brotli")
CASE = Case(
    Cause("frontend/Dockerfile", 7, "FROM old/nginx:1.2", "It chooses the image"),
    tuple(triage([hole], Threats())),
)


def says(problem, risk="An attacker might run code.", reason="stop"):
    content = json.dumps({"problem": problem, "risk": risk})
    return lambda messages, shape: {
        "message": {"content": content},
        "done_reason": reason,
    }


def test_the_model_gets_the_facts():
    text = facts(CASE)
    for part in (
        "frontend/Dockerfile, line 7",
        "old/nginx:1.2",
        "brotli",
        "Memory bug",
    ):
        assert part in text


def test_a_good_answer_is_used():
    answer = explain(CASE, says("The base image brings an unsafe package."))
    assert answer.by_ai
    assert answer.text.endswith("An attacker might run code.")


@pytest.mark.parametrize(
    "ask",
    [
        says("This is really CVE-2020-9999 in the image."),
        says("Version 9.9.9 of the package is unsafe here."),
        says("Read more about it at http://example.com today."),
        says("The base image brings an unsafe package.", reason="length"),
        says("", ""),
        lambda messages, shape: {"message": {"content": "not json"}},
        lambda messages, shape: {"error": "model not found"},
        lambda messages, shape: {"message": {"content": "[1]"}},
    ],
)
def test_a_bad_answer_is_thrown_away(ask):
    answer = explain(CASE, ask)
    assert not answer.by_ai
    assert answer.note
    assert answer.text == "Critical severity: brotli."


def test_it_works_without_the_model():
    def asleep(messages, shape):
        raise OSError("connection refused")

    answer = explain(CASE, asleep)
    assert not answer.by_ai
    assert "connection refused" in answer.note
