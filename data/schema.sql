CREATE TABLE regions (
    region_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE stores (
    store_id INTEGER PRIMARY KEY,
    region_id INTEGER NOT NULL REFERENCES regions(region_id),
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    opened_on DATE NOT NULL
);
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    city TEXT NOT NULL,
    segment TEXT,
    signup_date DATE NOT NULL
);
CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    list_price NUMERIC(10,2) NOT NULL CHECK (list_price > 0),
    unit_cost NUMERIC(10,2) NOT NULL CHECK (unit_cost >= 0)
);
CREATE TABLE promotions (
    promotion_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    discount_pct NUMERIC(5,2) NOT NULL CHECK (discount_pct BETWEEN 0 AND 100),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL CHECK (end_date >= start_date)
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    store_id INTEGER NOT NULL REFERENCES stores(store_id),
    order_date DATE NOT NULL CHECK (order_date BETWEEN DATE '2025-01-01' AND DATE '2026-11-30'),
    status TEXT NOT NULL CHECK (status IN ('completed','cancelled','pending')),
    promotion_id INTEGER REFERENCES promotions(promotion_id)
);
CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0)
);
CREATE TABLE returns (
    return_id INTEGER PRIMARY KEY,
    order_item_id INTEGER NOT NULL REFERENCES order_items(order_item_id),
    return_date DATE NOT NULL CHECK (return_date BETWEEN DATE '2025-01-01' AND DATE '2026-11-30'),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    reason TEXT NOT NULL
);
