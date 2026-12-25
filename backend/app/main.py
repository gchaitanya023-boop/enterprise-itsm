import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import (
    audit,
    auth,
    dashboard,
    departments,
    incidents,
    notifications,
    teams,
    users,
)
from app.core.sla import escalate_overdue
from app.database.session import engine

ESCALATION_SECONDS = 60


async def keep_escalating():
    """Look for overdue incidents every minute, for as long as the API runs."""
    while True:
        try:
            await run_in_threadpool(escalate_overdue, engine)
        except Exception:
            # For example, the database is restarting. Try again next time.
            logging.exception("Could not check for overdue incidents")
        await asyncio.sleep(ESCALATION_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(keep_escalating())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Enterprise ITSM API", version="0.1.0", lifespan=lifespan)
for module in (
    auth,
    users,
    departments,
    teams,
    incidents,
    notifications,
    dashboard,
    audit,
):
    app.include_router(module.router, prefix="/api/v1")


@app.get("/api/v1/health/live")
def live():
    return {"status": "ok"}


@app.get("/api/v1/health/ready")
def ready():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logging.exception("Database check failed")
        raise HTTPException(503, "Database unavailable")
    return {"status": "ok"}
