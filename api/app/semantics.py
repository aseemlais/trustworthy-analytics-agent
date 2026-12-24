"""Runtime evidence only, for private routed development runs."""

import re
from decimal import Decimal

from sqlglot import exp, parse_one

GUIDE = """
Return only requested columns. A single count or date needs one cell.
Use exact labels: returns.reason is Damage, Fit or Changed mind, orders.status
is completed, cancelled or pending. Qualify shared columns. Count line items
by order_item_id, not distinct products. Subtract DATE columns for elapsed
days (7 days per week), never INTERVAL. Exclude NULL promotion IDs when
ranking promotions. Group nullable labels directly to retain missing groups.
For shares count qualifying rows conditionally over the full population.
Returned value alone is returned units times paid unit price, not net sales.
Compute derived measures from base columns before referencing their aliases.
"""

LABELS = {
    ("returns", "reason"): ("Damage", "Fit", "Changed mind"),
    ("orders", "status"): ("completed", "cancelled", "pending"),
}


def ground(guarded: str) -> str:
    """Only direct equality on a single qualified base table. Caller revalidates."""
    tree = parse_one(guarded, read="postgres")
    tables = list(tree.find_all(exp.Table))
    if (
        len(tables) != 1
        or len(list(tree.find_all(exp.Select))) != 1
        or tree.args.get("joins")
    ):
        return guarded
    table = tables[0]
    changed = False
    for eq in tree.find_all(exp.EQ):
        col, val = eq.this, eq.expression
        if (
            not isinstance(col, exp.Column)
            or col.table != table.alias_or_name
            or not val.is_string
        ):
            continue
        for label in LABELS.get((table.name, col.name), ()):
            if label.casefold() == val.this.casefold() and label != val.this:
                eq.set("expression", exp.Literal.string(label))
                changed = True
    return tree.sql(dialect="postgres") if changed else guarded


def mismatch(question: str, guarded: str, rows: list[dict]) -> str | None:
    text = " ".join(question.casefold().split())
    grouped = re.search(
        r"\b(by|per|each|every|across|breakdown|grouped|list|and|versus|vs)\b", text
    )
    if (
        not grouped
        and text.startswith(("how many ", "count ", "which date ", "what date "))
        and (len(rows) != 1 or len(rows[0]) != 1)
    ):
        return "scalar_shape"
    if (
        len(rows) == 1
        and len(rows[0]) == 1
        and re.search(r"\b(percentage|fraction|share|percent) of\b", text)
        and not re.search(
            r"\b(growth|change|increase|decrease|difference|relative|vs|versus|compared|ratio)\b",
            text,
        )
    ):
        value = next(iter(rows[0].values()))
        if isinstance(value, (int, float, Decimal)) and not 0 <= value <= 100:
            return "share_range"
    if not rows:
        return None
    if (
        re.search(r"\b(offer|promotion) ids?\b", text)
        and re.search(r"\b(most|least|fewest|top|bottom)\b", text)
        and not re.search(r"\b(null|missing|without|unassigned)\b", text)
    ) and any(
        row.get(key, False) is None
        for row in rows
        for key in ("offer_id", "promotion_id")
    ):
        return "missing_rank_key"
    if "segment" in text and "including missing" in text:
        tree = parse_one(guarded, read="postgres")
        for join in tree.args.get("joins", []):
            on = join.args.get("on")
            if isinstance(on, exp.EQ) and all(
                isinstance(c, exp.Column) and c.name == "segment"
                for c in (on.this, on.expression)
            ):
                return "nullable_equality"
    # A single breakdown with a single requested return measure.
    dimensions = re.findall(
        r"\b(segment|city|category|store|region|quarter|month|year|reason)\b", text
    )
    if (
        len(dimensions) == 1
        and "returned value" in text
        and grouped
        and not re.search(
            r"\b(gross|net|sales|revenue|count|quantity|units|also|both|compare|average|percentage|share|change)\b",
            text,
        )
        and (
            len(rows[0]) != 2
            or rows[0].keys() & {"net_revenue", "gross_sales", "net_sales"}
        )
    ):
        return "returned_measure"
    return None
