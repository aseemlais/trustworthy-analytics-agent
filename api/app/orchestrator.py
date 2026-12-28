"""Small intent gate. Unsupported ordinary questions stay with the SQL router."""

import re
import unicodedata
from time import monotonic

from fastapi import HTTPException

from app import agent, diagnostics, metrics, replay_policy, workspace
from app.cascade import WRITE

DEEP = re.compile(
    r"\b(investigat\w*|why|explain|deep (?:dive|analysis)|what drove|what caused|what changed|drivers?)\b"
)
MOVEMENT = re.compile(
    r"\b(declin\w*|fell|fall\w*|decreas\w*|dropped|drop|lower|loss|down|dip\w*)\b"
)
UNSUPPORTED = re.compile(
    r"\b(?:jan\w*|feb\w*|march|april|may|jun\w*|jul\w*|aug\w*|sep\w*|dec(?:ember)?|quarter\w*|week\w*|years?|yesterday|today|this month|percent\w*)\b|%(?!\w)|\b(?!2026\b)\d{2,}\b"
)
REGION = re.compile(r"\b(north|south|east|west)\b")
HELP = "I can investigate a regional net sales decline for November versus October 2026. Name a region or ask where sales fell most. For other periods or metrics, ask for a direct comparison."


def route(question):
    text = " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKC", question).casefold()
            if unicodedata.category(c) != "Cf"
        ).split()
    )
    if agent.UNSAFE.search(text) or WRITE.search(text) or "\x00" in text:
        return "unsafe", None
    if (
        replay_policy.classify(text)
        or metrics.metric_sql(text)
        or re.search(r"\b(weather|sports scores|stock prices)\b", text)
    ):
        return None
    definition = re.fullmatch(
        r"(?:explain |define |what (?:is|are) )(?:the )?(net revenue|gross sales|average order value|gross margin|sales)(?: mean(?:ing)?)?[?.]?",
        text,
    )
    if definition:
        return "definition", definition[1]
    if question in workspace.REGIONAL:
        return "regional", None
    regions = set(REGION.findall(text))
    sales = re.search(r"\b(sales|revenue)\b", text)
    deep = DEEP.search(text)
    if deep:
        # Never interpret an unknown place or date as the worst region.
        if re.search(
            r"\b(?:in|for|at) (?:the )?(?!(?:north|south|west|east|october|november|2026|sales|net|revenue|last|our|regional|region|stores)\b)\w+",
            text,
        ):
            return "clarify", None
        if (
            not sales
            or len(regions) > 1
            or UNSUPPORTED.search(text)
            or re.search(
                r"\b(gross|margin|categories|category|products?|customers?|online|promotions?|increase\w*|growth|store \d+|city|country|channel|segment|profit|discount|home|sports|kitchen|apparel|stationery)\b",
                text,
            )
        ):
            return "clarify", None
        if (
            not MOVEMENT.search(text)
            or re.search(r"\b(?:october|oct)\b", text)
            and not re.search(r"\b(?:november|nov)\b", text)
        ):
            return "clarify", None
        return "investigate", next(iter(regions), None)
    if (
        re.search(r"\b(count|how many|number of|total number)\b", text)
        and len(
            set(
                re.findall(
                    r"\b(stores|regions|orders|order items|products|promotions|returns|customers)\b",
                    text,
                )
            )
        )
        >= 2
        and not re.search(
            r"\b(by|per|each|in|during|last|with|where|from|completed|cancelled|pending|without|for)\b|\d",
            text,
        )
    ):
        return "counts", None
    if (
        not regions
        and not UNSUPPORTED.search(text)
        and not ("oct" in text and "nov" not in text)
        and re.search(r"\bregions?\b", text)
        and re.search(
            r"\b(compare|comparison|rank|led|leader|highest|largest|most|best|across|decline|grew|top)\b",
            text,
        )
        and re.search(r"\b(sales|revenue|gross margin)\b", text)
        and not re.search(
            r"\b(categories|category|product|segment|promotion|average|weekly|monthly|customer|orders)\b",
            text,
        )
    ):
        return "regional", None
    return None


async def answer(question, decision):
    mode, argument = decision
    start = monotonic()
    diagnostics.record("classify")
    run = agent.Run()
    reason = mode
    if mode == "definition":
        run.status = "ok"
        run.answer = agent.DEFINITIONS[argument.replace(" ", "_")]
    elif mode in ("unsafe", "clarify"):
        run.status = "unsafe" if mode == "unsafe" else "ambiguous"
        run.answer = agent.MESSAGES["unsafe"] if mode == "unsafe" else HELP
    else:
        q = "" if mode == "investigate" else question
        try:
            report = await workspace.run(
                workspace.Analysis(mode=mode, question=q),
                argument.title() if argument else None,
            )
            run.report = report
            run.status = "ok"
            run.answer = report["summary"]
            run.model = report["model"]
            run.tokens = report["tokens"]
            reason = report["trace"].get("strategy", mode) + " · guarded MCP"
        except HTTPException as exc:
            run.status = "ambiguous" if exc.status_code == 422 else "unavailable"
            run.answer = {
                422: "Please clarify the metric, groups and period. Regional rankings cover October and November 2026. Combined counts cover the full dataset.",
                429: "The analysis service is busy. Try again in a minute.",
            }.get(
                exc.status_code,
                "I couldn’t verify the analysis. Please try again shortly.",
            )
    diagnostics.record("summarize", run.status)
    run.latency_ms = round((monotonic() - start) * 1000)
    tier = (
        workspace.Rules().decide(workspace.extract(question)).tier
        if run.model
        else "local"
    )
    run.routing = [
        agent.RouteStep(
            tier=tier,
            model=run.model,
            ms=run.latency_ms,
            tokens=run.tokens,
            status=run.status,
            reason=reason,
        )
    ]
    return run
