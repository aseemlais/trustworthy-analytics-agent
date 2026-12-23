"""Narrow arithmetic repairs for generated plans, independent of reference SQL."""

from sqlglot import ErrorLevel, exp, parse_one

GUIDANCE = """
Use numeric division by NULLIF(denominator, 0) for ratios.
Group qualifying activity only unless inactive groups are explicitly requested.
Including missing labels means retain NULL keys on qualifying rows.
For returns-only breakdowns start from returns. For sales with optional returns,
sum returns per line before joining and COALESCE missing returned units to zero
on each line. For comparisons restrict sale dates in WHERE to the union of the
requested periods. Use SUM(value) FILTER (WHERE ...) per period. An absent
period stays NULL unless explicitly asked for zeros.
"""


def repair_arithmetic(candidate: str) -> str:
    """Called only after validation. Revalidate any changed SQL before execution."""
    if "/" not in candidate and "returns" not in candidate.lower():
        return candidate
    tree = parse_one(candidate, read="postgres")
    changed = False
    for div in tree.find_all(exp.Div):
        denominator = term = div.expression
        while isinstance(term, (exp.Paren, exp.Cast, exp.Filter, exp.Window)):
            term = term.this
        if isinstance(term, exp.Count):
            div.set(
                "expression",
                exp.Nullif(this=denominator.copy(), expression=exp.Literal.number(0)),
            )
            changed = True
    # Only a direct returned-value total on a retained sales line. Avoid
    # altering filtered totals, CTEs, derived tables or returns-only queries.
    if not tree.args.get("with_") and len(list(tree.find_all(exp.Select))) == 1:
        items = {
            t.alias_or_name
            for t in tree.find_all(exp.Table)
            if t.name.lower() == "order_items"
        }
        refunds = {
            j.this.alias_or_name
            for j in tree.args.get("joins", [])
            if j.side == "LEFT"
            and isinstance(j.this, exp.Table)
            and j.this.name.lower() == "returns"
        }
        for field in tree.expressions:
            total = field.unalias()
            if not isinstance(total, exp.Sum) or not isinstance(total.this, exp.Mul):
                continue
            a, b = total.this.this, total.this.expression
            if not isinstance(a, exp.Column) or not isinstance(b, exp.Column):
                continue
            qty, price = (a, b) if a.name.lower() == "quantity" else (b, a)
            if (
                qty.name.lower() == "quantity"
                and qty.table in refunds
                and price.name.lower() == "unit_price"
                and price.table in items
            ):
                qty.replace(
                    exp.Coalesce(this=qty.copy(), expressions=[exp.Literal.number(0)])
                )
                changed = True
    if not changed:
        return candidate
    return tree.sql(
        dialect="postgres", comments=False, unsupported_level=ErrorLevel.RAISE
    )
