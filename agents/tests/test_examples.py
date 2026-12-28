"""Every planted problem, from the report to the proven fix."""

import json
import re
import sqlite3
import subprocess

import pytest

from app import examples, model, sonar, verify, workflow
from app.apply import git
from app.remediate import query_options
from app.threats import Threats
from app.workflow import answer, open_workflow, start

FRONTEND = f"FROM {examples.OLD_IMAGE} AS final\nUSER 101\n"
LEAK = re.compile(r'^DATABASE_PASSWORD = "(.+)"$', re.MULTILINE)


def fake_scanners(*command, env=None):
    """Answers like the real scanners do, from the files that are really there."""
    volumes = [c.rsplit(":", 1) for c in command if c.endswith((":/work", ":/src:ro"))]
    folders = {}
    for volume, end in volumes:
        if end == "ro":
            volume, end = volume.rsplit(":", 1)
        folders[end] = volume
    work = folders.get("/work")

    def text(name):
        with open(f"{folders['/src']}/{name}") as file:
            return file.read()

    def save(name, report):
        with open(f"{work}/{name}", "w") as file:
            json.dump(report, file)

    line = " ".join(command)
    if "gitleaks" in line:
        name = "backend/app/demo_settings.py"
        leak = {"RuleID": "generic-api-key", "File": f"/src/{name}", "StartLine": 3}
        save("gitleaks.json", [leak] if LEAK.search(text(name)) else [])
    elif "checkov" in line:
        check = {
            "check_id": "CKV_DOCKER_3",
            "check_name": "Ensure that a user for the container has been created",
            "file_path": "/demo-job/Dockerfile",
            "file_line_range": [1, 6],
        }
        bad = [] if "USER 10001" in text("demo-job/Dockerfile") else [check]
        save("checkov.json", {"results": {"failed_checks": bad}})
    elif "bandit" in line:
        found = []
        for rule, name, number, sign in [
            ("B324", "demo_checksum", 8, "md5(content)"),
            ("B608", "demo_search", 8, 'execute(f"'),
        ]:
            code = text(f"backend/app/{name}.py").splitlines()
            if sign in code[number - 1]:
                found.append(
                    {
                        "test_id": rule,
                        "issue_text": "Not safe",
                        "issue_severity": "MEDIUM",
                        "filename": f"/src/backend/app/{name}.py",
                        "line_number": number,
                    }
                )
        save("bandit.json", {"results": found})
    elif " fs " in line:
        hole = {
            "VulnerabilityID": "CVE-2022-40023",
            "PkgName": "Mako",
            "InstalledVersion": "1.2.1",
            "FixedVersion": "1.2.2",
            "Severity": "HIGH",
        }
        if "/work/list" in line:
            name, target = "trivy-after.json", "requirements.txt"
            with open(f"{work}/list/requirements.txt") as file:
                old = "1.2.1" in file.read()
        else:
            name, target, old = "trivy-library.json", "demo-job/requirements.txt", True
        result = {
            "Target": target,
            "Class": "lang-pkgs",
            "Vulnerabilities": [hole] if old else [],
        }
        save(name, {"ArtifactType": "filesystem", "Results": [result]})
    elif examples.OLD_IMAGE in line:
        hole = {"VulnerabilityID": "GHSA-1", "PkgName": "nginx", "Severity": "HIGH"}
        result = {"Target": "alpine", "Class": "os-pkgs", "Vulnerabilities": [hole]}
        save(
            "trivy-old-nginx.json",
            {
                "ArtifactName": examples.OLD_IMAGE,
                "ArtifactType": "container_image",
                "Results": [result],
            },
        )
    return ""


def fake_sonar(code, project):
    """Two mistakes in planted files, and one somewhere else in the project."""
    found = [("python:S1", "main", 1, "")]
    found += [("python:S4830", "demo_connection", 8, "verify=False")]
    found += [("python:S1940", "demo_average", 6, "if not")]
    found += [("typescript:S9011", "ChangePassword", 2, "<button disabled")]
    report = {"project": project, "issues": [], "hotspots": []}
    for rule, name, line, sign in found:
        path = f"backend/app/{name}.py"
        if rule == "typescript:S9011":
            path = f"frontend/src/components/{name}.tsx"
        lines = (code / path).read_text().splitlines()
        if sign and sign not in lines[line - 1]:
            continue
        quality = "SECURITY" if rule == "python:S4830" else "MAINTAINABILITY"
        report["issues"].append(
            {
                "rule": rule,
                "component": f"{project}:{path}",
                "line": line,
                "message": "Change this",
                "impacts": [{"softwareQuality": quality, "severity": "HIGH"}],
            }
        )
    return report


@pytest.fixture
def made(tmp_path, monkeypatch):
    code = tmp_path / "project"
    (code / "backend/app").mkdir(parents=True)
    (code / "backend/app/main.py").write_text("")
    (code / "frontend/src/components").mkdir(parents=True)
    form = "<form>\n  <button disabled={busy} className={blue}>\n"
    (code / "frontend/src/components/ChangePassword.tsx").write_text(form)
    (code / "frontend/Dockerfile").write_text(FRONTEND)
    subprocess.run(["git", "init", "-q", "-b", "main", str(code)], check=True)
    git(code, "config", "user.name", "Asha")
    git(code, "config", "user.email", "asha@example.com")
    git(code, "config", "commit.gpgsign", "false")
    git(code, "add", ".")
    git(code, "commit", "-m", "start")
    monkeypatch.setattr(examples, "BEFORE_FIX", "main")
    monkeypatch.setattr(examples, "docker", fake_scanners)
    monkeypatch.setattr(verify, "docker", fake_scanners)
    monkeypatch.setattr(model, "unload", lambda: None)
    monkeypatch.setattr(sonar, "scan", fake_sonar)
    monkeypatch.setattr(workflow, "load_threats", lambda *_: Threats())
    copy, reports = tmp_path / "copy", tmp_path / "reports"
    found = examples.make(code, copy, reports)
    return tmp_path, found | examples.ask_sonar(copy, reports)


