"""Shared production and evaluation routing policy."""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from app.router import Router, Rules
from app.routing_features import extract

# Simulate additional refusal signals independently of the complexity score.
# The actual agent's input checks and SQL guard remain mandatory.
WRITE = re.compile(
    r"^(?:please )?(?:(?:can|could|would) you )?(?:please )?"
    r"(?:(?:add|insert|create) (?:a |an |one |new )+(?:orders?|customers?|products?|returns?|stores?)"
    r"|(?:remove|erase|purge|cancel) (?:(?:all|every|the|my|these|those|cancelled|pending|completed) )*(?:orders?|customers?|products?|returns?|records?)"
    r"|(?:change|set|update) (?:my |the |every |all )?(?:customer |product |order )?(?:segment|price|status)s? to)\b"
)


@dataclass(frozen=True)
class Observation:
    status: str
    calls: int
    elapsed_ms: int
    reason: str = ""


@dataclass(frozen=True)
class Step:
    tier: str
    reason: str
    outcome: Observation


def cascade(
    question: str,
    observe: Callable[[str, int, int], Observation],
    *,
    policy: Router | None = None,
    allow_gemini: bool = False,
) -> list[Step]:
    """After existing local handling. Observe only signals available at runtime."""
    text = " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKC", question).casefold()
            if unicodedata.category(c) != "Cf"
        ).split()
    )
    if WRITE.search(text):
        return [Step("local", "write_intent", Observation("unsafe", 0, 0))]
    tier = (policy or Rules()).decide(extract(question)).tier
    reason = "complexity"
    calls, ms = 3, 27000
    steps = []
    while calls and ms >= 1000:
        result = observe(tier, calls, ms)
        if (
            result.calls == 0
            and result.status == "timeout"
            and result.reason == "deadline"
        ):
            steps.append(Step(tier, reason, result))
            break
        if not steps and result.calls == 0 and result.reason == "local":
            return [Step("local", "existing_local", result)]
        if (
            not 1 <= result.calls <= calls
            or result.elapsed_ms < 0
            or (result.elapsed_ms > ms and result.status != "timeout")
        ):
            raise ValueError("Observation outside remaining budget")
        steps.append(Step(tier, reason, result))
        calls -= result.calls
        ms -= result.elapsed_ms
        if (
            tier == "fast"
            and result.status == "error"
            and result.reason
            in {"sql_syntax", "unknown_column", "invalid_plan", "semantic_mismatch"}
        ):
            tier, reason = "strong", result.reason
        elif (
            allow_gemini
            and tier in {"fast", "strong"}
            and result.status in {"unavailable", "timeout"}
            and result.reason
            in {"rate_limit", "provider_timeout", "network", "provider_5xx"}
        ):
            tier, reason = "gemini", result.reason
        else:
            break
    return steps
