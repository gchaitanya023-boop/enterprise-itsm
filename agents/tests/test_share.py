import json
import subprocess

import pytest

from app import fetch
from app.apply import ApplyError, git
from app.findings import ReportError
from app.share import base_of, repository, share
from app.verify import VerifyError


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/asha/shop.git",
        "https://github.com/asha/shop",
        "https://token@github.com/asha/shop.git",
        "git@github.com:asha/shop.git",
    ],
)
def test_the_repository_is_found_without_secrets(address):
    assert repository(address) == "asha/shop"


@pytest.mark.parametrize("address", ["", "/home/x.git", "https://evil.example/a/b"])
def test_other_places_are_refused(address):
    with pytest.raises(ApplyError):
        repository(address)


@pytest.mark.parametrize("branch", ["main", "fix/other", "fix/agent-a:main", "-f"])
def test_other_branches_are_never_sent(tmp_path, branch):
    with pytest.raises(ApplyError, match="Only a fix"):
        share(tmp_path, branch)


def test_the_fix_goes_back_to_where_it_started(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    git(tmp_path, "config", "user.name", "Asha")
    git(tmp_path, "config", "user.email", "asha@example.com")
    git(tmp_path, "config", "commit.gpgsign", "false")
    for name in ("old", "new"):
        git(tmp_path, "commit", "--allow-empty", "-m", name)
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "main")
    git(tmp_path, "update-ref", "refs/remotes/origin/demo/before-fix", "main~1")
    for branch, start in {"fix/agent-a": "main", "fix/agent-b": "main~1"}.items():
        git(tmp_path, "switch", "-c", branch, start)
        git(tmp_path, "commit", "--allow-empty", "-m", "fix")
    assert base_of(tmp_path, "fix/agent-a") == "main"
    assert base_of(tmp_path, "fix/agent-b") == "demo/before-fix"


def jenkins(monkeypatch, answer, files=None):
    def docker(*command):
        if command[0] == "cp":
            for name, text in files.items():
                with open(f"{command[-1]}/{name}", "w") as file:
                    file.write(text)
            return ""
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(fetch, "docker", docker)


@pytest.fixture
def reports(tmp_path):
    (tmp_path / "latest").mkdir()
    (tmp_path / "latest/trivy-old.json").write_text("{}")
    return tmp_path


def names(reports):
    return [path.name for path in (reports / "latest").iterdir()]


def test_new_reports_replace_the_old_ones(reports, monkeypatch):
    jenkins(monkeypatch, "12\n", {"gitleaks.json": json.dumps([])})
    assert fetch.fetch(reports) == "12"
    assert names(reports) == ["gitleaks.json"]


@pytest.mark.parametrize(
    ("answer", "files", "error"),
    [
        (VerifyError("No such container"), {}, VerifyError),
        ("", {}, VerifyError),
        ("12", {"gitleaks.json": "broken"}, ReportError),
        ("12", {}, ReportError),
    ],
)
def test_the_old_reports_stay_when_something_fails(
    reports, monkeypatch, answer, files, error
):
    jenkins(monkeypatch, answer, files)
    with pytest.raises(error):
        fetch.fetch(reports)
    assert names(reports) == ["trivy-old.json"]
