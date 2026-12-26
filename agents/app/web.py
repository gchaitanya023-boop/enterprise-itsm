"""The web page for the agents: start a run, follow it, and approve or reject the fix.

It works for this computer only. The browser can pick from a list, but it can never
send a file name or a command.
"""

import json
import re
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.request import urlopen

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.apply import ApplyError, check_ready, git
from app.fetch import fetch
from app.findings import ReportError
from app.share import share
from app.verify import VerifyError, docker_ready
from app.workflow import AGENTS, answer, new_run, open_workflow, start

STATIC = Path(__file__).resolve().parent / "static"
OLLAMA = "http://127.0.0.1:11434/api/version"
POLICY = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"


class Busy(Exception):
    """The request cannot be done right now."""


def ollama_ready() -> bool:
    try:
        with urlopen(OLLAMA, timeout=2):
            return True
    except OSError:
        return False


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Desk:
    """Knows all runs. Works on one at a time, because the AI needs the memory."""

    saved_only = False

    def __init__(self, code: Path, reports: Path, data: Path, **parts):
        self.code, self.reports, self.data, self.parts = code, reports, data, parts
        self.lock = threading.RLock()
        self.worker: threading.Thread | None = None
        self.runs: dict[str, dict] = {}
        self.folder = data / "runs"
        self.folder.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.folder.glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["status"] == "running":  # the program was closed halfway
                record["status"] = "stopped"
            self.runs[record["id"]] = record

    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def save(self, run: str, **news: object) -> None:
        with self.lock:
            record = self.runs[run]
            record.update(news, updated=now())
            text = json.dumps(record, indent=1)
            (self.folder / f"{run}.json").write_text(text, encoding="utf-8")

    def follow(self, run: str) -> Callable[[str, dict], None]:
        def on_step(agent: str, state: dict) -> None:
            following = AGENTS[AGENTS.index(agent) + 1 :]
            ended = state.get("outcome") or not following
            # The page does not need to know where the folders are.
            shown = {k: v for k, v in state.items() if k not in ("reports", "code")}
            self.save(run, state=shown, agent=None if ended else following[0])

        return on_step

    def work(self, run: str, job: Callable) -> None:
        def do() -> None:
            try:
                with open_workflow(self.data, **self.parts) as graph:
                    state = job(graph, self.follow(run))
                status = "done" if state.get("outcome") else "waiting"
                self.save(run, status=status)
            except Exception as problem:  # show it on the page, whatever it is
                self.save(run, status="stopped", problem=str(problem))

        self.worker = threading.Thread(target=do, daemon=True)
        self.worker.start()

    def names(self) -> list[str]:
        if not self.reports.is_dir():
            return []
        return sorted(p.name for p in self.reports.iterdir() if any(p.glob("*.json")))

    def start(self, name: str) -> str:
        with self.lock:
            if self.busy():
                raise Busy("The agents are still working on another run")
            if name not in self.names():
                raise Busy("There are no such reports")
            run = new_run()
            if run in self.runs:
                raise Busy("Wait a second, and try again")
            self.runs[run] = {"id": run, "reports": name, "started": now()}
            self.save(run, status="running", agent=AGENTS[0], state={})
            folder = self.reports / name
            self.work(run, lambda g, step: start(g, folder, self.code, step, run)[1])
            return run

    def answer(self, run: str, approved: bool) -> None:
        with self.lock:
            if self.busy():
                raise Busy("The agents are still working on another run")
            if self.runs[run]["status"] != "waiting":
                raise Busy("This run is not waiting for an answer")
            if approved and not docker_ready():
                raise Busy("Open Docker Desktop first. Without it, no fix is proven")
            person = git(self.code, "config", "user.name")
            self.save(run, status="running", agent="apply" if approved else "approve")
            self.work(run, lambda g, step: answer(g, run, approved, person, step))

    def place(self) -> dict:
        """Which code the agents look at right now."""
        try:
            branch = git(self.code, "branch", "--show-current")
            commit = git(self.code, "log", "-1", "--format=%h %s")
        except ApplyError as problem:
            return {"problem": str(problem), "fixed": False}
        fixed = branch.startswith("fix/agent-")
        return {"branch": branch, "commit": commit, "fixed": fixed}

    def go_back(self) -> None:
        """Back to the code from before an agent's fix. The fix stays on its branch."""
        with self.lock:
            if self.busy():
                raise Busy("The agents are still working on another run")
            if not self.place()["fixed"]:
                raise Busy("The code is not on a branch with a fix by the agents")
            check_ready(self.code)
            git(self.code, "switch", "--detach", "HEAD~1")

    def fetch(self) -> str:
        if self.busy():
            raise Busy("The agents are still working on another run")
        return fetch(self.reports)

    def share(self, run: str) -> None:
        state = self.runs[run]["state"]
        if state.get("outcome") != "FIXED":
            raise Busy("Only a fix that was approved and proven can be sent")
        self.save(run, share=share(self.code, state["branch"]))


