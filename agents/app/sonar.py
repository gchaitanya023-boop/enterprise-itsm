"""Runs SonarQube on this computer, and brings what it finds to the agents.

SonarQube checks our own code for mistakes and for quality. It is large, so it runs only
when it is needed. It listens on this computer only, on http://localhost:9000.
"""

import base64
import json
import secrets
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

IMAGE = "sonarqube:26.12.0.136340-community"
SCANNER = "sonarsource/sonar-scanner-cli:12.2.0.4256_8.1.0"
NAME = "itsm-sonarqube"
SITE = "http://127.0.0.1:9000"
DATA = Path(__file__).resolve().parent.parent / "data"
FOLDERS = ["backend/app", "frontend/src", "agents/app", "demo-job"]
RESET = f"docker rm -f {NAME}, and then: docker volume rm {NAME}"
PROFILE = "ITSM rules"  # the rules of SonarQube itself, and these:
EXTRA_RULES = ["python:S1940"]
PAGE = 500  # the most that SonarQube gives at once


def stop_with(text: str, problem: Exception | None = None):
    from app.verify import VerifyError

    raise VerifyError(text) from problem


def run_docker(*command: str, **more) -> str:
    from app import verify  # looked up late, because verify uses this file too

    return verify.docker(*command, **more)


def call(path: str, sign_in: str, form: dict | None = None) -> dict:
    """One question to SonarQube. With a form, it changes something."""
    body = urlencode(form).encode() if form is not None else None
    request = Request(f"{SITE}/api/{path}", data=body)
    request.add_header("Authorization", sign_in)
    with urlopen(request, timeout=60) as answer:
        text = answer.read()
    return json.loads(text) if text else {}


def is_up() -> bool:
    try:
        with urlopen(f"{SITE}/api/system/status", timeout=5) as answer:
            return json.load(answer).get("status") == "UP"
    except (OSError, ValueError):
        return False


def start(patience: int = 600, pause: float = 5) -> None:
    if is_up():
        return
    names = run_docker("ps", "--all", "--format", "{{.Names}}").split()
    if NAME in names:
        run_docker("start", NAME)
    else:
        print("Downloading and starting SonarQube (about 1.5 GB)...", flush=True)
        run_docker(
            *("run", "--detach", "--name", NAME, "--memory", "3g"),
            *("--publish", "127.0.0.1:9000:9000"),
            *("--volume", f"{NAME}:/opt/sonarqube/data"),
            *("--env", "SONAR_ES_BOOTSTRAP_CHECKS_DISABLE=true", IMAGE),
        )
    print("Waiting until SonarQube is ready. This takes some minutes...", flush=True)
    end = time.monotonic() + patience
    while not is_up():
        if NAME not in run_docker("ps", "--format", "{{.Names}}").split():
            stop_with("SonarQube stopped. It needs about 3 GB of free memory")
        if time.monotonic() > end:
            stop_with("SonarQube is not ready yet. Wait a little, and try again")
        time.sleep(pause)


def stop() -> None:
    run_docker("stop", NAME)


def account(data: Path) -> dict:
    """Replaces the well-known first password, and keeps a token for the agents."""
    file = data / "sonar.json"
    if file.is_file():
        return json.loads(file.read_text(encoding="utf-8"))
    first = "Basic " + base64.b64encode(b"admin:admin").decode()
    password = f"Aa1!{secrets.token_hex(8)}"
    change = {"login": "admin", "previousPassword": "admin", "password": password}
    try:
        call("users/change_password", first, change)
        own = "Basic " + base64.b64encode(f"admin:{password}".encode()).decode()
        token = call("user_tokens/generate", own, {"name": "agents"})["token"]
    except HTTPError as problem:
        stop_with(f"SonarQube refused the sign-in. Start again: {RESET}", problem)
    data.mkdir(parents=True, exist_ok=True)
    saved = {"user": "admin", "password": password, "token": token}
    file.write_text(json.dumps(saved), encoding="utf-8")
    return saved


