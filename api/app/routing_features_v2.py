"""Candidate ML inputs. The deployed and rule-based paths keep using v1."""

import re
import unicodedata
from dataclasses import dataclass, fields

from app.routing_features import Features, extract

VERSION = 2
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
YEAR = r"(?:19|20)\d{2}"
DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
FULL_DATE = re.compile(
    rf"\b(?:{YEAR} \d{{1,2}} \d{{1,2}}|{DAY} {MONTH} {YEAR}|{MONTH} {DAY} {YEAR})\b"
)
PERIOD = re.compile(
    rf"\b(?:q[1-4]|{MONTH})(?: {YEAR})?\b|\b{YEAR}\b|\b(?:this|last|next|previous|prior|current) (?:week|month|quarter|year)\b"
)


@dataclass(frozen=True, slots=True)
class Candidate(Features):
    calendar_period: bool
    elapsed_time: bool
    return_date_basis: bool
    time_breakdown: bool

    def vector(self) -> tuple[int, ...]:
        # v1 serializes only its own fixed column list.
        return tuple(int(getattr(self, k)) for k in COLUMNS)


COLUMNS = tuple(f.name for f in fields(Candidate))


def candidate(question: str) -> Candidate:
    base = extract(question)
    raw = unicodedata.normalize("NFKC", question).casefold()
    text = " ".join(
        re.findall(
            r"[^\W_]+", "".join(c for c in raw if unicodedata.category(c) != "Cf")
        )
    )

    def has(pattern):
        return bool(re.search(r"\b(?:" + pattern + r")\b", text))

    dates = FULL_DATE.findall(text)
    # Count a full date only once when testing for multiple periods.
    periods = re.sub(r"\bmay (?=i |we |you )", "", FULL_DATE.sub(" ", text))
    anchors = dates + PERIOD.findall(periods)
    trend = has(
        r"(?:year|quarter|month|week) (?:over|on) (?:year|quarter|month|week)|yoy|mom|qoq|wow|before and after|prior period|previous period|same period last year"
    )
    change = base.comparison or has(r"delta|grew|fell|gain|drop|against")
    compare = trend or (
        change
        and (
            len(set(anchors)) >= 2
            or has(r"between periods|across (?:years|quarters|months|weeks)")
        )
    )
    window = has(
        r"(?:rolling|moving|running|trailing|cumulative)(?: \d+)?(?: (?:days?|weeks?|months?|quarters?|years?))? (?:total\w*|sum\w*|averages?|avg|mean|sales|revenue|count\w*|balances?|margin\w*|orders?)|lag|lead over|row number|dense rank|consecutive|percentile\w*|partition by"
    )
    elapsed = has(
        r"same day|days? (?:between|since|later)|(?:\d+|a|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|thirty) (?:days?|weeks?|months?|years?) (?:after|before|apart)|days apart|within (?:\d+|\w+) (?:days?|weeks?)|how long"
    )
    breakdown = has(
        r"(?:each|per|by|every) (?:day|week|month|quarter|year)|day by day|daily|weekly|monthly|quarterly|yearly|(?:month|quarter|week) number"
    )
    values = {f.name: getattr(base, f.name) for f in fields(Features)}
    values.update(
        explicit_date_count=len(dates),
        window=window,
        temporal=base.temporal or bool(anchors) or compare or elapsed or breakdown,
        comparison=change or trend,
        period_comparison=compare,
    )
    return Candidate(
        **values,
        calendar_period=bool(PERIOD.search(periods)),
        elapsed_time=elapsed,
        return_date_basis=has(
            r"return dates?|date of return|returned (?:in|during|on|between)"
        ),
        time_breakdown=breakdown,
    )
