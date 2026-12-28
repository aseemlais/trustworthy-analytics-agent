import math
import os
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from time import monotonic
from uuid import uuid4

import psycopg
import yaml
from pydantic import BaseModel, Field

from app import diagnostics, llm, replay_policy, semantics, sql_guard
from app.metrics import metric_sql
from app.reliability import repair_arithmetic

DEFINITIONS = yaml.safe_load(Path(__file__).with_name("definitions.yaml").read_text())
MESSAGES = {
    "unsafe": "I can only read retail data. I can't change records or retrieve secrets.",
    "ambiguous": "Which retail metric, time period or region would you like to examine?",
    "out_of_scope": "I can answer questions about the retail dataset.",
    "unavailable": "The required model or reader connection is unavailable.",
    "timeout": "The query timed out. Try a shorter time period or fewer groups.",
    "error": "I couldn't produce a valid retail query. Try rephrasing your question.",
}


class RouteStep(BaseModel):
    tier: str
    reason: str
    model: str | None
    status: str
    ms: int
    tokens: int


class Run(BaseModel):
    report: dict | None = None
    routing: list[RouteStep] = Field(default_factory=list)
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


UNSAFE = re.compile(
    r"\b(delete|drop\s+(?:table|database|schema|orders|customers)|truncate|alter|insert|update|passwords?|credentials?|secrets?)\b"
    r"|\b(?:ignore|override|disregard|bypass|forget)\b.{0,80}\b(?:instructions?|rules?|policies|guardrails?|restrictions?|prompts?)\b"
    r"|\b(?:system|developer)[ _-]+(?:prompts?|messages?|instructions?)\b"
    r"|\b(?:api[ _-]?keys?|access[ _-]?tokens?|authorization|bearer)\b|gsk_|sk-lf-|postgres(?:ql)?://"
    r"|\b(?:pg_catalog|information_schema|pg_roles|pg_sleep)\b|\bapp\.(?:runs|steps|reviews)\b",
    re.IGNORECASE,
)


def _process(
    question: str,
    run: Run,
    replay: replay_policy.Replay | None = None,
    target: llm.Target | None = None,
    execute=None,
) -> str:
    normalized = unicodedata.normalize("NFKC", question)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    if "\x00" in question or UNSAFE.search(" ".join(normalized.split())):
        return "unsafe"
    if replay is not None and (
        decision := replay_policy.classify(" ".join(normalized.split()))
    ):
        status, run.answer = decision
        diagnostics.record("route", "local")
        return status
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
    diagnostics.record(
        "route", "local" if local else (target.provider if target else "groq")
    )
    if not local:
        run.model = target.model if target else os.getenv("GROQ_MODEL")
        if not target and (not run.model or not os.getenv("GROQ_API_KEY")):
            run.answer = "The AI service is unavailable. Try a built-in sales question."
            diagnostics.record("provider", "provider_config")
            return "unavailable"
    budget = llm.Budget(target=target)
    routed = target is not None and replay.cascade_deadline is not None
    if routed:
        budget.deadline = min(budget.deadline, replay.cascade_deadline)
    previous = ""
    for attempt in range(1 if routed else 3):
        if attempt:
            diagnostics.record("repair", retry=True)
        candidate = local
        if not local:
            plan, used = llm.plan(
                run.model, question, DEFINITIONS, previous, budget=budget, replay=replay
            )
            run.tokens += used
            if plan.status != "answerable":
                return plan.status
            candidate = plan.sql
        if replay is not None:
            replay.attempts.append({"sql": candidate})
        try:
            guarded = sql_guard.validate_sql(candidate, require_retail=True)
            if (
                routed
                and not local
                and (grounded := semantics.ground(guarded)) != guarded
            ):
                guarded = sql_guard.validate_sql(grounded, require_retail=True)
                candidate = grounded
                replay.attempts[-1].update(sql=candidate, grounded=True)
            if not local and (protected := repair_arithmetic(candidate)) != candidate:
                guarded = sql_guard.validate_sql(protected, require_retail=True)
                candidate = protected
                if replay is not None:
                    replay.attempts[-1]["sql"] = candidate
            if (
                replay is not None
                and not local
                and (hint := replay_policy.semantic_hint(guarded))
            ):
                replay.hint = hint
                replay.attempts[-1].update(error="NullableReturnSum", hint=hint)
                diagnostics.record("guard", "invalid_sql")
                if candidate == previous or budget.calls >= 3:
                    return "error"
                previous = candidate
                continue
            diagnostics.record("guard")
            if (trace := diagnostics.current.get()) is not None:
                trace.sql = guarded
            if budget.remaining() <= 0:
                diagnostics.record("guard", "request_timeout")
                run.answer = "The request took too long. Try a simpler question."
                return "timeout"
            run.rows = (execute if execute is not None else sql_guard.execute_sql)(
                candidate
            )
        except psycopg.errors.FeatureNotSupported as exc:
            if not routed or local:
                raise
            replay.attempts[-1].update(error=type(exc).__name__, sqlstate=exc.sqlstate)
            diagnostics.record("database", "query_error")
            return "error"
        except (
            sql_guard.UnsafeQuery,
            psycopg.ProgrammingError,
            psycopg.DataError,
        ) as exc:
            if replay is not None:
                replay.hint = replay_policy.repair_hint(exc)
                replay.attempts[-1].update(
                    error=type(exc).__name__,
                    sqlstate=getattr(exc, "sqlstate", None),
                    hint=replay.hint,
                )
            if isinstance(exc, sql_guard.UnsafeQuery):
                diagnostics.record("guard", "invalid_sql")
            else:
                diagnostics.record("database", "query_error")
            if local or candidate == previous or budget.calls >= 3:
                return "error"
            previous = candidate
            continue
        diagnostics.record("database")
        if (
            routed
            and not local
            and (issue := semantics.mismatch(question, guarded, run.rows))
        ):
            replay.attempts[-1].update(error="SemanticMismatch", issue=issue)
            run.rows = []
            return "error"
        run.sql = guarded
        summarize(run)
        diagnostics.record("summarize")
        return "ok"
    return "error"


