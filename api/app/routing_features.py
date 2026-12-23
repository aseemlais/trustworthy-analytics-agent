"""Question-only signals. No provider, benchmark, SQL or database dependencies."""

import re
import unicodedata
from dataclasses import dataclass, fields

VERSION = 1


@dataclass(frozen=True, slots=True)
class Features:
    word_count: int
    explicit_date_count: int
    estimated_tables: int
    aggregate: bool
    distinct: bool
    grouping: bool
    ranking: bool
    window: bool
    temporal: bool
    comparison: bool
    period_comparison: bool
    ratio: bool
    return_adjustment: bool
    missing_values: bool
    monetary: bool

    def vector(self) -> tuple[int, ...]:
        return tuple(int(getattr(self, key)) for key in COLUMNS)


COLUMNS = tuple(field.name for field in fields(Features))

# Single-parent paths in the retail schema. Include intermediate tables only
# on paths between inferred entities (e.g. stores -> regions needs no orders).
PARENT = {
    "regions": "stores",
    "stores": "orders",
    "customers": "orders",
    "promotions": "orders",
    "items": "orders",
    "products": "items",
    "returns": "items",
}
ENTITIES = {
    "regions": r"regions?|north|south|east|west",
    "stores": r"stores?|shops?|outlets?|branches",
    "customers": r"customers?|buyers?|segments?|signups?",
    "orders": r"orders?|completed|cancelled|canceled|pending",
    "promotions": r"promotions?|promos?|promoted|discounts?",
    "items": r"items?|lines?|units?|sold|paid",
    "products": r"products?|categor(?:y|ies)|margins?|costs?",
    "returns": r"returns?|returned|refunds?|refunded",
}


def _span(tables: set[str]) -> int:
    if not tables:
        return 0
    paths = []
    for table in tables:
        path = {table}
        while table in PARENT:
            table = PARENT[table]
            path.add(table)
        paths.append(path)
    return len(set.union(*paths) - set.intersection(*paths)) + 1


def extract(question: str) -> Features:
    if not isinstance(question, str) or not 1 <= len(question) <= 500:
        raise ValueError("Expected a question of 1 to 500 characters")
    text = unicodedata.normalize("NFKC", question).casefold()
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    text = " ".join(re.findall(r"\d{4}-\d{2}-\d{2}|[^\W_]+|%", text))
    if not text.replace("%", "").strip():
        raise ValueError("Expected words or numbers")

    def has(pattern: str) -> bool:
        return bool(re.search(r"\b(?:" + pattern + r")\b", text))

    temporal = bool(dates) or has(
        r"20\d\d|q[1-4]|today|yesterday|dates?|days?|daily|weeks?|weekly|months?|monthly|quarters?|quarterly|years?|yearly|annual|yoy|mom|qoq|"
        r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
    )
    comparison = has(
        r"compar(?:e|ed|ing|ison)|vs|versus|growth|declin\w*|increas\w*|decreas\w*|changes?|difference|yoy|mom|qoq|year over year|month over month|quarter over quarter"
    )
    margin = has(r"margins?")
    revenue = has(r"revenue|aov|average order value")
    net = (
        margin
        or revenue
        or has(r"units? kept|net sales")
        or has(r"sales")
        and not has(r"gross sales")
    )
    money = (
        margin
        or revenue
        or has(r"sales|prices?|costs?|spend|spent|revenue|returned value")
    )
    tables = {key for key, pattern in ENTITIES.items() if has(pattern)}
    if net or has(r"gross sales|returned value"):
        tables.update(("orders", "items"))
    if net:
        tables.add("returns")
    return Features(
        word_count=len(text.split()) - text.count("%"),
        explicit_date_count=len(dates),
        estimated_tables=_span(tables),
        aggregate=net
        or has(r"gross sales|returned value")
        or has(
            r"how many|how much|count|number of|sum|total\w*|average|avg|mean|median|minimum|maximum"
        ),
        distinct=has(r"distinct|unique"),
        grouping=has(r"by (?![0-9])|each|per|grouped|breakdown|broken down"),
        ranking=has(r"top|bottom|rank\w*|highest|lowest|best|worst|most|least"),
        window=has(
            r"rolling|running|moving|cumulative|lag|lead|consecutive|percentile"
        ),
        temporal=temporal,
        comparison=comparison,
        period_comparison=temporal and comparison,
        ratio="%" in text or has(r"percent\w*|ratio|rate|share|fraction|proportion"),
        return_adjustment=net
        or has(r"after returns|adjusted for returns|less returns"),
        missing_values=has(r"nulls?|missing|unknown|absent|without|unassigned"),
        monetary=money,
    )


if __name__ == "__main__":
    import json
    from dataclasses import asdict

    try:
        print(json.dumps(asdict(extract(input("Retail question > "))), indent=2))
    except ValueError as error:
        raise SystemExit(str(error)) from None
