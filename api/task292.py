"""Paired validation of the private retrieval policy, including abstentions."""

import task291
from app import memory

VALUE = "SELECT SUM(i.unit_price*r.quantity) FROM order_items i JOIN returns r ON i.order_item_id=r.order_item_id WHERE "
DELAY = " FROM orders o JOIN order_items i ON i.order_id=o.order_id JOIN returns r ON r.order_item_id=i.order_item_id WHERE "
PCT = "SELECT AVG(CASE WHEN status='cancelled' THEN 100.0 ELSE 0.0 END) FROM orders WHERE "
# Expected eligibility is evaluation metadata only. It never selects the example.
FAMILY = {"v": "return_value", "d": "return_delay", "c": "cancel_share"}
CASES = {
    "v1": (
        "What was the total value of returns at paid prices during the first quarter of 2025? Use return dates.",
        VALUE + "r.return_date BETWEEN DATE '2025-01-01' AND DATE '2025-03-31'",
    ),
    "v2": (
        "Find the combined worth at paid prices of returns received on June 1 through June 15, 2026 inclusive.",
        VALUE + "r.return_date BETWEEN DATE '2026-06-01' AND DATE '2026-06-15'",
    ),
    "v3": (
        "Using return dates in September 2025, sum the returned value at the price paid.",
        VALUE + "r.return_date BETWEEN DATE '2025-09-01' AND DATE '2025-09-30'",
    ),
    "v4": (
        "Give one overall value for returns recorded in the second half of 2025 using paid unit prices.",
        VALUE + "r.return_date BETWEEN DATE '2025-07-01' AND DATE '2025-12-31'",
    ),
    "d1": (
        "Find the number of returns recorded at least 8 days after purchase.",
        "SELECT COUNT(r.return_id)" + DELAY + "r.return_date>=o.order_date+8",
    ),
    "d2": (
        "How many return records were filed exactly 5 days after the order date?",
        "SELECT COUNT(r.return_id)" + DELAY + "r.return_date=o.order_date+5",
    ),
    "d3": (
        "Count returns received more than 13 days after the original order.",
        "SELECT COUNT(r.return_id)" + DELAY + "r.return_date>o.order_date+13",
    ),
    "d4": (
        "How many returns happened fewer than 4 days after purchase, including the purchase date?",
        "SELECT COUNT(r.return_id)"
        + DELAY
        + "r.return_date>=o.order_date AND r.return_date<o.order_date+4",
    ),
    "c1": (
        "Among orders placed in the first half of 2025, what percentage were canceled?",
        PCT + "order_date BETWEEN DATE '2025-01-01' AND DATE '2025-06-30'",
    ),
    "c2": (
        "Find the cancellation percentage for orders dated January 10 through January 20, 2026 inclusive.",
        PCT + "order_date BETWEEN DATE '2026-01-10' AND DATE '2026-01-20'",
    ),
    "c3": (
        "What percent of orders placed during Q3 2026 were cancelled?",
        PCT + "order_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'",
    ),
    "c4": (
        "Report the percentage of cancelled orders among all orders placed in December 2025.",
        PCT + "order_date BETWEEN DATE '2025-12-01' AND DATE '2025-12-31'",
    ),
    "near1": (
        "Show return date and daily total returned value at paid prices for July 2025.",
        "SELECT r.return_date,SUM(i.unit_price*r.quantity) FROM returns r JOIN order_items i USING(order_item_id) WHERE r.return_date BETWEEN DATE '2025-07-01' AND DATE '2025-07-31' GROUP BY r.return_date",
    ),
    "near2": (
        "For each return reason show the reason and total value of returns at paid prices across all dates.",
        "SELECT r.reason,SUM(i.unit_price*r.quantity) FROM returns r JOIN order_items i USING(order_item_id) GROUP BY r.reason",
    ),
    "near3": (
        "How many distinct orders had returns over 10 days after the order date?",
        "SELECT COUNT(DISTINCT o.order_id)" + DELAY + "r.return_date>o.order_date+10",
    ),
    "near4": (
        "Count returns by reason more than 7 days after purchase. Give reason then count.",
        "SELECT r.reason, COUNT(*)"
        + DELAY
        + "r.return_date>o.order_date+7 GROUP BY r.reason",
    ),
    "near5": (
        "For each store with orders, give store ID and percentage of its orders cancelled across all dates.",
        "SELECT store_id,100.0*COUNT(*) FILTER(WHERE status='cancelled')/COUNT(*) FROM orders GROUP BY store_id",
    ),
    "near6": (
        "What percentage of all orders were not cancelled?",
        "SELECT AVG(CASE WHEN status='cancelled' THEN 0.0 ELSE 100.0 END) FROM orders",
    ),
    "other1": (
        "Count products in the Kitchen category with unit cost above 100.",
        "SELECT COUNT(*) FROM products WHERE category='Kitchen' AND unit_cost>100",
    ),
    "other2": (
        "How many different cities appear in the customer table?",
        "SELECT COUNT(DISTINCT city) FROM customers",
    ),
    "other3": (
        "How many promotions started in 2025?",
        "SELECT COUNT(*) FROM promotions WHERE start_date BETWEEN DATE '2025-01-01' AND DATE '2025-12-31'",
    ),
    "other4": (
        "Count orders with pending status placed in May 2026.",
        "SELECT COUNT(*) FROM orders WHERE status='pending' AND order_date BETWEEN DATE '2026-05-01' AND DATE '2026-05-31'",
    ),
    "other5": (
        "Find the maximum quantity on a single order item.",
        "SELECT MAX(quantity) FROM order_items",
    ),
    "other6": (
        "How many different customers placed orders at store 18?",
        "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE store_id=18",
    ),
}


def schedule(keys):
    for i, (cid, (q, sql)) in enumerate(CASES.items()):
        selected = memory.retrieve(q, keys)
        expected = FAMILY.get(cid[0])
        if selected != (expected if expected in keys else None):
            raise ValueError(f"Unexpected retrieval on {cid}")
        pair = [("baseline", None), ("memory", selected)]
        for arm, key in pair[:: (-1 if i % 2 else 1)]:
            yield cid, q, sql, key, arm


def summary(rows):
    for group in ("v", "d", "c", "near", "other"):
        print(
            {
                "v": "Returned value",
                "d": "Delay",
                "c": "Cancellations",
                "near": "Similar controls",
                "other": "Unrelated controls",
            }[group]
        )
        task291.summary([r for r in rows if r["id"].startswith(group)])
    print("All pairs")
    task291.summary(rows)


if __name__ == "__main__":
    task291.entry(schedule, summary, "292")