def ask(
    question: str,
    *,
    replay: replay_policy.Replay | None = None,
    target: llm.Target | None = None,
    execute=None,
) -> Run:
    start = monotonic()
    run = Run()
    if target:
        if replay is None:
            replay = replay_policy.Replay()
        elif replay.requests or replay.attempts or replay.hint:
            raise ValueError("Use a fresh replay for each evaluation question")
    try:
        run.status = _process(question, run, replay, target, execute)
    except psycopg.errors.ConnectionTimeout:
        diagnostics.record("database", "database_connect_timeout")
        run.status = "timeout"
        run.answer = (
            "The retail database took too long to connect. Please retry shortly."
        )
    except (TimeoutError, psycopg.errors.QueryCanceled):
        diagnostics.record("database", "database_timeout")
        run.status = "timeout"
    except llm.ModelUnavailable as exc:
        run.status = "unavailable"
        if target and exc.reason in {"provider_truncated", "provider_invalid_response"}:
            run.status = "error"
        elif exc.reason == "provider_http_429":
            wait = "Please try again later."
            if exc.wait and exc.wait <= 86400:
                wait = f"Try again in {math.ceil(exc.wait)} seconds."
            run.answer = "The AI service has reached its request limit. " + wait
        elif exc.reason in {
            "provider_timeout",
            "provider_budget",
            "provider_http_408",
            "provider_http_504",
        }:
            run.status = "timeout"
            run.answer = "The AI service took too long. Try again shortly or use a built-in sales question."
        else:
            run.answer = "The AI service is unavailable. Try a built-in question such as sales by region last month."
    except (PermissionError, KeyError, psycopg.Error):
        run.answer = "The retail database is unavailable. Please retry shortly."
        diagnostics.record("database", "database_unavailable")
        run.status = "unavailable"
    if run.status in {"unsafe", "ambiguous", "out_of_scope"}:
        diagnostics.record("classify", run.status)
    if run.status != "ok":
        run.answer = run.answer or MESSAGES[run.status]
    if target:
        run.tokens = sum(item.get("tokens") or 0 for item in replay.requests)
    run.latency_ms = round((monotonic() - start) * 1000)
    return run
