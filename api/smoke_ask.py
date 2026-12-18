"""Exercise the HTTP routes against a reader database loaded with seed 42."""

from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from data.generate import generate
from fastapi.testclient import TestClient

from app.main import app


def expected():
    # Independent reference calculation over Python records, without SQL.
    data = generate()
    regions = dict(data["regions"])
    stores = {s: regions[r] for s, r, *_ in data["stores"]}
    cost = {p: c for p, _, _, _, c in data["products"]}
    completed = {
        o: (stores[s], d)
        for o, _, s, d, status, _ in data["orders"]
        if status == "completed"
    }
    refunds = Counter()
    for _, item, _, qty, _ in data["returns"]:
        refunds[item] += qty
    net = Counter()
    south = set()
    gross = margin = Decimal(0)
    for item, o, p, qty, price in data["order_items"]:
        if o not in completed:
            continue
        region, day = completed[o]
        gross += price * qty
        margin += (price - cost[p]) * (qty - refunds[item])
        if day.strftime("%Y-%m") == "2026-11":
            net[region] += price * (qty - refunds[item])
            if region == "South":
                south.add(o)
    aov = (net["South"] / len(south)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    return {
        "What were sales by region last month?": [
            {"region": r, "net_revenue": format(net[r], ".2f")} for r in sorted(net)
        ],
        "What was average order value in the South region last month?": [
            {"average_order_value": str(aov)}
        ],
        "What was gross margin?": [
            {"gross_margin": str(margin.quantize(Decimal(".01")))}
        ],
        "What were gross sales?": [
            {"gross_sales": str(gross.quantize(Decimal(".01")))}
        ],
        "How many completed orders?": [{"completed_orders": len(completed)}],
    }


if __name__ == "__main__":
    with TestClient(app) as client:
        for question, rows in expected().items():
            response = client.post("/ask", json={"question": question})
            response.raise_for_status()
            run = response.json()
            assert run["status"] == "ok", run["status"]
            assert run["rows"] == rows, (question, run["rows"], rows)
            assert all(str(v) in run["answer"] for row in rows for v in row.values())
            assert client.get("/runs/" + run["run_id"]).json() == run
            print(question, run["answer"])
