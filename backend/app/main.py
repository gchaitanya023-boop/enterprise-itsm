import logging

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import audit, auth, departments, incidents, users
from app.database.session import engine

app = FastAPI(title="Enterprise ITSM API", version="0.1.0")
for module in (auth, users, departments, incidents, audit):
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
