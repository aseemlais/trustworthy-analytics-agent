"""Send only allowlisted operational metadata to Langfuse via OTLP/HTTP."""

import logging
import os
import re
import secrets
import time
from uuid import UUID

import httpx
from google.protobuf.message import DecodeError
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)
from opentelemetry.proto.trace.v1.trace_pb2 import Span, Status

from app import diagnostics
from app.agent import Run
from app.live import ask

logger = logging.getLogger("uvicorn.error")
HOSTS = {"https://cloud.langfuse.com", "https://us.cloud.langfuse.com"}
STAGES = {
    "Return delay example",
    "combined",
    "single",
    "dag",
    "sequential",
    "regional",
    "investigate",
    "route",
    "classify",
    "provider",
    "repair",
    "backoff",
    "guard",
    "database",
    "summarize",
}
NORMAL = {
    "gemini",
    "ok",
    "local",
    "groq",
    "cache_hit",
    "ambiguous",
    "unsafe",
    "out_of_scope",
}
ERRORS = {
    "provider_config",
    "provider_timeout",
    "provider_budget",
    "request_timeout",
    "provider_network",
    "provider_format",
    "invalid_sql",
    "query_error",
    "database_timeout",
    "database_connect_timeout",
    "database_unavailable",
    "unavailable",
    "error",
    "timeout",
}


def setting(name):
    value = os.getenv(name, "").strip()
    value = value.removeprefix(name + "=").strip()
    if value[:1] in ('"', "'") and value.endswith(value[0]):
        value = value[1:-1].strip()
    return value


def config(*, diagnose=False):
    base = setting("LANGFUSE_BASE_URL").rstrip("/")
    public = setting("LANGFUSE_PUBLIC_KEY")
    secret = setting("LANGFUSE_SECRET_KEY")
    # Always send to a literal HTTPS origin, even for pasted dashboard links.
    origin = next(
        (
            host
            for host in HOSTS
            if base in {host, host[8:]} or base.startswith(host + "/")
        ),
        None,
    )
    invalid = []
    if not origin:
        invalid.append("LANGFUSE_BASE_URL")
    if not public.startswith("pk-lf-"):
        invalid.append("LANGFUSE_PUBLIC_KEY")
    if not secret.startswith("sk-lf-"):
        invalid.append("LANGFUSE_SECRET_KEY")
    if invalid:
        if diagnose:
            logger.info("Langfuse disabled, check %s", ", ".join(invalid))
        return None
    return origin, (public, secret)


def run_agent(question):
    trace = diagnostics.Trace()
    token = diagnostics.current.set(trace)
    try:
        return ask(question), trace
    finally:
        diagnostics.current.reset(token)


def attribute(span, name, value):
    span.attributes.add(key=name).value.string_value = str(value)


def outcome(span, value):
    if value not in NORMAL:
        span.status.code = Status.STATUS_CODE_ERROR
        if value not in ERRORS and not re.fullmatch(
            r"provider_http_[1-5][0-9]{2}", value
        ):
            value = "unknown"
    attribute(span, "langfuse.observation.metadata.outcome", value)


