import hashlib
import logging
import os
import re
import secrets
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from threading import Lock, Thread
from time import monotonic
from typing import Literal

import psycopg
from anyio import from_thread
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app import diagnostics, memory, orchestrator, tracing, workspace
from app.agent import Run
from app.metrics import metric_sql
from app.sql_guard import execute_sql


def check_reader():
    # Never log raw driver exceptions. They may include connection details.
    try:
        rows = execute_sql(metric_sql("What were sales by region last month?"))
        if os.getenv("RENDER") == "true":
            count = execute_sql(metric_sql("How many stores are there?"))
            logging.getLogger("uvicorn.error").info(
                "Retail store count %d", count[0]["store_count"]
            )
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
        logging.getLogger("uvicorn.error").info(
            "Private writer check %s", diagnostics.check_writer()
        )
        # Verify configuration on the deployed worker without spending model quota.
        enabled = memory.approved_delay(
            "Count returns more than 13 days after purchase.",
            os.getenv("ROUTER_FAST_MODEL", "").strip(),
            os.getenv("ROUTER_MEMORY"),
        )
        logging.getLogger("uvicorn.error").info(
            "Return delay selector enabled=%s", enabled
        )
        Thread(target=tracing.verify, daemon=True).start()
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


COOKIE = "retail_browser"


def browser_key(value):
    return hashlib.sha256(value.encode()).hexdigest()


@app.post("/ask")
def ask_endpoint(
    body: Question, request: Request, response: Response, background: BackgroundTasks
) -> Run:
    check_rate(request.client.host if request.client else "unknown")
    browser = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", browser):
        browser = secrets.token_urlsafe(32)
        response.set_cookie(
            COOKIE,
            browser,
            max_age=30 * 86400,
            httponly=True,
            secure=os.getenv("RENDER") == "true" or request.url.scheme == "https",
            samesite="strict",
        )
    owner = browser_key(browser)
    decision = orchestrator.route(body.question)
    if decision is None:
        run, trace = tracing.run_agent(body.question)
    else:
        trace = diagnostics.Trace()
        token = diagnostics.current.set(trace)
        try:
            # Share the API event loop and capacity lock with the legacy endpoint.
            run = from_thread.run(orchestrator.answer, body.question, decision)
        finally:
            diagnostics.current.reset(token)
    if tracing.config():
        background.add_task(tracing.export, run, trace)
    saved = diagnostics.save(run, body.question, owner, trace)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Run-Storage"] = "stored" if saved else "memory"
    with _lock:
        _runs[run.run_id] = (owner, run, monotonic())
        if len(_runs) > 50:
            _runs.popitem(last=False)
    return run


@app.get("/runs/{run_id}")
def get_run(run_id: str, request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    browser = request.cookies.get(COOKIE, "")
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", browser) and re.fullmatch(
        r"[a-f0-9-]{36}", run_id
    ):
        owner = browser_key(browser)
        with _lock:
            cached = _runs.get(run_id)
            if cached and cached[0] == owner and monotonic() - cached[2] < 86400:
                return cached[1]
        summary = diagnostics.summary(run_id, owner)
        if summary:
            return summary
    raise HTTPException(404, "Run not found")


@app.get("/control-room")
def control_room(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    browser = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", browser):
        return []
    try:
        return diagnostics.recent_runs(browser_key(browser))
    except (KeyError, ValueError, psycopg.Error):
        raise HTTPException(503, "Run history is temporarily unavailable.") from None


@app.post("/analysis")
async def analysis_endpoint(
    body: workspace.Analysis, request: Request, response: Response
):
    check_rate(request.client.host if request.client else "unknown")
    response.headers["Cache-Control"] = "private, no-store"
    return await workspace.run(body)


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    run_id: str = Field(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
    helpful: bool
    category: (
        Literal["numbers", "intent", "metric", "incomplete", "refusal", "other"] | None
    ) = None
    comment: str = Field(default="", max_length=400)


@app.post("/feedback")
def feedback(body: Feedback, request: Request, response: Response):
    check_rate("feedback:" + (request.client.host if request.client else "unknown"))
    response.headers["Cache-Control"] = "private, no-store"
    if body.helpful != (body.category is None) or diagnostics.SENSITIVE.search(
        body.comment
    ):
        raise HTTPException(422, "Check the category and remove sensitive details.")
    browser = request.cookies.get(COOKIE, "")
    if re.fullmatch(r"[A-Za-z0-9_-]{43}", browser):
        try:
            with diagnostics.connect() as db:
                saved = db.execute(
                    "SELECT app.submit_feedback(%s,%s,%s,%s,%s) AS saved",
                    (
                        body.run_id,
                        browser_key(browser),
                        body.helpful,
                        body.category,
                        body.comment or None,
                    ),
                ).fetchone()["saved"]
            if saved:
                return {"saved": True}
        except (KeyError, ValueError, psycopg.Error):
            raise HTTPException(503, "Feedback unavailable") from None
    raise HTTPException(404, "Run unavailable or feedback already submitted")
