import logging
import os
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from threading import Lock
from time import monotonic

import psycopg
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.agent import Run, ask
from app.metrics import metric_sql
from app.sql_guard import execute_sql


def check_reader():
    # Never log raw driver exceptions. They may include connection details.
    try:
        rows = execute_sql(metric_sql("What were sales by region last month?"))
    except KeyError:
        return "missing_url"
    except PermissionError:
        return "wrong_role"
    except TimeoutError:
        return "query_timeout"
    except psycopg.Error as exc:
        for phrase, code in [
            ("password authentication", "authentication"),
            ("no password", "missing_password"),
            ("could not translate", "hostname"),
            ("resolve", "hostname"),
            ("timeout", "connect_timeout"),
            ("does not exist", "missing_object"),
            ("permission denied", "permissions"),
            ("ssl", "tls"),
            ("invalid", "invalid_url"),
            ("missing", "invalid_url"),
        ]:
            if phrase in str(exc).lower():
                return code
        return exc.sqlstate or type(exc).__name__
    return f"regional_rows={len(rows)}"


@asynccontextmanager
async def lifespan(app):
    if os.getenv("RENDER") == "true":
        logging.getLogger("uvicorn.error").info(
            "Retail reader check %s", check_reader()
        )
    yield


app = FastAPI(title="Trustworthy", lifespan=lifespan)


class Health(BaseModel):
    status: str


@app.get("/health")
def health() -> Health:
    return Health(status="ok")


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)


_runs = OrderedDict()
_clients = OrderedDict()
_lock = Lock()


def check_rate(host: str):
    with _lock:
        now = monotonic()
        hits = _clients.setdefault(host, deque())
        _clients.move_to_end(host)
        if len(_clients) > 1024:
            _clients.popitem(last=False)
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= 10:
            raise HTTPException(429, "Too many questions. Try again in a minute.")
        hits.append(now)


@app.post("/ask")
def ask_endpoint(body: Question, request: Request) -> Run:
    check_rate(request.client.host if request.client else "unknown")
    run = ask(body.question)
    with _lock:
        _runs[run.run_id] = run
        if len(_runs) > 50:
            _runs.popitem(last=False)
    return run


@app.get("/runs/{run_id}")
def get_run(run_id: str) -> Run:
    with _lock:
        if run_id not in _runs:
            raise HTTPException(404, "Run not found")
        return _runs[run_id]
