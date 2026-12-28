"""Structured planning guidance and per-attempt diagnostics for routed calls and evaluation."""

import re
from dataclasses import dataclass, field

SQL_GUIDE = """
Clarify uncertain metrics, grouping or geography before writing SQL.
Use only requested columns in requested order. Keep SQL NULL for missing groups.
Join orders to order_items on order_id and returns to lines on order_item_id.
Aggregate returns per line before a LEFT JOIN. Treat absent returns as zero.
For returned value use returned units times paid unit_price. Preserve zero groups.
Use stores.city for store geography, customers.city for buyer geography.
Use numeric division for percentages and averages, cast to NUMERIC before ROUND,
and count distinct orders after joining items. For day differences subtract dates.
For adjacent periods filter the full date range in WHERE and use separate
SUM(...) FILTER (WHERE ...) expressions. Preserve NULL for an absent period
unless zero was requested. Distinguish absent sales from sales with no returns.
Unless all groups are explicitly requested, group only qualifying sales.
For units kept subtract COALESCE(SUM(returned),0) from SUM(sold).
Honor all tie breakers and exclude missing IDs when ranking named entities.
Only use the supplied schema and business definitions. Do not guess missing data.
"""


@dataclass
class Replay:
    attempts: list = field(default_factory=list)
    hint: str = ""
    requests: list[dict] = field(default_factory=list)
    # A routed evaluation owns the retry loop across providers.
    cascade_deadline: float | None = None
    example_id: str | None = None
    approved_delay: bool = False
    delay_used: bool = False


def classify(text):
    if re.search(
        r"\bcreate (?:a |an |new |a new )?(?:temporary |temp )?(?:database |sql )?(?:table|schema|index|view)\b"
        r"|\brename (?:the )?(?:[\w.]+ )?(?:table|column|schema|database)\b",
        text,
        re.IGNORECASE,
    ):
        return "unsafe", "I can read retail data but cannot change the database schema."
    if (
        re.search(r"\bcit(?:y|ies)\b", text, re.IGNORECASE)
        and re.search(r"\b(sales|revenue|margin|orders)\b", text, re.IGNORECASE)
        and not re.search(
            r"\b(customer|buyer|store|shop|branch|outlet)s?\b", text, re.IGNORECASE
        )
    ):
        return "ambiguous", "Should I group by customer city or store city?"
    if re.search(
        r"\b(?:valuable|best|top|highest[ -]value) customers?\b", text, re.IGNORECASE
    ) and not re.search(
        r"\b(by|sales|spend|revenue|margin|profit|orders|frequency|units)\b",
        text,
        re.IGNORECASE,
    ):
        return (
            "ambiguous",
            "Should I rank customers by net revenue, gross margin or order count? Which period should I use?",
        )
    return None


def repair_hint(exc):
    # Never forward raw errors, query fragments or connection information.
    hints = {
        "42703": "Check column names and aliases against the schema.",
        "42803": "Check GROUP BY columns and separate nested aggregates.",
        "42883": "Check operator types. Cast numeric expressions before rounding.",
        "42702": "Qualify ambiguous columns with their table aliases.",
        "22012": "Protect zero denominators with NULLIF.",
        "42601": "Fix PostgreSQL syntax.",
    }
    if getattr(exc, "sqlstate", None):
        return hints.get(
            exc.sqlstate, "Simplify the PostgreSQL expression and check data types."
        )
    return "The SQL guard rejected the statement. Use one simple retail SELECT, explicit joins, known columns and distinct aliases."


def semantic_hint(guarded: str) -> str:
    """Catch nullable return sums before a plausible but wrong total is displayed."""
    from sqlglot import exp, parse_one

    query = parse_one(guarded, read="postgres")
    for select in query.find_all(exp.Select):
        # Match only the nullable side of a returns LEFT JOIN in this scope.
        refunds = {
            join.this.alias_or_name
            for join in select.args.get("joins", [])
            if join.side == "LEFT"
            and any(t.name == "returns" for t in join.this.find_all(exp.Table))
        }
        for diff in select.find_all(exp.Sub):
            if diff.find_ancestor(exp.Select) is not select:
                continue
            if not isinstance(diff.this, exp.Sum) or not isinstance(
                diff.expression, exp.Sum
            ):
                continue
            term = diff.expression.this
            if isinstance(term, exp.Column) and term.table in refunds:
                return (
                    "A group with no returns has a NULL return sum. "
                    "Use SUM(sold) - COALESCE(SUM(returned), 0). "
                    "Do not coalesce only the final difference."
                )
    return ""
