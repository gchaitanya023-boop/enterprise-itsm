import pytest

from app.findings import Finding
from app.investigate import base_image, investigate
from app.threats import Threats
from app.triage import triage

DOCKERFILE = """FROM node:24-slim AS source
RUN npm ci

FROM source AS build
RUN npm run build

FROM old/nginx:1 AS final
COPY --from=build /src/dist /html
"""


@pytest.fixture
def code(tmp_path):
    (tmp_path / "frontend").mkdir()
    (tmp_path / "backend").mkdir()
    (tmp_path / "frontend/Dockerfile").write_text(DOCKERFILE)
    (tmp_path / "frontend/package.json").write_text('{\n  "react": "19.3.1"\n}')
    (tmp_path / "backend/Dockerfile").write_text("FROM python:3 AS base\nFROM base\n")
    (tmp_path / "backend/requirements.txt").write_text("fastapi==1.0\nPy_JWT==2.0\n")
    return tmp_path


def in_image(package, image="old/nginx:1", kind="os-pkgs", target="alpine"):
    return Finding(
        "trivy", "CVE-1", "x", "HIGH", target, package=package, image=image, kind=kind
    )


def cases(code, *findings):
    return investigate(triage(list(findings), Threats()), code)


def test_problems_with_the_same_cause_become_one_case(code):
    (case,) = cases(code, in_image("curl"), in_image("nginx"))
    assert (case.cause.file, case.cause.line) == ("frontend/Dockerfile", 7)
    assert case.cause.text == "FROM old/nginx:1 AS final"
    assert (len(case.problems), case.holes) == (2, 2)


def test_an_image_saved_by_jenkins_is_matched_by_its_folder(code):
    (case,) = cases(code, in_image("zlib", image="/src/backend.tar"))
    # "FROM base" leads back to the first line.
    assert (case.cause.file, case.cause.line) == ("backend/Dockerfile", 1)


def test_an_image_that_we_do_not_use_has_no_cause(code):
    found = cases(code, in_image("a", image="x:1"), in_image("b", image="x:1"))
    assert [case.cause for case in found] == [None, None]


@pytest.mark.parametrize(
    ("package", "target", "place"),
    [
        ("react", "package-lock.json", ("frontend/package.json", 2)),
        ("pyjwt", "requirements.txt", None),
        ("py-jwt", "requirements.txt", ("backend/requirements.txt", 2)),
        ("fast", "requirements.txt", None),
    ],
)
def test_a_library_is_found_in_its_list(code, package, target, place):
    (case,) = cases(code, in_image(package, "", "lang-pkgs", target))
    cause = case.cause
    assert (cause and (cause.file, cause.line)) == place


def test_the_line_with_a_secret_is_never_shown(code):
    (code / "notes.txt").write_text("password=do-not-copy-me")
    leak = Finding("gitleaks", "key", "Key", "CRITICAL", "notes.txt", line=1)
    (case,) = cases(code, leak)
    assert case.cause.file == "notes.txt"
    assert "do-not-copy-me" not in repr(case)


def test_files_outside_the_project_are_never_read(code):
    setting = Finding("checkov", "CKV_1", "x", "UNKNOWN", "../../etc/passwd", line=1)
    assert cases(code, setting)[0].cause is None


def test_options_and_small_letters_in_a_dockerfile():
    assert base_image(["from --platform=linux/amd64 a:1 as x"]) == (1, "a:1")
    assert base_image(["RUN ls"]) is None


def test_the_folder_decides_when_two_parts_use_the_same_library(code):
    (code / "agents").mkdir()
    (code / "agents/requirements.txt").write_text("fastapi==1.0\n")
    library = {"image": "", "kind": "lang-pkgs"}
    (case,) = cases(
        code, in_image("fastapi", target="backend/requirements.txt", **library)
    )
    assert case.cause.file == "backend/requirements.txt"
    # An older report does not say which one, so a person has to look.
    (case,) = cases(code, in_image("fastapi", target="requirements.txt", **library))
    assert case.cause is None