def use_our_rules(project: str, sign_in: str) -> None:
    """SonarQube does not use all of its rules. This adds the ones that we want too."""
    try:
        call("projects/create", sign_in, {"project": project, "name": project})
    except HTTPError as problem:
        if problem.code != 400:  # 400: it is there already
            raise
    known = call("qualityprofiles/search?language=py", sign_in)["profiles"]
    key = next((p["key"] for p in known if p["name"] == PROFILE), None)
    if key is None:
        usual = next(p["key"] for p in known if p.get("isDefault"))
        copy = {"fromKey": usual, "toName": PROFILE}
        key = call("qualityprofiles/copy", sign_in, copy)["key"]
    for rule in EXTRA_RULES:
        call("qualityprofiles/activate_rule", sign_in, {"key": key, "rule": rule})
    place = {"language": "py", "project": project, "qualityProfile": PROFILE}
    call("qualityprofiles/add_project", sign_in, place)


def last_task(project: str, sign_in: str) -> tuple[bool, dict]:
    """Whether SonarQube is still busy, and the last analysis that it finished."""
    try:
        state = call(f"ce/component?{urlencode({'component': project})}", sign_in)
    except HTTPError as problem:
        if problem.code == 404:  # the first time, there is no project yet
            return False, {}
        raise
    return bool(state.get("queue")), state.get("current") or {}


def pages(path: str, name: str, query: dict, sign_in: str) -> list[dict]:
    found: list[dict] = []
    while True:
        number = len(found) // PAGE + 1
        part = call(f"{path}?{urlencode(query | {'ps': PAGE, 'p': number})}", sign_in)
        found += part[name]
        if len(part[name]) < PAGE or len(found) >= 10_000:
            return found


def scan(code: Path, project: str, data: Path = DATA, pause: float = 3) -> dict:
    """Analyses the code, waits for the result, and gives everything it found."""
    try:
        start()
        mine = account(data)
        sign_in = f"Bearer {mine['token']}"
        use_our_rules(project, sign_in)
        before = last_task(project, sign_in)[1].get("id")
        folders = ",".join(name for name in FOLDERS if (code / name).is_dir())
        print("SonarQube is reading the code...", flush=True)
        run_docker(
            *("run", "--rm", "--network", f"container:{NAME}"),
            *("--volume", f"{code.resolve()}:/usr/src:ro"),
            *("--env", "SONAR_HOST_URL=http://localhost:9000"),
            # Only the name is on the command line. The value goes along unseen.
            *("--env", "SONAR_TOKEN", SCANNER),
            f"-Dsonar.projectKey={project}",
            f"-Dsonar.sources={folders}",
            "-Dsonar.exclusions=**/*.test.*,**/testing.tsx",
            "-Dsonar.python.version=3.13",
            "-Dsonar.scm.disabled=true",
            "-Dsonar.working.directory=/tmp/scannerwork",
            env={"SONAR_TOKEN": mine["token"]},
        )
        end = time.monotonic() + 600
        while True:
            busy, task = last_task(project, sign_in)
            if not busy and task.get("id") not in (None, before):
                break
            if time.monotonic() > end:
                stop_with("SonarQube did not finish the analysis in time")
            time.sleep(pause)
        if task.get("status") != "SUCCESS":
            stop_with(f"The analysis failed: {task.get('errorMessage', 'no reason')}")
        issues = {"components": project, "issueStatuses": "OPEN,CONFIRMED"}
        spots = {"project": project, "status": "TO_REVIEW"}
        return {
            "project": project,
            "issues": pages("issues/search", "issues", issues, sign_in),
            "hotspots": pages("hotspots/search", "hotspots", spots, sign_in),
        }
    except (OSError, ValueError, KeyError, StopIteration) as problem:
        stop_with(f"SonarQube did not answer as expected: {problem!r}", problem)


def project_of(code: Path) -> str:
    """The examples get their own project, so they never mix with the real app."""
    planted = (code / "backend/app/demo_settings.py").is_file()
    return "itsm-examples" if planted else "enterprise-itsm"


def save(report: dict, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=1)
    (folder / "sonar.json").write_text(text, encoding="utf-8")
