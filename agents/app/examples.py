"""Makes a copy of the project with one example of every kind of problem.

THE PROBLEMS ARE PLANTED ON PURPOSE. They go on their own branch, in their own folder,
and must never be merged. The scanners that find them are the real ones.
"""

import json
import secrets
from pathlib import Path

from app import sonar
from app.apply import ApplyError, git
from app.verify import CACHE, TRIVY, docker, scan_files

BRANCH = "demo/examples"
BEFORE_FIX = "33620ff"  # the last commit with the old NGINX image
OLD_IMAGE = "nginxinc/nginx-unprivileged:stable-alpine"
NOTE = "Planted on purpose, to show the security agents. Never merge this."

SETTINGS = '''"""{note}"""

DATABASE_PASSWORD = "{password}"
'''
CHECKSUM = '''"""{note}"""

import hashlib


def checksum(content: bytes) -> str:
    """Shows if somebody changed an attachment."""
    return hashlib.md5(content).hexdigest()
'''
SEARCH = '''"""{note}"""

import sqlite3


def find_tickets(database: sqlite3.Connection, title: str) -> list:
    """Finds the tickets with this title."""
    found = database.execute(f"SELECT id FROM tickets WHERE title = '{{title}}'")
    return found.fetchall()
'''
CONNECTION = '''"""{note}"""

import requests


def is_online(address: str) -> bool:
    """Shows if another system answers."""
    answer = requests.get(address, verify=False, timeout=10)
    return answer.ok
'''
AVERAGE = '''"""{note}"""


def average_hours(hours: float, tickets: int) -> float:
    """The average time that it took to solve a ticket."""
    if not tickets == 0:
        return hours / tickets
    return 0.0
'''
JOB = """# {note}
FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt cleanup.py ./
RUN pip install --no-cache-dir -r requirements.txt
HEALTHCHECK NONE
CMD ["python", "cleanup.py"]
"""
FILES = {
    "backend/app/demo_settings.py": SETTINGS,
    "backend/app/demo_checksum.py": CHECKSUM,
    "backend/app/demo_search.py": SEARCH,
    "backend/app/demo_connection.py": CONNECTION,
    "backend/app/demo_average.py": AVERAGE,
    "demo-job/Dockerfile": JOB,
    "demo-job/cleanup.py": '"""{note}"""\n\nprint("Nothing to clean up")\n',
    "demo-job/requirements.txt": "Mako==1.2.1\n",
}
# The name of each example, its scanner, and the only file that it is about.
SCANS = {
    "1-password-leak": ("gitleaks", "backend/app/demo_settings.py"),
    "2-unsafe-setting": ("checkov", "demo-job/Dockerfile"),
    "4-weak-hash": ("bandit", "backend/app/demo_checksum.py"),
    "5-sql-injection": ("bandit", "backend/app/demo_search.py"),
}
SONAR_SCANS = {
    "7-unsafe-connection": "backend/app/demo_connection.py",
    "8-code-quality": "backend/app/demo_average.py",
    # This one is not planted. SonarQube found it in the real application.
    "9-real-code-quality": "frontend/src/components/ChangePassword.tsx",
}


def plant(code: Path, folder: Path) -> None:
    git(code, "worktree", "add", "-b", BRANCH, str(folder), "main")
    # Made here and different every time, so that no password is in this program.
    password = secrets.token_urlsafe(24)
    files = {
        name: text.format(note=NOTE, password=password) for name, text in FILES.items()
    }
    old = git(code, "show", f"{BEFORE_FIX}:frontend/Dockerfile")
    files["frontend/Dockerfile"] = old + "\n"
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    git(folder, "add", "--", *files)
    git(folder, "commit", "--message", f"demo: planted security problems\n\n{NOTE}")


def keep_only(path: Path, scanner: str, file: str) -> None:
    """Leaves the report as the scanner wrote it, but only the part about one file."""
    report = json.loads(path.read_text(encoding="utf-8"))
    if scanner == "gitleaks":
        report = [leak for leak in report if leak["File"].endswith(file)]
    elif scanner == "bandit":
        found = report["results"]
        report["results"] = [i for i in found if i["filename"].endswith(file)]
    else:
        for part in report if isinstance(report, list) else [report]:
            checks = part.get("results", {}).get("failed_checks", [])
            checks[:] = [c for c in checks if c["file_path"].lstrip("/") == file]
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")


def trivy(work: Path, name: str, *what: str) -> int:
    work.mkdir(parents=True, exist_ok=True)
    docker(
        *("run", "--rm", "--volume", f"{CACHE}:/root/.cache/trivy"),
        *("--volume", f"{work.resolve()}:/work", *what, "--quiet"),
        *("--scanners", "vuln", "--ignore-unfixed", "--severity", "HIGH,CRITICAL"),
        *("--format", "json", "--output", f"/work/{name}.json"),
    )
    report = json.loads((work / f"{name}.json").read_text(encoding="utf-8"))
    holes = [r.get("Vulnerabilities") or [] for r in report.get("Results") or []]
    return sum(len(part) for part in holes)


def scan(folder: Path, reports: Path) -> dict[str, int]:
    """Runs the real scanners. Each example gets its own folder with a report."""
    found = {}
    for name, (scanner, file) in SCANS.items():
        findings = scan_files(scanner, folder, reports / name)
        found[name] = sum(finding.target == file for finding in findings)
        keep_only(reports / name / f"{scanner}.json", scanner, file)
    print("Scanning the old NGINX image with Trivy...", flush=True)
    work = reports / "3-known-hole"
    found[work.name] = trivy(work, "trivy-old-nginx", TRIVY, "image", OLD_IMAGE)
    print("Scanning the old library with Trivy...", flush=True)
    work = reports / "6-old-library"
    code = ("--volume", f"{(folder / 'demo-job').resolve()}:/src/demo-job:ro")
    found[work.name] = trivy(work, "trivy-library", *code, TRIVY, "fs", "/src")
    return dict(sorted(found.items()))


def check_untouched(folder: Path) -> None:
    moved = git(folder, "rev-parse", "HEAD") != git(folder, "rev-parse", BRANCH)
    if moved or git(folder, "status", "--porcelain"):
        raise ApplyError("Go back to before the fix on the page first")


def make(code: Path, folder: Path, reports: Path) -> dict[str, int]:
    if folder.exists():
        check_untouched(folder)
        if not all((folder / name).is_file() for name in FILES):
            raise ApplyError("These are older examples. Choose a new folder name")
    else:
        plant(code, folder)
    return scan(folder, reports)


def ask_sonar(folder: Path, reports: Path) -> dict[str, int]:
    """Lets SonarQube read the code. All it found goes in one folder of reports, and
    the planted examples also get a folder each."""
    project = sonar.project_of(folder)
    planted = project == "itsm-examples"
    if planted:
        check_untouched(folder)
    report = sonar.scan(folder, project)
    lists = ("issues", "hotspots")
    sonar.save(report, reports / f"sonar-{project}")
    found = {f"sonar-{project}": sum(len(report[name]) for name in lists)}
    for name, file in SONAR_SCANS.items() if planted else ():
        part = {
            key: [i for i in report[key] if i["component"].endswith(f":{file}")]
            for key in lists
        }
        sonar.save(report | part, reports / name)
        found[name] = sum(len(issues) for issues in part.values())
    return found
