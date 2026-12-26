import json
import subprocess

import pytest

from app import model
from app.apply import ApplyError, git
from app.verify import VerifyError
from app.workflow import answer, open_workflow, start, waiting

OLD = "nginxinc/nginx-unprivileged:1"
HOLE = {"VulnerabilityID": "GHSA-1", "PkgName": "lib", "Severity": "HIGH"}


@pytest.fixture
def code(tmp_path):
    folder = tmp_path / "code"
    (folder / "web").mkdir(parents=True)
    (folder / "web/Dockerfile").write_text(f"FROM {OLD}\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(folder)], check=True)
    git(folder, "config", "user.name", "Asha")
    git(folder, "config", "user.email", "asha@example.com")
    git(folder, "config", "commit.gpgsign", "false")
    git(folder, "add", ".")
    git(folder, "commit", "-m", "start")
    return folder


@pytest.fixture
def reports(tmp_path):
    folder = tmp_path / "reports"
    folder.mkdir()
    save_report(folder, [HOLE])
    return folder


def save_report(folder, holes, image=OLD):
    result = {"Target": "alpine", "Class": "os-pkgs", "Vulnerabilities": holes}
    report = {"ArtifactName": image, "ArtifactType": "container_image"}
    (folder / "trivy-a.json").write_text(json.dumps({**report, "Results": [result]}))


@pytest.fixture(autouse=True)
def no_ollama(monkeypatch):
    monkeypatch.setattr(model, "unload", lambda: None)


def fake_ai(messages, shape):
    if "option" in shape["properties"]:
        said = {"option": "new-image", "reason": "This image still gets updates."}
    else:
        said = {"problem": "The base image is unsafe.", "risk": "It can be attacked."}
    return {"message": {"content": json.dumps(said)}}


def clean_scan(code, file, work):
    return []


class Steps(list):
    def __call__(self, agent, state):
        self.append(agent)


def workflow(tmp_path, scan=clean_scan):
    return open_workflow(tmp_path / "data", ask=fake_ai, scan=scan)


def test_it_stops_and_waits_for_a_person(tmp_path, code, reports):
    steps = Steps()
    with workflow(tmp_path) as graph:
        run, state = start(graph, reports, code, steps)
        assert waiting(graph, run)["advice"]["option"] == "new-image"
    assert steps == ["triage", "investigate", "remediate"]
    assert "outcome" not in state
    assert git(code, "branch", "--show-current") == "main"
    assert git(code, "status", "--porcelain") == ""


def test_the_answer_can_come_after_a_restart(tmp_path, code, reports):
    with workflow(tmp_path) as graph:
        run, _ = start(graph, reports, code, Steps())
    steps = Steps()
    with workflow(tmp_path) as graph:  # opened again, as after a restart
        state = answer(graph, run, True, "Asha", steps)
        assert waiting(graph, run) is None
    assert steps == ["approve", "apply", "validate"]
    assert (state["outcome"], state["check"]["gone"]) == ("FIXED", 1)
    assert git(code, "branch", "--show-current") == state["branch"]
    text = (code / "web/Dockerfile").read_text()
    assert text == "FROM nginx/nginx-unprivileged:stable-alpine-slim\n"


def test_no_means_no(tmp_path, code, reports):
    with workflow(tmp_path) as graph:
        run, _ = start(graph, reports, code, Steps())
        state = answer(graph, run, False, "Asha", Steps())
        assert state["outcome"] == "REJECTED"
        # A rejected run cannot be approved later.
        with pytest.raises(ApplyError, match="not waiting"):
            answer(graph, run, True, "Asha", Steps())
    assert git(code, "branch", "--list") == "* main"
    log = (tmp_path / "data/decisions.jsonl").read_text().splitlines()
    assert [json.loads(line)["approved"] for line in log] == [False]


def test_a_failed_check_is_never_called_fixed(tmp_path, code, reports):
    def no_docker(code, file, work):
        raise VerifyError("Docker did not start")

    with workflow(tmp_path, no_docker) as graph:
        run, _ = start(graph, reports, code, Steps())
        state = answer(graph, run, True, "Asha", Steps())
    assert state["outcome"] == "NOT PROVEN"
    assert "Docker did not start" in state["note"]


def test_code_that_changed_while_waiting_is_left_alone(tmp_path, code, reports):
    with workflow(tmp_path) as graph:
        run, _ = start(graph, reports, code, Steps())
        (code / "web/Dockerfile").write_text("FROM other:1\n")
        git(code, "commit", "-am", "someone else was faster")
        state = answer(graph, run, True, "Asha", Steps())
    assert state["outcome"] == "STOP"
    assert (code / "web/Dockerfile").read_text() == "FROM other:1\n"


@pytest.mark.parametrize(
    ("holes", "image", "outcome"),
    [([], OLD, "NOTHING TO DO"), ([HOLE], "unknown:1", "NEEDS A PERSON")],
)
def test_it_ends_early_when_there_is_no_fix(
    tmp_path, code, reports, holes, image, outcome
):
    save_report(reports, holes, image)
    with workflow(tmp_path) as graph:
        run, state = start(graph, reports, code, Steps())
        assert waiting(graph, run) is None
    assert state["outcome"] == outcome


def test_a_broken_report_stops_the_run(tmp_path, code, reports):
    (reports / "trivy-a.json").write_text("not json")
    with workflow(tmp_path) as graph:
        _, state = start(graph, reports, code, Steps())
    assert state["outcome"] == "STOP"
