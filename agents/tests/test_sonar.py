"""SonarQube itself is large, so a small web server answers in its place."""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app import sonar, verify
from app.findings import read_sonar
from app.investigate import in_named_file
from app.threats import Threats
from app.triage import Priority, judge
from app.verify import VerifyError

LEAK = 'DATABASE_PASSWORD = "hunter2"'


class FakeSonar(BaseHTTPRequestHandler):
    password, tasks, status, issues = "admin", 0, "SUCCESS", 1
    projects, profiles, rules, used = [], [], [], {}

    def log_message(self, *_):
        pass

    def reply(self, answer, code=200):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode() if answer is not None else b"")

    def signed_in(self):
        said = self.headers.get("Authorization", "")
        basic = base64.b64encode(f"admin:{FakeSonar.password}".encode()).decode()
        return said in ("Bearer squ_token", f"Basic {basic}")

    def do_POST(self):
        size = int(self.headers["Content-Length"])
        form = parse_qs(self.rfile.read(size).decode())
        if not self.signed_in():
            self.reply({}, 401)
        elif self.path == "/api/users/change_password":
            FakeSonar.password = form["password"][0]
            self.reply(None)
        elif self.path == "/api/projects/create":
            old = form["project"][0] in FakeSonar.projects
            FakeSonar.projects += form["project"]
            self.reply({}, 400 if old else 200)
        elif self.path == "/api/qualityprofiles/copy":
            assert form["fromKey"] == ["usual"]
            FakeSonar.profiles.append({"key": "ours", "name": form["toName"][0]})
            self.reply({"key": "ours"})
        elif self.path == "/api/qualityprofiles/activate_rule":
            FakeSonar.rules.append((form["key"][0], form["rule"][0]))
            self.reply(None)
        elif self.path == "/api/qualityprofiles/add_project":
            assert form["project"][0] in FakeSonar.projects
            FakeSonar.used[form["project"][0]] = form["qualityProfile"][0]
            self.reply(None)
        else:
            self.reply({"token": "squ_token"})

    def do_GET(self):
        address = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(address.query).items()}
        path = address.path.removeprefix("/api/")
        if path == "system/status":
            return self.reply({"status": "UP"})
        if not self.signed_in():
            return self.reply({}, 401)
        if path == "qualityprofiles/search":
            return self.reply({"profiles": FakeSonar.profiles})
        if path == "ce/component":
            if not FakeSonar.tasks:
                return self.reply({}, 404)
            task = {"id": f"T{FakeSonar.tasks}", "status": FakeSonar.status}
            return self.reply({"queue": [], "current": task})
        if path == "issues/search":
            first = (int(query["p"]) - 1) * int(query["ps"])
            issue = {
                "rule": "python:S2068",
                "component": f"{query['components']}:a.py",
                "line": 1,
                "message": "Password",
                "severity": "BLOCKER",
                "type": "VULNERABILITY",
            }
            left = max(0, min(int(query["ps"]), FakeSonar.issues - first))
            return self.reply({"issues": [issue] * left})
        spot = {
            "ruleKey": "python:S4790",
            "component": f"{query['project']}:a.py",
            "line": 1,
            "message": "Weak hash",
            "vulnerabilityProbability": "LOW",
        }
        return self.reply({"hotspots": [spot]})


@pytest.fixture
def server(monkeypatch):
    FakeSonar.password, FakeSonar.tasks = "admin", 0
    FakeSonar.status, FakeSonar.issues = "SUCCESS", 1
    FakeSonar.projects, FakeSonar.rules, FakeSonar.used = [], [], {}
    FakeSonar.profiles = [
        {"key": "other", "name": "Other"},
        {"key": "usual", "name": "Sonar way", "isDefault": True},
    ]
    web = HTTPServer(("127.0.0.1", 0), FakeSonar)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    monkeypatch.setattr(sonar, "SITE", f"http://127.0.0.1:{web.server_port}")
    commands = []

    def docker(*command, env=None):
        commands.append((command, env))
        FakeSonar.tasks += 1
        return ""

    monkeypatch.setattr(verify, "docker", docker)
    yield commands
    web.shutdown()


@pytest.fixture
def code(tmp_path):
    (tmp_path / "code/backend/app").mkdir(parents=True)
    (tmp_path / "code/a.py").write_text(f"{LEAK}\n")
    return tmp_path / "code"


def test_a_scan_gives_mistakes_and_hotspots(server, code, tmp_path):
    report = sonar.scan(code, "demo", tmp_path / "data", pause=0)
    password, hashing = read_sonar(report)
    assert (password.rule, password.severity) == ("python:S2068", "HIGH")
    assert (hashing.target, hashing.kind) == ("a.py", "security")
    (command, env) = server[0]
    assert "-Dsonar.sources=backend/app" in command
    # The token must not be visible in the list of running programs.
    assert "squ_token" not in " ".join(command)
    assert env == {"SONAR_TOKEN": "squ_token"}


def test_the_first_password_is_replaced_only_once(server, code, tmp_path):
    first = sonar.scan(code, "demo", tmp_path / "data", pause=0)
    saved = json.loads((tmp_path / "data/sonar.json").read_text())
    assert FakeSonar.password == saved["password"] != "admin"
    assert sonar.scan(code, "demo", tmp_path / "data", pause=0) == first


def test_our_own_rules_are_made_once_and_used(server, code, tmp_path):
    for _ in range(2):
        sonar.scan(code, "demo", tmp_path / "data", pause=0)
    assert [p["name"] for p in FakeSonar.profiles].count(sonar.PROFILE) == 1
    assert set(FakeSonar.rules) == {("ours", "python:S1940")}
    assert FakeSonar.used == {"demo": sonar.PROFILE}


def test_every_page_is_read(server, code, tmp_path):
    FakeSonar.issues = sonar.PAGE * 2 + 3
    report = sonar.scan(code, "demo", tmp_path / "data", pause=0)
    assert len(report["issues"]) == FakeSonar.issues


def test_a_failed_analysis_is_not_a_clean_one(server, code, tmp_path):
    FakeSonar.status = "FAILED"
    with pytest.raises(VerifyError, match="failed"):
        sonar.scan(code, "demo", tmp_path / "data", pause=0)


def test_another_password_is_explained(server, code, tmp_path):
    FakeSonar.password = "changed by hand"
    with pytest.raises(VerifyError, match="docker volume rm"):
        sonar.scan(code, "demo", tmp_path / "data", pause=0)


def test_a_password_that_sonar_finds_is_never_shown(server, code, tmp_path):
    report = sonar.scan(code, "demo", tmp_path / "data", pause=0)
    cause = in_named_file(read_sonar(report)[0], code)
    assert cause.text == 'DATABASE_PASSWORD = "(hidden)"'


def test_quality_is_never_more_urgent_than_security():
    issue = {
        "rule": "python:S5754",
        "component": "demo:a.py",
        "message": "Name the error",
        "impacts": [{"softwareQuality": "RELIABILITY", "severity": "BLOCKER"}],
    }
    (finding,) = read_sonar({"issues": [issue], "hotspots": []})
    threats = Threats(attacked=set(), chance={}, missing=())
    assert judge(finding, threats)[0] == Priority.LATER
