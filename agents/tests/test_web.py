import json
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from app import model, web
from app.apply import git
from app.web import Desk, SavedDesk, create_app, keep

OLD = "nginxinc/nginx-unprivileged:1"
HOLE = {"VulnerabilityID": "GHSA-1", "PkgName": "lib", "Severity": "HIGH"}
OURS = {"X-Agents": "page"}


def no_ai(messages, shape):
    raise OSError("not needed here")


@pytest.fixture
def desk(tmp_path, monkeypatch):
    code = tmp_path / "code"
    (code / "web").mkdir(parents=True)
    (code / "web/Dockerfile").write_text(f"FROM {OLD}\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(code)], check=True)
    git(code, "config", "user.name", "Asha")
    git(code, "config", "user.email", "asha@example.com")
    git(code, "config", "commit.gpgsign", "false")
    git(code, "add", ".")
    git(code, "commit", "-m", "start")
    result = {"Target": "alpine", "Class": "os-pkgs", "Vulnerabilities": [HOLE]}
    report = {"ArtifactName": OLD, "ArtifactType": "container_image"}
    (tmp_path / "reports/old").mkdir(parents=True)
    (tmp_path / "reports/old/trivy-a.json").write_text(
        json.dumps({**report, "Results": [result]})
    )
    monkeypatch.setattr(model, "unload", lambda: None)
    monkeypatch.setattr(web, "docker_ready", lambda: True)
    monkeypatch.setattr(web, "ollama_ready", lambda: False)
    return Desk(
        code,
        tmp_path / "reports",
        tmp_path / "data",
        ask=no_ai,
        scan=lambda code, file, work: [],
    )


@pytest.fixture
def browser(desk):
    return TestClient(create_app(desk), base_url="http://127.0.0.1", headers=OURS)


def finish(desk, browser, run):
    desk.worker.join(20)
    return browser.get(f"/api/runs/{run}").json()


def begin(desk, browser):
    answer = browser.post("/api/runs", json={"reports": "old"})
    assert answer.status_code == 201
    return finish(desk, browser, answer.json()["id"])


def test_a_run_waits_and_the_approve_button_goes_on(desk, browser):
    run = begin(desk, browser)
    assert (run["status"], run["agent"]) == ("waiting", "approve")
    assert git(desk.code, "branch", "--show-current") == "main"

    path = f"/api/runs/{run['id']}/answer"
    assert browser.post(path, json={"approved": True}).status_code == 200
    run = finish(desk, browser, run["id"])
    assert (run["status"], run["state"]["outcome"]) == ("done", "FIXED")
    assert run["state"]["decision"] == {"approved": True, "person": "Asha"}
    assert browser.post(path, json={"approved": True}).status_code == 409

    assert browser.get("/api/status").json()["code"]["fixed"]
    assert browser.post("/api/go-back", json={}).status_code == 200
    assert OLD in (desk.code / "web/Dockerfile").read_text()
    assert run["state"]["branch"] in git(desk.code, "branch", "--list")


def test_the_reject_button_changes_nothing(desk, browser):
    run = begin(desk, browser)
    browser.post(f"/api/runs/{run['id']}/answer", json={"approved": False})
    assert finish(desk, browser, run["id"])["state"]["outcome"] == "REJECTED"
    assert git(desk.code, "branch", "--list") == "* main"


def test_without_docker_nothing_can_be_approved(desk, browser, monkeypatch):
    run = begin(desk, browser)
    monkeypatch.setattr(web, "docker_ready", lambda: False)
    path = f"/api/runs/{run['id']}/answer"
    answer = browser.post(path, json={"approved": True})
    assert answer.status_code == 409
    assert "Docker" in answer.json()["detail"]
    assert browser.get(f"/api/runs/{run['id']}").json()["status"] == "waiting"


def test_runs_are_still_there_after_a_restart(desk, browser):
    run = begin(desk, browser)
    again = Desk(desk.code, desk.reports, desk.data)
    assert again.runs[run["id"]]["status"] == "waiting"


def test_other_websites_cannot_press_the_buttons(desk):
    app = create_app(desk)
    stranger = TestClient(app, base_url="http://127.0.0.1")
    assert stranger.post("/api/runs", json={"reports": "old"}).status_code == 403
    assert stranger.post("/api/go-back", json={}).status_code == 403
    other_name = TestClient(app, base_url="http://evil.example", headers=OURS)
    assert other_name.get("/api/runs").status_code == 400


@pytest.mark.parametrize("name", ["../reports/old", "missing", "", "/etc"])
def test_only_listed_reports_can_be_used(browser, name):
    assert browser.post("/api/runs", json={"reports": name}).status_code == 409


def test_an_unknown_run_is_not_found(browser):
    assert browser.get("/api/runs/1-1").status_code == 404


def test_the_page_opens(browser):
    page = browser.get("/")
    assert "Security agents" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert browser.get("/static/page.js").status_code == 200


def test_saved_runs_can_be_shown_but_not_changed(desk, browser, tmp_path):
    run = begin(desk, browser)
    browser.post(f"/api/runs/{run['id']}/answer", json={"approved": False})
    finish(desk, browser, run["id"])
    waits = begin_next(desk, browser)
    saved = tmp_path / "saved"
    assert keep(desk.data, saved) == [f"REJECTED: {run['id']}.json"]

    text = (saved / f"{run['id']}.json").read_text()
    assert str(tmp_path) not in text  # no folder names of this computer
    viewer = TestClient(
        create_app(SavedDesk(saved)), base_url="http://127.0.0.1", headers=OURS
    )
    assert viewer.get("/api/status").json()["saved_only"]
    assert [r["id"] for r in viewer.get("/api/runs").json()] == [run["id"]]
    assert waits["id"] != run["id"]
    for path, body in [
        ("/api/runs", {"reports": "old"}),
        (f"/api/runs/{run['id']}/answer", {"approved": True}),
        (f"/api/runs/{run['id']}/share", {}),
        ("/api/fetch", {}),
        ("/api/go-back", {}),
    ]:
        assert viewer.post(path, json=body).status_code == 409


def begin_next(desk, browser):
    time.sleep(1.1)  # run numbers are made from the time, in seconds
    return begin(desk, browser)


def test_only_a_proven_fix_is_sent_to_github(desk, browser, tmp_path):
    server = tmp_path / "github.git"
    subprocess.run(["git", "init", "-q", "--bare", str(server)], check=True)
    address = "https://user:secret-token@github.com/asha/shop.git"
    git(desk.code, "remote", "add", "origin", address)
    git(desk.code, "remote", "set-url", "--push", "origin", str(server))
    run = begin(desk, browser)
    path = f"/api/runs/{run['id']}"
    assert browser.post(f"{path}/share", json={}).status_code == 409

    browser.post(f"{path}/answer", json={"approved": True})
    branch = finish(desk, browser, run["id"])["state"]["branch"]
    assert browser.post(f"{path}/share", json={}).status_code == 200
    text = browser.get(path).text
    assert f"https://github.com/asha/shop/compare/main...{branch}?expand=1" in text
    assert "secret-token" not in text
    assert git(server, "branch", "--list").strip() == branch  # and never main
