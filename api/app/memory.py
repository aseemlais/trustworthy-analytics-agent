"""Select fixed synthetic examples. Private pilots can exercise the full catalog."""

import json
import re

from app.sql_guard import validate_sql

# A reviewer selects a pattern, never supplies prompt text or executable SQL.
EXAMPLES = {
    "return_value": (
        "What was the total value of returns at paid prices during February 2025?",
        "SELECT SUM(r.quantity*i.unit_price) AS returned_value FROM returns r JOIN order_items i USING(order_item_id) WHERE r.return_date >= DATE '2025-02-01' AND r.return_date < DATE '2025-03-01'",
        (r"return(?:ed|s)?", r"value|worth", r"total|overall|combined|sum"),
    ),
    "return_delay": (
        "Count returns made more than 6 days after the order.",
        "SELECT COUNT(*) AS records FROM returns r JOIN order_items i USING(order_item_id) JOIN orders o USING(order_id) WHERE r.return_date-o.order_date>6",
        (
            r"returns?",
            r"days?",
            r"after|later",
            r"order|orders|purchase",
            r"count|many|number",
        ),
    ),
    "cancel_share": (
        "What percentage of all orders in February 2025 were cancelled?",
        "SELECT 100.0*COUNT(*) FILTER(WHERE status='cancelled')/NULLIF(COUNT(*),0) AS pct FROM orders WHERE order_date >= DATE '2025-02-01' AND order_date < DATE '2025-03-01'",
        (
            r"cancelled|canceled|cancellations|cancellation",
            r"percent|percentage",
            r"orders",
        ),
    ),
}
ALL = tuple(EXAMPLES)
# Reject grouped, conflicting or filtered requests rather than teaching the wrong grain.
EXCLUDE = re.compile(
    r"\b(by|each|per|daily|weekly|monthly|breakdown|group|rank|top|region|store|product|category|customers?|average|gross|net|distinct|except|excluding|without|not|reason)\b",
    re.IGNORECASE,
)


def retrieve(question, enabled):
    if EXCLUDE.search(question):
        return None
    candidates = []
    for key, (_, _, patterns) in EXAMPLES.items():
        if all(
            re.search(rf"\b(?:{pattern})\b", question, re.IGNORECASE)
            for pattern in patterns
        ):
            candidates.append(key)
    if len(candidates) != 1 or candidates[0] not in enabled:
        return None
    return candidates[0]


def guidance(key):
    if not key:
        return ""
    question, sql, _ = EXAMPLES[key]
    validate_sql(sql, require_retail=True)
    text = (
        "\nExample only. Use the current question's filters, dates and thresholds.\n"
        + json.dumps(
            {"question": question, "answer": {"status": "answerable", "sql": sql}}
        )
    )
    # At most 420 ASCII bytes, a conservative bound for byte-level tokenizers.
    if len(text.encode()) > 420:
        raise ValueError("Example exceeds prompt budget")
    return text


# Production is narrower than the experimental matcher. Allow only a count of
# return records with one day threshold and an explicit order-date anchor.
_DELAY_COUNT = re.compile(
    r"(?:please )?(?:find (?:the )?number of|count|how many|what is the number of) "
    r"(?:returns|return records)(?: were| are)?(?: made| received| recorded| filed| happened| occurred| logged)? "
    r"(?:at least|at most|more than|over|fewer than|less than|exactly|within|under) "
    r"[0-9]{1,3} days? after (?:the )?(?:original )?(?:order|purchase)(?: date)?"
    r"(?:,? including the purchase date)?[?.]?"
)


def approved_delay(question, model, setting):
    if setting != "return_delay_v1" or model != "openai/gpt-oss-20b":
        return False
    text = " ".join(question.casefold().split())
    return bool(
        _DELAY_COUNT.fullmatch(text)
        and retrieve(text, ("return_delay",)) == "return_delay"
    )
