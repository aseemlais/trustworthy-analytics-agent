"""Build local retail CSVs and report net revenue against the original sale month."""

import csv
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from random import Random

import duckdb

ROOT = Path(__file__).parent
START = date(2025, 1, 1)
END = date(2026, 11, 30)
CITIES = {
    "North": ["Delhi", "Jaipur", "Lucknow", "Chandigarh", "Agra"],
    "South": ["Chennai", "Bengaluru", "Kochi", "Hyderabad", "Mysuru"],
    "East": ["Kolkata", "Patna", "Ranchi", "Bhubaneswar", "Guwahati"],
    "West": ["Mumbai", "Pune", "Ahmedabad", "Surat", "Nashik"],
}


def ratio(numerator, denominator):
    return None if denominator == 0 else Decimal(numerator) / Decimal(denominator)


def schedule(rng, stores):
    # Allocate by cumulative integer weight so that quotas sum to exactly 50,000.
    slots = []
    for offset in range(23):
        year, month = 2025 + offset // 12, offset % 12 + 1
        days = monthrange(year, month)[1]
        for store, _, _, _, opened in stores:
            first = max(opened, date(year, month, 1))
            if first > date(year, month, days):
                continue
            weight = rng.randint(85, 115)
            if month in (10, 11):
                weight = weight * rng.randint(140, 225) // 100
            if store in (11, 12):
                weight *= 3
                if (year, month) == (2026, 11):
                    weight = 35
            available = days - first.day + 1
            slots.append((first, available, store, weight * available))
    total = sum(slot[-1] for slot in slots)
    cumulative = 0
    events = []
    for first, available, store, weight in slots:
        cumulative += weight
        count = cumulative * 50000 // total - len(events)
        for _ in range(count):
            events.append((first + timedelta(days=rng.randrange(available)), store))
    return sorted(events)


def generate(seed=42):
    rng = Random(seed)
    regions = list(enumerate(CITIES, 1))
    stores = []
    for region, name in regions:
        for branch in range(10):
            city = CITIES[name][branch % 5]
            opened = (
                START if branch == 0 else START + timedelta(days=rng.randint(1, 180))
            )
            stores.append(
                (len(stores) + 1, region, f"{city} {branch // 5 + 1}", city, opened)
            )
    cities = [s[3] for s in stores]
    missing = set(rng.sample(range(1, 8001), 400))
    customers = []
    for i in range(1, 8001):
        segment = (
            None if i in missing else rng.choice(["Consumer", "Business", "Premium"])
        )
        signup = START + timedelta(days=rng.randrange(651) if i > 500 else 0)
        customers.append((i, rng.choice(cities), segment, signup))
    by_signup = sorted(customers, key=lambda row: row[3])

    products = []
    for i in range(1, 301):
        category = rng.choice(["Apparel", "Home", "Kitchen", "Sports", "Stationery"])
        # Multiples of 20 paise keep even a 5% discount exact to the paisa.
        price = (
            Decimal(rng.randint(100, 2999))
            + Decimal(rng.choice([0, 0, 0, 20, 40, 60, 80])) / 100
        )
        products.append(
            (
                i,
                f"{category} {i}",
                category,
                price,
                price * rng.randrange(35, 71, 5) / 100,
            )
        )
    promotions = []
    for i in range(1, 31):
        start = START + timedelta(days=(i - 1) * 23)
        promotions.append(
            (
                i,
                f"Offer {i}",
                rng.choice([5, 10, 15, 20]),
                start,
                start + timedelta(days=13),
            )
        )

    orders, items, eligible = [], [], []
    # Random boundaries keep every basket nonempty and preserve the line total.
    cuts = [0, *sorted(rng.sample(range(1, 120000), 49999)), 120000]
    sizes = [end - start for start, end in pairwise(cuts)]
    active = 0
    for oid, (day, store) in enumerate(schedule(rng, stores), 1):
        while active < len(customers) and by_signup[active][3] <= day:
            active += 1
        customer = by_signup[rng.randrange(active)][0]
        roll = rng.randrange(100)
        status = "cancelled" if roll < 10 else "completed"
        age = (END - day).days
        if 10 <= roll < 10 + max(0, 7 - age) * 6:
            status = "pending"
        promo, discount = None, 0
        if rng.randrange(3) == 0:
            for pid, _, pct, start, end in promotions:
                if start <= day <= end:
                    promo, discount = pid, pct
                    break
        orders.append((oid, customer, store, day, status, promo))
        for product, _, _, price, _ in rng.sample(products, sizes[oid - 1]):
            qty = rng.randint(1, 4)
            items.append(
                (len(items) + 1, oid, product, qty, price * (100 - discount) / 100)
            )
            if status == "completed":
                eligible.append((len(items), day, qty))

    returns = []
    rng.shuffle(eligible)
    for item, day, qty in eligible:
        window = min(30, (END - day).days)
        total = rng.randint(1, qty)
        parts = [total]
        if total > 1 and window and len(returns) < 5999 and rng.randrange(5) == 0:
            first_qty = rng.randint(1, total - 1)
            parts = [first_qty, total - first_qty]
        offsets = sorted(rng.sample(range(window + 1), len(parts)))
        for offset, units in zip(offsets, parts):
            reason = rng.choice(["Damage", "Fit", "Changed mind"])
            returns.append(
                (len(returns) + 1, item, day + timedelta(days=offset), units, reason)
            )
        if len(returns) == 6000:
            break
    return {
        "regions": regions,
        "stores": stores,
        "customers": customers,
        "products": products,
        "promotions": promotions,
        "orders": orders,
        "order_items": items,
        "returns": returns,
    }


def load(db, folder, seed=42, *, generator=generate):
    folder.mkdir(parents=True, exist_ok=True)
    db.execute((ROOT / "schema.sql").read_text())
    for table, rows in generator(seed).items():
        path = folder / f"{table}.csv"
        columns = db.execute(f"SELECT * FROM {table} LIMIT 0").description
        with path.open("w", newline="", encoding="utf8") as out:
            writer = csv.writer(out)
            writer.writerow([column[0] for column in columns])
            writer.writerows(rows)
        db.execute(f"COPY {table} FROM ? (FORMAT CSV, HEADER TRUE)", [str(path)])
    db.execute((ROOT / "revenue.sql").read_text())


def report(db):
    for (table,) in db.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE' ORDER BY 1"
    ).fetchall():
        print(table, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    print("Month", *CITIES)
    monthly = {}
    for month, region, value in db.execute(
        "SELECT month_start,region,sum(net) FROM store_sales GROUP BY 1,2 ORDER BY 1,2"
    ).fetchall():
        monthly.setdefault(month, {})[region] = value
    for month, values in monthly.items():
        print(month.strftime("%Y-%m"), *(f"{values[r]:,.2f}" for r in CITIES))


if __name__ == "__main__":
    with duckdb.connect(":memory:") as db:
        load(db, ROOT / "generated")
        report(db)
