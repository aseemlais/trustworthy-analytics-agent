"""Bounded production routing. Only operational metadata leaves the run."""

import os
from time import monotonic

from app import agent, diagnostics, llm, memory
from app.cascade import Observation, cascade
from app.replay_policy import Replay
from app.router import Rules
from app.routing_features import extract


def reason(replay):
    req = replay.requests[-1]
    last = replay.attempts[-1] if replay.attempts else {}
    if last.get("error") == "UnsafeQuery":
        return "guard_rejection"
    if last.get("error") == "SemanticMismatch":
        return "semantic_mismatch"
    if last.get("sqlstate"):
        return {"42601": "sql_syntax", "42703": "unknown_column"}.get(
            last["sqlstate"], ""
        )
    code = req.get("http") or 0
    if 500 <= code < 600:
        return "provider_5xx"
    if code in (408, 429):
        return "rate_limit" if code == 429 else "provider_timeout"
    return {
        "timeout": "provider_timeout",
        "network_error": "network",
        "truncated": "invalid_plan",
        "invalid_response": "invalid_plan",
    }.get(req.get("status"), "")


def configured(provider, name):
    try:
        return llm.Target(
            provider,
            os.getenv(name, "").strip(),
            os.getenv(provider.upper() + "_API_KEY", "").strip(),
        )
    except ValueError:
        return None


def ask(question, *, execute=None):
    targets = {
        "fast": configured("groq", "ROUTER_FAST_MODEL"),
        "strong": configured("groq", "ROUTER_STRONG_MODEL"),
        "gemini": configured("gemini", "ROUTER_FALLBACK_MODEL"),
    }
    if not targets["fast"] or not targets["strong"]:
        return agent.ask(question, execute=execute)
    start = monotonic()
    runs = []
    delay_used = set()

    def observe(tier, calls, ms):
        if runs:
            diagnostics.record("repair", retry=True)
        replay = Replay(
            cascade_deadline=start + 27,
            approved_delay=tier == "fast"
            and memory.approved_delay(
                question, targets[tier].model, os.getenv("ROUTER_MEMORY")
            ),
        )
        run = agent.ask(question, target=targets[tier], replay=replay, execute=execute)
        if replay.delay_used:
            delay_used.add(tier)
        runs.append(run)
        if not replay.requests:
            if run.model:
                return Observation("timeout", 0, run.latency_ms, "deadline")
            return Observation(run.status, 0, run.latency_ms, "local")
        if run.latency_ms > ms or monotonic() > start + 27:
            runs[-1] = agent.Run(
                status="timeout",
                answer=agent.MESSAGES["timeout"],
                model=run.model,
                tokens=run.tokens,
            )
            return Observation("timeout", 1, run.latency_ms, "deadline")
        return Observation(
            run.status, len(replay.requests), run.latency_ms, reason(replay)
        )

    steps = cascade(question, observe, allow_gemini=targets["gemini"] is not None)
    result = (
        runs[-1]
        if runs
        else agent.Run(status="unsafe", answer=agent.MESSAGES["unsafe"])
    )
    result.tokens = sum(r.tokens for r in runs)
    result.latency_ms = round((monotonic() - start) * 1000)
    signals = Rules().decide(extract(question)).reasons
    for step in steps:
        why = step.reason.replace("_", " ")
        if step.reason == "complexity":
            why = ", ".join(name for name, _ in signals) or "simple request"
        if step.tier == "local":
            why = "Local checks or built-in metric"
        if step.tier in delay_used:
            why += " · Used approved return-delay example"
        result.routing.append(
            agent.RouteStep(
                tier=step.tier,
                reason=why,
                model=targets[step.tier].model if step.tier != "local" else None,
                status=step.outcome.status,
                ms=step.outcome.elapsed_ms,
                tokens=runs[len(result.routing)].tokens if runs else 0,
            )
        )
    return result
