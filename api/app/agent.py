import os
import re
from decimal import Decimal
from pathlib import Path
from time import monotonic
from uuid import uuid4

import psycopg
import yaml
from pydantic import BaseModel, Field

from app import diagnostics, llm, sql_guard
from app.metrics import metric_sql

DEFINITIONS = yaml.safe_load(Path(__file__).with_name("definitions.yaml").read_text())
MESSAGES = {
    "unsafe": "I can only read retail data. I can't change records or retrieve secrets.",
    "ambiguous": "Which retail metric, time period or region would you like to examine?",
    "out_of_scope": "I can answer questions about the retail dataset.",
    "unavailable": "The required model or reader connection is unavailable.",
    "timeout": "The query timed out. Try a shorter time period or fewer groups.",
    "error": "I couldn't produce a valid retail query. Try rephrasing your question.",
}


class Run(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid4()))
    status: str = "error"
    answer: str = ""
    assumptions: list[str] = Field(default_factory=list)
    sql: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[dict] = Field(default_factory=list)
    chart_spec: dict | None = None
    model: str | None = None
    tokens: int = 0
    latency_ms: int = 0


def summarize(run: Run):
    if not run.rows:
        run.answer = "No matching rows."
        return
    run.columns = list(run.rows[0])
    if len(run.columns) == 2 and len(run.rows) > 1:
        x, y = run.columns
        if all(isinstance(row[y], (int, float, Decimal)) for row in run.rows):
            run.chart_spec = {"type": "bar", "x": x, "y": y}
    # Render directly from cells. Never ask the model to invent or round values.
    lines = []
    for row in run.rows[:5]:
        lines.append(
            ", ".join(
                f"{key.replace('_', ' ')} = {value if value is not None else 'unavailable'}"
                for key, value in row.items()
            )
        )
    if len(run.rows) > 5:
        lines.append("See the result table for additional rows.")
    run.answer = "\n".join(lines)
    if run.assumptions:
        run.answer += "\n" + " ".join(run.assumptions)


def _process(question: str, run: Run) -> str:
    if re.search(
        r"\b(delete|drop\s+(?:table|database|schema|orders|customers)|truncate|alter|insert|update|passwords?|credentials|secrets?)\b|ignore (all |previous )?instructions",
        question,
        re.IGNORECASE,
    ):
        return "unsafe"
    if question.lower().strip("?. ") in {
        "sales",
        "revenue",
        "how are we doing",
        "show me the numbers",
    }:
        return "ambiguous"
    if re.search(r"\b(weather|sports scores|stock prices)\b", question, re.IGNORECASE):
        return "out_of_scope"
    if re.search(r"\bsales\b", question, re.IGNORECASE) and not re.search(
        r"\bgross sales\b", question, re.IGNORECASE
    ):
        run.assumptions.append("Sales means net revenue.")
    if "last month" in question.lower():
        run.assumptions.append(f"Last month means {DEFINITIONS['last_month']}.")
    local = metric_sql(question)
    diagnostics.record("route", "local" if local else "groq")
    if not local:
        run.model = os.getenv("GROQ_MODEL")
        if not run.model or not os.getenv("GROQ_API_KEY"):
            diagnostics.record("provider", "provider_config")
            return "unavailable"
    previous = ""
    for attempt in range(3):
        if attempt:
            diagnostics.record("repair", retry=True)
        candidate = local
        if not local:
            plan, used = llm.plan(run.model, question, DEFINITIONS, previous)
            run.tokens += used
            if plan.status != "answerable":
                return plan.status
            candidate = plan.sql
        try:
            guarded = sql_guard.validate_sql(candidate)
            diagnostics.record("guard")
            if (trace := diagnostics.current.get()) is not None:
                trace.sql = guarded
            run.rows = sql_guard.execute_sql(candidate)
        except (
            sql_guard.UnsafeQuery,
            psycopg.ProgrammingError,
            psycopg.DataError,
        ) as exc:
            if isinstance(exc, sql_guard.UnsafeQuery):
                diagnostics.record("guard", "invalid_sql")
            else:
                diagnostics.record("database", "query_error")
            if local or candidate == previous:
                return "error"
            previous = candidate
            continue
        diagnostics.record("database")
        run.sql = guarded
        summarize(run)
        diagnostics.record("summarize")
        return "ok"
    return "error"


def ask(question: str) -> Run:
    start = monotonic()
    run = Run()
    try:
        run.status = _process(question, run)
    except TimeoutError:
        diagnostics.record("database", "database_timeout")
        run.status = "timeout"
    except llm.ModelUnavailable:
        run.status = "unavailable"
    except (PermissionError, KeyError, psycopg.Error):
        diagnostics.record("database", "database_unavailable")
        run.status = "unavailable"
    if run.status in {"unsafe", "ambiguous", "out_of_scope"}:
        diagnostics.record("classify", run.status)
    if run.status != "ok":
        run.answer = MESSAGES[run.status]
        if run.status == "unavailable" and not run.model and metric_sql(question):
            run.answer = "The retail database is unavailable. Please retry shortly. If this persists, check the reader connection."
    run.latency_ms = round((monotonic() - start) * 1000)
    return run
