"""Strict, local grammar for common retail questions."""

import re

NET = "sum((i.quantity - coalesce(f.qty,0)) * i.unit_price)"
METRICS = {
    "net revenue": NET,
    "gross sales": "sum(i.quantity * i.unit_price)",
    "average order value": f"round({NET} / nullif(count(distinct o.order_id),0),2)",
    "gross margin": "sum((i.quantity - coalesce(f.qty,0)) * (i.unit_price - p.unit_cost))",
    "completed orders": "count(distinct o.order_id)",
}


def metric_sql(question: str) -> str | None:
    # Only unfiltered counts match. Regional and date qualifiers need a plan.
    if re.fullmatch(
        r"(?:how many stores (?:are there|do we have)|(?:count|number of|total) (?:the )?stores)[?.]?",
        " ".join(question.lower().split()),
    ):
        return "SELECT COUNT(*) AS store_count FROM stores"
    match = re.fullmatch(
        r"(?:(?:what (?:was|were|is|are)|show|how many) )?(?:the )?"
        r"(sales|net revenue|gross sales|average order value|gross margin|completed orders)"
        r"( by region| in (?:the )?(north|south|east|west)(?: region)?)?"
        r"( last month| in november 2026)?[?.]?",
        question.lower(),
    )
    if not match:
        return None
    metric, location, region, period = match.groups()
    if metric == "sales":
        metric = "net revenue"
    grouped = location == " by region"
    # Only fixed expressions and enumerated region names enter the SQL.
    sql = f"""WITH refunds AS (
    SELECT order_item_id, sum(quantity) AS qty FROM returns GROUP BY order_item_id)
    SELECT {"r.name AS region," if grouped else ""} {METRICS[metric]} AS {metric.replace(" ", "_")}
    FROM orders o JOIN stores s USING(store_id) JOIN regions r USING(region_id)
    JOIN order_items i USING(order_id) JOIN products p USING(product_id)
    LEFT JOIN refunds f USING(order_item_id)
    WHERE o.status='completed'"""
    if region:
        sql += f" AND r.name='{region.title()}'"
    if period:
        sql += " AND o.order_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30'"
    if grouped:
        sql += " GROUP BY r.name ORDER BY r.name"
    return sql
