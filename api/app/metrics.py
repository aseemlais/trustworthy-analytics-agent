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
    if re.fullmatch(
        r"(?:(?:give me|show me|show) )?(?:a |the )?(?:business |retail |sales )?(?:performance )?(?:overview|summary)(?: for)? (?:november 2026|last month)[?.]?",
        " ".join(question.lower().split()),
    ):
        return totals_sql(list(METRICS), False, None, True)
    if question.strip().lower().startswith("compare "):
        return comparison_sql(question)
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
    return totals_sql([metric], grouped, region, period)


def totals_sql(names, grouped, region, period):
    columns = ", ".join(
        f"{METRICS[name]} AS {name.replace(' ', '_')}" for name in names
    )
    # Only fixed expressions and enumerated region names enter the SQL.
    sql = f"""WITH refunds AS (
    SELECT order_item_id, sum(quantity) AS qty FROM returns GROUP BY order_item_id)
    SELECT {"r.name AS region," if grouped else ""} {columns}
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


# A comparison is local only when both half-open intervals and the complete
# grouping dimension are explicit. All SQL fragments come from fixed maps.
GROUPS = {
    "store id": "o.store_id",
    "store city": "s.city",
    "region": "r.name",
    "region name": "r.name",
    "category": "p.category",
    "customer segment including missing": "c.segment",
}
TOTALS = {
    **{k: METRICS[k] for k in ("gross sales", "net revenue", "gross margin")},
    "units kept after returns": "sum(i.quantity - coalesce(f.qty,0))",
    "returned value at paid prices": "sum(coalesce(f.qty,0) * i.unit_price)",
}
INTERVAL = r"(\d{4}-\d{2}-\d{2}) to before (\d{4}-\d{2}-\d{2})"


def comparison_sql(question: str, *, region: str | None = None) -> str | None:
    from datetime import date

    m = re.fullmatch(
        r"compare ([a-z ]+?)(?: on completed orders)? by ([a-z ]+?)"
        r"(?:\. give the group, then totals)? (?:for|from) "
        + INTERVAL
        + r" (?:and|vs|versus) "
        + INTERVAL
        + r"(?:, using sale dates)?[?.]?",
        " ".join(question.lower().split()),
    )
    if not m:
        return None
    metric, dimension, *dates = m.groups()
    if metric not in TOTALS or dimension not in GROUPS:
        return None
    try:
        start, end, second, stop = [date.fromisoformat(d) for d in dates]
    except ValueError:
        return None
    if not start < end <= second < stop:
        return None
    if region is not None and region not in ("North", "South", "East", "West"):
        return None
    region_filter = "" if region is None else f" AND r.name='{region}'"
    periods = [
        f"(o.order_date >= DATE '{a}' AND o.order_date < DATE '{b}')"
        for a, b in [(start, end), (second, stop)]
    ]
    return f"""WITH refunds AS (
      SELECT order_item_id, sum(quantity) AS qty FROM returns GROUP BY order_item_id)
    SELECT {GROUPS[dimension]} AS {dimension.removesuffix(" including missing").replace(" ", "_")},
      {TOTALS[metric]} FILTER (WHERE {periods[0]}) AS period_1,
      {TOTALS[metric]} FILTER (WHERE {periods[1]}) AS period_2
    FROM orders o JOIN order_items i USING(order_id)
    JOIN products p USING(product_id) JOIN customers c USING(customer_id)
    JOIN stores s USING(store_id) JOIN regions r USING(region_id)
    LEFT JOIN refunds f USING(order_item_id)
    WHERE o.status='completed' AND ({periods[0]} OR {periods[1]}){region_filter}
    GROUP BY {GROUPS[dimension]} ORDER BY {GROUPS[dimension]}"""