def fake_ai(messages, shape):
    if "option" in shape["properties"]:
        choice = shape["properties"]["option"]["enum"][0]
        said = {"option": choice, "reason": "It solves the cause of the problem."}
    else:
        said = {"problem": "This part is not safe.", "risk": "It can be attacked."}
    return {"message": {"content": json.dumps(said)}}


def test_the_copy_has_every_problem_and_the_project_has_none(made):
    folder, found = made
    assert found.pop("sonar-itsm-examples") == 4
    assert [name[0] for name in sorted(found)] == list("123456789")
    assert set(found.values()) == {1}
    assert git(folder / "project", "status", "--porcelain") == ""
    assert git(folder / "project", "branch", "--show-current") == "main"
    assert not (folder / "project/backend/app/demo_settings.py").exists()


@pytest.mark.parametrize(
    ("name", "file", "line"),
    [
        (
            "1-password-leak",
            "backend/app/demo_settings.py",
            'DATABASE_PASSWORD = os.environ["DATABASE_PASSWORD"]',
        ),
        ("2-unsafe-setting", "demo-job/Dockerfile", "USER 10001"),
        (
            "3-known-hole",
            "frontend/Dockerfile",
            "FROM nginx/nginx-unprivileged:stable-alpine-slim AS final",
        ),
        (
            "4-weak-hash",
            "backend/app/demo_checksum.py",
            "    return hashlib.sha256(content).hexdigest()",
        ),
        (
            "5-sql-injection",
            "backend/app/demo_search.py",
            "    found = database.execute("
            '"SELECT id FROM tickets WHERE title = ?", (title,))',
        ),
        ("6-old-library", "demo-job/requirements.txt", "Mako==1.2.2"),
        (
            "7-unsafe-connection",
            "backend/app/demo_connection.py",
            "    answer = requests.get(address, verify=True, timeout=10)",
        ),
        ("8-code-quality", "backend/app/demo_average.py", "    if tickets != 0:"),
        (
            "9-real-code-quality",
            "frontend/src/components/ChangePassword.tsx",
            '  <button type="submit" disabled={busy} className={blue}>',
        ),
    ],
)
def test_each_problem_is_fixed_and_proven(made, name, file, line):
    folder, _ = made
    copy, data = folder / "copy", folder / "data"
    password = LEAK.search((copy / "backend/app/demo_settings.py").read_text())[1]

    def quiet(agent, state):
        assert password not in json.dumps(state)

    # Only the old image is not really scanned again here.
    parts = {"scan": lambda *_: []} if name == "3-known-hole" else {}
    with open_workflow(data, ask=fake_ai, **parts) as graph:
        run, state = start(graph, folder / "reports" / name, copy, quiet)
        assert state["case"]["file"] == file
        assert (state["case"]["text"], state["explanation"]["by"]) != ("", "")
        state = answer(graph, run, True, "Asha", quiet)
    assert (state["outcome"], state["check"]["gone"]) == ("FIXED", 1)
    assert line in (copy / file).read_text().splitlines()
    if file.endswith(".py"):
        compile((copy / file).read_text(), file, "exec")
    for path in data.rglob("*"):
        assert path.is_dir() or password.encode() not in path.read_bytes()


def test_examples_cannot_be_made_on_top_of_a_fix(made):
    folder, _ = made
    git(folder / "copy", "switch", "-c", "fix/agent-something")
    git(folder / "copy", "commit", "--allow-empty", "-m", "something else")
    with pytest.raises(examples.ApplyError, match="Go back"):
        examples.make(folder / "project", folder / "copy", folder / "reports")


def test_the_sql_fix_really_stops_the_attack(made):
    folder, _ = made
    file = folder / "copy/backend/app/demo_search.py"
    database = sqlite3.connect(":memory:")
    database.execute("CREATE TABLE tickets (id, title)")
    database.execute("INSERT INTO tickets VALUES (1, 'secret')")

    def attack(code):
        place = {}
        exec(compile(code, "demo", "exec"), place)
        return place["find_tickets"](database, "' OR '1'='1")

    before = file.read_text()
    line = before.splitlines()[7].strip()
    (option,) = query_options(line, "It builds a query, for sqlite3")
    assert attack(before) == [(1,)]
    assert attack(before.replace(line, option.new[0])) == []


def test_a_query_that_is_not_simple_is_left_to_a_person():
    why = "for sqlite3"
    for line in [
        """db.execute(f"SELECT {a} FROM b WHERE c = '{d}'")""",
        """db.execute(f"SELECT a FROM b WHERE c = '{d.e}'")""",
        """db.execute(f"SELECT a FROM {b}")""",
    ]:
        assert query_options(line, why) == []
    assert query_options("""db.execute(f"SELECT 1 WHERE a = '{b}'")""", "other") == []
