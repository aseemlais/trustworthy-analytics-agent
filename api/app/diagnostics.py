"""Private, bounded diagnostics. Never persist answers, rows or exception text."""

import logging
import os
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import monotonic, time_ns
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

logger = logging.getLogger(__name__)
SENSITIVE = re.compile(
    r"://|@|\b(?:passwords?|passwd|credentials?|secrets?|tokens?|bearer|authorization|api[ _-]?key)\b|gsk_|sk-|[a-z0-9_-]{32,}|\x00",
    re.IGNORECASE,
)


@dataclass
class Trace:
    steps: list = field(default_factory=list)
    retries: int = 0
    started_ns: int = field(default_factory=time_ns)
    start: float = field(default_factory=monotonic)
    sql: str | None = None

    def record(self, stage, outcome="ok"):
        now = monotonic()
        self.steps.append((stage, round((now - self.start) * 1000), outcome))
        self.start = now


current: ContextVar[Trace | None] = ContextVar("trace", default=None)


def record(stage, outcome="ok", *, retry=False):
    trace = current.get()
    if trace is not None:
        trace.record(stage, outcome)
        trace.retries += int(retry)


def connect():
    url = os.environ["APP_DATABASE_URL"].strip().strip("\"'")
    params = psycopg.conninfo.conninfo_to_dict(url)
    if params.get("user") != "app_writer":
        raise ValueError("Expected app_writer")
    db = psycopg.connect(
        url,
        connect_timeout=6,
        row_factory=dict_row,
    )
    try:
        # Neon proxies may reject PostgreSQL startup options.
        db.execute("SET LOCAL statement_timeout = '3s'")
        return db
    except psycopg.Error:
        db.close()
        raise


def save(run, question, browser_hash, trace):
    if not os.getenv("APP_DATABASE_URL"):
        return False
    sql = run.sql or trace.sql
    if (
        run.status == "unsafe"
        or SENSITIVE.search(question)
        or SENSITIVE.search(sql or "")
    ):
        question, sql = "[redacted]", None
    error = None
    if run.status in {"error", "timeout", "unavailable"}:
        error = next(
            (outcome for _, _, outcome in reversed(trace.steps) if outcome != "ok"),
            run.status,
        )
    try:
        with connect() as db:
            db.execute("SELECT app.expire_runs()")
            db.execute(
                """INSERT INTO app.runs
                (run_id,browser_hash,question,sql_text,status,model,tokens,latency_ms,retries,error_code)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    run.run_id,
                    browser_hash,
                    question,
                    sql,
                    run.status,
                    run.model,
                    run.tokens,
                    run.latency_ms,
                    trace.retries,
                    error,
                ),
            )
            with db.cursor() as cur:
                cur.executemany(
                    "INSERT INTO app.steps (run_id,position,stage,latency_ms,outcome) VALUES (%s,%s,%s,%s,%s)",
                    [(run.run_id, i, *step) for i, step in enumerate(trace.steps, 1)],
                )
        return True
    except (ValueError, psycopg.Error):
        logger.warning("Private diagnostics write failed for %s", run.run_id)
        return False


def summary(run_id, browser_hash):
    if os.getenv("APP_DATABASE_URL"):
        try:
            with connect() as db:
                return db.execute(
                    "SELECT run_id,status,model,tokens,latency_ms FROM app.summary(%s,%s)",
                    (UUID(run_id), browser_hash),
                ).fetchone()
        except (ValueError, psycopg.Error):
            logger.warning("Private summary unavailable")
    return None


def check_writer():
    """Check the full write and lookup path without adding a fake user run."""
    import secrets
    from uuid import uuid4

    if not os.getenv("APP_DATABASE_URL"):
        return "missing_url"
    try:
        with connect() as db:
            db.execute("SELECT app.expire_runs()")
            with db.transaction(force_rollback=True):
                key = secrets.token_hex(32)
                uid = uuid4()
                db.execute(
                    """INSERT INTO app.runs
                (run_id,browser_hash,question,status,tokens,latency_ms,retries)
                VALUES (%s,%s,'startup','probe',0,0,0)""",
                    (uid, key),
                )
                db.execute(
                    "INSERT INTO app.steps VALUES (%s,1,'startup',0,'ok')", (uid,)
                )
                if db.execute(
                    "SELECT status FROM app.summary(%s,%s)", (uid, key)
                ).fetchone() != {"status": "probe"}:
                    return "lookup_failed"
        return "ok"
    except (ValueError, psycopg.Error) as exc:
        for needle, code in (
            ("password", "authentication"),
            ("authentication", "authentication"),
            ("timeout", "timeout"),
            ("channel binding", "binding"),
            ("ssl", "tls"),
            ("resolve", "hostname"),
            ("translate", "hostname"),
            ("permission denied", "permissions"),
            ("endpoint", "endpoint"),
            ("unsupported", "unsupported"),
        ):
            if needle in str(exc).lower():
                return code
        return getattr(exc, "sqlstate", None) or type(exc).__name__


def recent_runs(browser_hash):
    """Only the cookie digest derived on the server can select a browser's runs."""
    with connect() as db:
        return db.execute(
            """SELECT run_id, created_at, question, status, model, tokens,
                      latency_ms, retries, error_code, steps
               FROM app.recent_runs(%s)""",
            (browser_hash,),
        ).fetchall()
