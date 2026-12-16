CREATE TEMP VIEW store_sales AS
WITH refunds AS (
    SELECT order_item_id, sum(quantity) AS returned
    FROM returns GROUP BY order_item_id
)
SELECT CAST(date_trunc('month', o.order_date) AS DATE) AS month_start,
       r.name AS region, s.store_id, count(DISTINCT o.order_id) AS orders_count,
       sum(i.unit_price * (i.quantity - coalesce(f.returned, 0))) AS net
FROM orders o
JOIN stores s USING (store_id)
JOIN regions r USING (region_id)
JOIN order_items i USING (order_id)
LEFT JOIN refunds f USING (order_item_id)
WHERE o.status = 'completed'
GROUP BY 1, 2, 3;
