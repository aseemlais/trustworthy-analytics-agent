from decimal import Decimal

import duckdb
import pytest
from data.generate import load, ratio


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    folder = tmp_path_factory.mktemp("retail")
    with duckdb.connect(":memory:") as db:
        load(db, folder)
        yield db, folder


def test_reproducible(dataset, tmp_path):
    db, folder = dataset
    with duckdb.connect(":memory:") as other:
        load(other, tmp_path, seed=42)
    counts = {
        "regions": 4,
        "stores": 40,
        "customers": 8000,
        "products": 300,
        "promotions": 30,
        "orders": 50000,
        "order_items": 120000,
        "returns": 6000,
    }
    for table, count in counts.items():
        assert db.execute(f"select count(*) from {table}").fetchone() == (count,)
        name = f"{table}.csv"
        assert (folder / name).read_bytes() == (tmp_path / name).read_bytes()


def test_money(dataset):
    db, _ = dataset
    types = db.execute("""SELECT data_type FROM information_schema.columns
        WHERE column_name IN ('unit_cost','unit_price','list_price')""").fetchall()
    assert types == [("DECIMAL(10,2)",)] * 3
    assert ratio(1, 0) is None
    assert ratio(1, 8) == Decimal("0.125")
    assert not db.execute("""SELECT order_item_id FROM order_items
        JOIN products USING(product_id) JOIN orders USING(order_id)
        LEFT JOIN promotions USING(promotion_id)
        WHERE unit_price*100 <> list_price*(100-coalesce(discount_pct,0))""").fetchall()


def test_dates_and_quantities(dataset):
    db, _ = dataset
    assert not db.execute("""SELECT order_id FROM orders
        JOIN stores USING(store_id) JOIN customers USING(customer_id)
        LEFT JOIN promotions USING(promotion_id)
        WHERE order_date < signup_date OR order_date < opened_on
        OR (orders.promotion_id IS NOT NULL AND order_date NOT BETWEEN start_date AND end_date)
        OR order_date NOT BETWEEN '2025-01-01' AND '2026-11-30'""").fetchall()
    assert db.execute("SELECT count(distinct promotion_id) FROM orders").fetchone() == (
        30,
    )
    assert not db.execute("""SELECT order_item_id FROM returns r
        JOIN order_items i USING(order_item_id) JOIN orders USING(order_id)
        GROUP BY order_item_id, i.quantity, status, order_date
        HAVING status <> 'completed' OR min(return_date)<order_date
        OR max(return_date)>'2026-11-30' OR min(r.quantity)<1 OR sum(r.quantity)>i.quantity""").fetchall()


def test_segments_and_revenue(dataset):
    db, _ = dataset
    assert db.execute(
        "SELECT count(*) FROM customers WHERE segment IS NULL"
    ).fetchone() == (400,)
    gross, cancelled = db.execute("""SELECT
        sum(quantity*unit_price) FILTER (WHERE status='completed'),
        sum(quantity*unit_price) FILTER (WHERE status='cancelled')
        FROM orders JOIN order_items USING(order_id)""").fetchone()
    refunds = db.execute("""SELECT sum(r.quantity*unit_price) FROM returns r
        JOIN order_items USING(order_item_id)""").fetchone()[0]
    assert ratio(cancelled, gross) > Decimal("0.05")
    assert ratio(refunds, gross) > Decimal("0.01")
    assert db.execute("SELECT sum(net) FROM store_sales").fetchone() == (
        gross - refunds,
    )


def test_festive_peaks(dataset):
    db, _ = dataset
    rows = db.execute("""WITH sales AS (
        SELECT region, year(month_start) AS yr, month(month_start) AS m, sum(net) AS revenue
        FROM store_sales WHERE region <> 'South' GROUP BY 1,2,3)
        SELECT region,yr FROM sales GROUP BY region,yr
        HAVING count(*) FILTER (WHERE m IN (10,11))=2 AND
        min(revenue) FILTER (WHERE m IN (10,11)) > max(revenue) FILTER (WHERE m NOT IN (10,11))""").fetchall()
    assert len(rows) == 6


def test_south_decline(dataset):
    db, _ = dataset
    rows = db.execute("""SELECT a.store_id,a.orders_count-b.orders_count,a.net-b.net
        FROM store_sales a JOIN store_sales b USING(store_id)
        WHERE a.region='South' AND a.month_start='2026-10-01' AND b.month_start='2026-11-01'""").fetchall()
    drivers = [row for row in rows if row[0] in (11, 12)]
    assert len(rows) == 10 and len(drivers) == 2
    assert all(count > 0 and loss > 0 for _, count, loss in drivers)
    assert 0 < sum(row[2] for row in rows) < 2 * sum(row[2] for row in drivers)


def test_store_openings_and_pending_window(dataset):
    db, _ = dataset
    assert db.execute("SELECT count(DISTINCT opened_on) FROM stores").fetchone()[0] > 20
    assert db.execute("""
        SELECT count(*) > 0 AND min(order_date) >= DATE '2026-11-24'
        FROM orders WHERE status='pending'
    """).fetchone()[0]


def test_baskets_and_fractional_prices(dataset):
    db, _ = dataset
    assert db.execute("""
        SELECT count(*) = 50000 AND min(n) = 1 AND max(n) > 4
        FROM (SELECT order_id, count(*) n FROM order_items GROUP BY order_id)
    """).fetchone()[0]
    assert db.execute("""
        SELECT count(DISTINCT list_price % 1) > 1 FROM products
    """).fetchone()[0]


def test_split_returns(dataset):
    db, _ = dataset
    assert db.execute("""
        SELECT count(*) > 0 AND bool_and(events = dates) FROM (
            SELECT order_item_id, count(*) events, count(DISTINCT return_date) dates
            FROM returns GROUP BY order_item_id HAVING count(*) > 1
        )
    """).fetchone()[0]