class SavedDesk(Desk):
    """Only shows runs that were saved before. It can never start or change one."""

    saved_only = True

    def __init__(self, folder: Path):
        self.lock = threading.RLock()
        self.worker = None
        self.runs = {}
        for path in sorted(folder.glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            self.runs[record["id"]] = record

    def refuse(self, *_: object) -> None:
        raise Busy("This page only shows saved results")

    start = answer = go_back = fetch = share = refuse


def keep(data: Path, folder: Path) -> list[str]:
    """Copies the newest run of each outcome, to show them on another computer."""
    newest = {}
    for path in sorted((data / "runs").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["status"] == "done":
            newest[record["state"]["outcome"]] = (path.name, record)
    if newest:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.json"):
            old.unlink()
    for name, record in newest.values():
        text = json.dumps(record, indent=1)
        (folder / name).write_text(text + "\n", encoding="utf-8")
    return [f"{outcome}: {name}" for outcome, (name, _) in newest.items()]


class NewRun(BaseModel):
    reports: str


class Answer(BaseModel):
    approved: bool


def from_our_page(x_agents: Annotated[str | None, Header()] = None) -> None:
    # Another website cannot send this header, so it cannot press our buttons.
    if x_agents != "page":
        raise HTTPException(403, "Use the buttons on the page")


def create_app(desk: Desk) -> FastAPI:
    app = FastAPI(title="Security agents")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    ours = [Depends(from_our_page)]
    seen: dict[str, object] = {"at": float("-inf")}

    def programs() -> dict:
        # The page asks often, and starting the docker command each time is slow.
        if time.monotonic() - seen["at"] > 5:
            seen.update(ai=ollama_ready(), docker=docker_ready(), at=time.monotonic())
        return {"ai": seen["ai"], "docker": seen["docker"]}

    def known(run: str) -> dict:
        if not re.fullmatch(r"[\d-]+", run) or run not in desk.runs:
            raise HTTPException(404, "There is no such run")
        return desk.runs[run]

    def attempt(action: Callable):
        try:
            return action()
        except (Busy, ApplyError, VerifyError, ReportError) as problem:
            raise HTTPException(409, str(problem)) from problem

    @app.get("/", include_in_schema=False)
    def page():
        headers = {"Content-Security-Policy": POLICY, "Cache-Control": "no-cache"}
        return FileResponse(STATIC / "index.html", headers=headers)

    @app.get("/api/status")
    def status():
        if desk.saved_only:
            return {"saved_only": True, "busy": False}
        return {
            "saved_only": False,
            **programs(),
            "code": desk.place(),
            "reports": desk.names(),
            "busy": desk.busy(),
        }

    @app.get("/api/runs")
    def runs():
        with desk.lock:
            newest_first = sorted(desk.runs.values(), key=lambda r: r["started"])[::-1]
            return [
                {
                    "id": record["id"],
                    "reports": record["reports"],
                    "started": record["started"],
                    "status": record["status"],
                    "outcome": record["state"].get("outcome"),
                }
                for record in newest_first
            ]

    @app.get("/api/runs/{run}")
    def one_run(run: str):
        with desk.lock:
            return dict(known(run))

    @app.post("/api/runs", status_code=201, dependencies=ours)
    def new(body: NewRun):
        return {"id": attempt(lambda: desk.start(body.reports))}

    @app.post("/api/runs/{run}/answer", dependencies=ours)
    def give_answer(run: str, body: Answer):
        known(run)
        attempt(lambda: desk.answer(run, body.approved))
        return {"ok": True}

    @app.post("/api/runs/{run}/share", dependencies=ours)
    def send(run: str):
        known(run)
        attempt(lambda: desk.share(run))
        return {"ok": True}

    @app.post("/api/fetch", dependencies=ours)
    def get_reports():
        return {"build": attempt(desk.fetch)}

    @app.post("/api/go-back", dependencies=ours)
    def go_back():
        attempt(desk.go_back)
        return {"ok": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
