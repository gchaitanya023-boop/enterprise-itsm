import json
import subprocess
import sys

import pytest

from app import __main__ as program
from app.apply import ApplyError, apply, changed_text, git
from app.investigate import Cause
from app.remediate import Option

CAUSE = Cause("web/Dockerfile", 2, "FROM old:1", "why")
OPTION = Option("new-image", "Use new", "x", "FROM old:1", ("FROM new:2", "USER 7"))
HOLE = {"VulnerabilityID": "GHSA-1", "PkgName": "lib", "Severity": "HIGH"}
OLD = "nginxinc/nginx-unprivileged:1"


@pytest.fixture
def code(tmp_path):
    folder = tmp_path / "code"
    (folder / "web").mkdir(parents=True)
    (folder / "web/Dockerfile").write_bytes(b"# web\nFROM old:1\nRUN ls\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], check=True)
    git(folder, "config", "user.name", "Asha")
    git(folder, "config", "user.email", "asha@example.com")
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "add", ".")
    git(folder, "commit", "-m", "start")
    return folder


def test_the_change_is_made_on_a_new_branch_only(code):
    branch = apply(code, CAUSE, OPTION, "Asha")
    assert git(code, "branch", "--show-current") == branch
    assert git(code, "show", "HEAD:web/Dockerfile") == (
        "# web\nFROM new:2\nUSER 7\nRUN ls"
    )
    assert "FROM old:1" in git(code, "show", "main:web/Dockerfile")
    assert "Approved by: Asha" in git(code, "log", "-1", "--format=%B")


def test_unsaved_work_is_never_mixed_in(code):
    (code / "notes.txt").write_text("mine")
    with pytest.raises(ApplyError, match="not committed"):
        apply(code, CAUSE, OPTION, "Asha")
    assert git(code, "branch", "--show-current") == "main"


def test_a_file_that_changed_in_the_meantime_is_left_alone():
    with pytest.raises(ApplyError, match="has changed"):
        changed_text("# web\nFROM other:1\n", CAUSE, OPTION)


def test_windows_line_endings_stay():
    text = changed_text("# web\r\nFROM old:1\r\n", CAUSE, OPTION)
    assert text == "# web\r\nFROM new:2\r\nUSER 7\r\n"


@pytest.mark.parametrize(
    ("typed", "approved"),
    [("APPROVE", True), ("yes", False), ("", False), (None, False)],
)
def test_only_the_word_approve_changes_anything(
    code, tmp_path, monkeypatch, typed, approved
):
    (code / "web/Dockerfile").write_text(f"FROM {OLD}\n")
    git(code, "commit", "-am", "use the old image")
    result = {"Target": "alpine", "Class": "os-pkgs", "Vulnerabilities": [HOLE]}
    report = {
        "ArtifactName": OLD,
        "ArtifactType": "container_image",
        "Results": [result],
    }
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "trivy-a.json").write_text(json.dumps(report))

    def answer(question):
        if typed is None:
            raise EOFError
        return typed

    def no_model(messages, shape):
        raise OSError("not needed here")

    monkeypatch.setattr(program, "HERE", tmp_path)
    monkeypatch.setattr("builtins.input", answer)
    real = program.recommend
    monkeypatch.setattr(program, "recommend", lambda c, o: real(c, o, no_model))
    command = ["app", "fix", str(reports), "--code", str(code)]
    monkeypatch.setattr(sys, "argv", command)

    assert program.main() == 0
    assert (git(code, "branch", "--show-current") != "main") == approved
    log = (tmp_path / "data/decisions.jsonl").read_text()
    assert json.loads(log)["approved"] == approved