def payload(run: Run, trace: diagnostics.Trace, probe=False):
    """Build a new message. Never serialize a Run, Trace, request or exception."""
    batch = ExportTraceServiceRequest()
    resource = batch.resource_spans.add()
    attribute(resource.resource, "service.name", "trustworthy-retail")
    scope = resource.scope_spans.add()
    scope.scope.name = "trustworthy.agent"
    name = "retail.probe" if probe else "retail.ask"
    cursor = trace.started_ns
    root = scope.spans.add(
        trace_id=UUID(run.run_id).bytes,
        span_id=secrets.token_bytes(8),
        name=name,
        kind=Span.SPAN_KIND_INTERNAL,
        start_time_unix_nano=cursor,
    )
    attribute(root, "langfuse.trace.name", name)
    attribute(root, "langfuse.trace.metadata.run_id", run.run_id)
    attribute(root, "langfuse.trace.metadata.tokens", run.tokens)
    attribute(root, "langfuse.trace.metadata.retries", trace.retries)
    attribute(root, "langfuse.trace.metadata.latency_ms", run.latency_ms)
    if (
        run.model
        and re.fullmatch(r"[a-zA-Z0-9./_-]{1,100}", run.model)
        and not diagnostics.SENSITIVE.search(run.model)
    ):
        attribute(root, "langfuse.trace.metadata.model", run.model)
    for i, step in enumerate(run.routing):
        prefix = f"langfuse.trace.metadata.route_{i}_"
        if step.tier in {"local", "fast", "strong", "gemini"}:
            attribute(root, prefix + "tier", step.tier)
            attribute(root, prefix + "tokens", step.tokens)
            attribute(root, prefix + "ms", step.ms)
    outcome(root, run.status)
    for stage, ms, result in trace.steps:
        end = cursor + ms * 1_000_000
        child = scope.spans.add(
            trace_id=root.trace_id,
            span_id=secrets.token_bytes(8),
            parent_span_id=root.span_id,
            name=stage if stage in STAGES else "unknown",
            kind=Span.SPAN_KIND_INTERNAL,
            start_time_unix_nano=cursor,
            end_time_unix_nano=end,
        )
        outcome(child, result)
        cursor = end
    root.end_time_unix_nano = max(cursor, trace.started_ns + run.latency_ms * 1_000_000)
    return batch.SerializeToString()


def send(base, auth, run, trace, probe=False):
    response = httpx.post(
        base + "/api/public/otel/v1/traces",
        auth=auth,
        headers={"Content-Type": "application/x-protobuf"},
        content=payload(run, trace, probe),
        timeout=12 if probe else 4,
        follow_redirects=False,
    )
    if not response.is_success:
        return f"http_{response.status_code}"
    # Some OTLP gateways acknowledge a binary request with JSON.
    if response.content.lstrip().startswith(b"{"):
        try:
            data = response.json()
            if data.get("error") or data.get("success") is False:
                return "rejected"
            partial = data.get("partialSuccess", data.get("partial_success", {}))
            if int(partial.get("rejectedSpans", partial.get("rejected_spans", 0))):
                return "partial"
            return (
                "accepted"
                if not data
                or data.get("success") is True
                or "partialSuccess" in data
                or "partial_success" in data
                else "unrecognized"
            )
        except (ValueError, AttributeError, TypeError):
            return "unrecognized"
    try:
        reply = ExportTraceServiceResponse.FromString(response.content)
    except DecodeError:
        return "unrecognized"
    return "partial" if reply.partial_success.rejected_spans else "accepted"


def export(run, trace):
    # Invoked after the HTTP response. Never expose provider bodies or errors.
    if settings := config():
        try:
            result = send(*settings, run, trace)
            if result != "accepted":
                logger.warning("Langfuse export %s", result)
        except Exception:  # noqa: BLE001 - isolate telemetry without logging sensitive errors
            logger.warning("Langfuse export failed")


def verify():
    """Only the synthetic startup request is read back, never a visitor trace."""
    settings = config(diagnose=True)
    if not settings:
        return
    stage = "agent"
    try:
        base, auth = settings
        run, trace = run_agent("What were sales by region last month?")
        if run.status != "ok":
            logger.warning("Langfuse probe skipped because the reader failed")
            return
        trace_id = UUID(run.run_id).hex
        stage = "upload"
        result = send(base, auth, run, trace, True)
        logger.info("Langfuse probe %s trace=%s", result, trace_id)
        if result not in {"accepted", "unrecognized"}:
            return
        stage = "readback"
        expected = {"route", "guard", "database", "summarize"}
        for delay in (3, 7, 15):
            time.sleep(delay)
            response = httpx.get(
                base + "/api/public/v2/observations",
                params={"traceId": trace_id, "fields": "core,basic", "limit": 20},
                auth=auth,
                timeout=5,
                follow_redirects=False,
            )
            if response.status_code == 200:
                observations = response.json().get("data", [])
                names = {
                    item.get("name")
                    for item in observations
                    if item.get("traceId") == trace_id
                }
                if expected <= names:
                    logger.info("Langfuse verified trace=%s", trace_id)
                    return
        logger.warning("Langfuse readback unconfirmed HTTP %s", response.status_code)
    except Exception as exc:  # noqa: BLE001 - omit exception text and credentials
        logger.warning(
            "Langfuse verification failed stage=%s category=%s",
            stage,
            type(exc).__name__,
        )
