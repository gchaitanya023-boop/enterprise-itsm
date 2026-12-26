import json
import subprocess
import sys

import pytest

from app import __main__ as program
from app import verify
from app.apply import git
from app.findings import Finding
from app.verify import VerifyError, about, approved_file, compare


def hole(rule, package="lib", **more):
    more = {"image": "old:1", "kind": "os-pkgs", "target": "alpine"} | more
    return Finding("trivy", rule, rule, "HIGH", package=package, **more)


def test_gone_left_and_new_are_counted_apart():
    result = compare([hole("A"), hole("B")], [hole("B"), hole("C")])
    assert [f.rule for f in result.gone] == ["A"]
    assert [f.rule for f in result.left] == ["B"]
    assert [f.rule for f in result.new] == ["C"]


@pytest.mark.parametrize(
    ("after", "verdict"),
    [
        ([], "FIXED"),
        ([hole("B")], "NOT FULLY FIXED"),
        ([hole("C")], "NOT FULLY FIXED"),
        ([hole("A"), hole("B")], "NOT FIXED"),
    ],
)
def test_only_a_clean_scan_counts_as_fixed(after, verdict):
    assert compare([hole("A"), hole("B")], after).verdict == verdict


def test_only_findings_about_the_changed_file_count():
    web = hole("A", image="/src/web.tar")
    other = hole("B", image="/src/api.tar")
    library = hole("C", image="", kind="lang-pkgs", target="requirements.txt")
    everything = [web, other, library]
    assert about(everything, "web/Dockerfile") == [web]
    assert about(everything, "api/requirements.txt") == [library]


@pytest.fixture
def code(tmp_path):
    folder = tmp_path / "code"
    (folder / "web").mkdir(parents=True)
    (folder / "web/Dockerfile").write_text("FROM old:1\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], check=True)
    git(folder, "config", "user.name", "Asha")
    git(folder, "config", "user.email", "asha@example.com")
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "add", ".")
    git(folder, "commit", "-m", "start")
    return folder


def approve(code):
    git(code, "switch", "-c", "fix/agent-new-image")
    (code / "web/Dockerfile").write_text("FROM new:2\n")
    git(code, "commit", "-am", "fix")


def test_without_an_approved_fix_nothing_is_checked(code):
    with pytest.raises(VerifyError, match="no approved fix"):
        approved_file(code)


def test_changes_after_the_approval_are_refused(code):
    approve(code)
    (code / "web/Dockerfile").write_text("FROM other:3\n")
    with pytest.raises(VerifyError, match="nobody approved"):
        approved_file(code)


@pytest.mark.parametrize(
    ("after", "status", "said"),
    [
        ({"Results": []}, 0, "\nFIXED"),
        (None, 2, "STOP"),  # Trivy gave no report: never call that good news
    ],
)
def test_the_whole_check(code, tmp_path, monkeypatch, capsys, after, status, said):
    approve(code)
    result = {
        "Target": "alpine",
        "Class": "os-pkgs",
        "Vulnerabilities": [{"VulnerabilityID": "CVE-1", "PkgName": "lib"}],
    }
    before = {
        "ArtifactName": "old:1",
        "ArtifactType": "container_image",
        "Results": [result],
    }
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "trivy-a.json").write_text(json.dumps(before))
    work = tmp_path / "data/check"
    work.mkdir(parents=True)
    (work / "trivy-after.json").write_text('{"Results": []}')  # from an earlier check
    commands = []

    def docker(*command):
        commands.append(command[0])
        if command[0] == "run" and after is not None:
            (work / "trivy-after.json").write_text(json.dumps(after))

    monkeypatch.setattr(verify, "docker", docker)
    monkeypatch.setattr(program, "HERE", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["app", "verify", str(reports), "--code", str(code)]
    )
    assert program.main() == status
    assert said in capsys.readouterr().out
    assert commands == ["build", "save", "run"]
