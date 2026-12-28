import json

import pytest

from app.findings import Finding
from app.investigate import Case, Cause
from app.remediate import options_for, recommend, version_that_solves
from app.threats import Threats
from app.triage import triage

APPROVED = {
    "old/nginx": {"use": "new/nginx:2", "why": "Moved", "update": "apk up", "user": "7"}
}


def case(file, text, *fixed, scanner="trivy"):
    findings = [
        Finding(scanner, f"CVE-{n}", "Bug", "HIGH", "x", package="lib", fixed=version)
        for n, version in enumerate(fixed or ["1"])
    ]
    return Case(Cause(file, 3, text, "why"), tuple(triage(findings, Threats())))


IMAGE = case("frontend/Dockerfile", "FROM old/nginx:1 AS final")


def says(**answer):
    return lambda messages, shape: {"message": {"content": json.dumps(answer)}}


def test_the_best_image_fix_comes_first():
    first, second, third = options_for(IMAGE, APPROVED)
    assert first.new == (
        "FROM new/nginx:2 AS final",
        "USER root",
        "RUN apk up",
        "USER 7",
    )
    assert second.new == ("FROM new/nginx:2 AS final",)
    assert third.new[0] == "FROM old/nginx:1 AS final"


@pytest.mark.parametrize("image", ["old/nginx", "old/nginx:1@sha256:ab", "old/nginx:1"])
def test_the_name_is_found_with_any_tag(image):
    assert options_for(case("a/Dockerfile", f"FROM {image}"), APPROVED)


@pytest.mark.parametrize(
    "problem",
    [
        case("a/Dockerfile", "FROM unknown:1"),
        case("a/Dockerfile", "FROM old/nginx:1", scanner="checkov"),
        case("a/notes.txt", "", scanner="gitleaks"),
        case("a/package.json", '"react": "1"', "2"),
        case("a/requirements.txt", "lib==1.0", "1.1", "2.0b1"),
        case("a/requirements.txt", "lib==1.0", ""),
        case("a/requirements.txt", "lib>=1.0", "1.1"),
        Case(None, IMAGE.problems),
    ],
)
def test_a_person_decides_when_there_is_no_safe_fix(problem):
    assert options_for(problem, APPROVED) == []


def test_a_library_gets_the_fixed_version():
    (option,) = options_for(case("a/requirements.txt", "lib==1.0", "1.1", "1.1"), {})
    assert option.new == ("lib==1.1",)


def test_the_ai_can_recommend_any_option_on_the_list():
    options = options_for(IMAGE, APPROVED)
    reason = "It moves to the image that still gets updates."
    advice = recommend(IMAGE, options, says(option="new-image", reason=reason))
    assert (advice.option, advice.reason, advice.by_ai) == (options[1], reason, True)


@pytest.mark.parametrize(
    "ask",
    [
        says(option="delete-everything", reason="It removes every single problem."),
        says(option="new-image", reason="It is safe since version 9.9.9 came out."),
        says(option="new-image"),
        says(option=["new-image"], reason="It moves to the better image."),
    ],
)
def test_a_bad_answer_falls_back_to_the_first_option(ask):
    options = options_for(IMAGE, APPROVED)
    advice = recommend(IMAGE, options, ask)
    assert (advice.option, advice.by_ai) == (options[0], False)
    assert advice.note


@pytest.mark.parametrize(
    ("installed", "fixes", "wanted"),
    [
        ("1.0", ["1.1", "1.3"], "1.3"),
        ("1.9", ["1.10"], "1.10"),
        ("2.0.1", ["1.26.17, 2.0.6"], "2.0.6"),
        ("1.0", ["1.1", ""], ""),
        ("3.0", ["2.0"], ""),
    ],
)
def test_the_lowest_version_that_solves_every_hole(installed, fixes, wanted):
    findings = [Finding("trivy", "A", "A", "HIGH", "x", fixed=fix) for fix in fixes]
    assert version_that_solves(findings, installed) == wanted
