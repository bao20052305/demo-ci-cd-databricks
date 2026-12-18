-- =====================================================================
-- GOLD: Materialized Views
-- Đơn CANCELLED không tính vào doanh thu / số đơn.
-- =====================================================================

CREATE OR REFRESH MATERIALIZED VIEW gold_sales_summary
COMMENT 'Tổng doanh thu và số lượng đơn hàng'
AS SELECT
  count_if(status <> 'CANCELLED')                                  AS total_orders,
  coalesce(sum(CASE WHEN status <> 'CANCELLED' THEN amount END), 0) AS total_revenue,
  count_if(status = 'CANCELLED')                                   AS cancelled_orders
FROM fact_orders;

CREATE OR REFRESH MATERIALIZED VIEW gold_revenue_by_customer
COMMENT 'Doanh thu theo khách hàng (thông tin khách hàng hiện hành)'
AS SELECT
  c.customer_id,
  c.name,
  c.city,
  count(o.order_id)            AS total_orders,
  coalesce(sum(o.amount), 0)   AS total_revenue
FROM dim_customers c
LEFT JOIN fact_orders o
  ON o.customer_id = c.customer_id
 AND o.status <> 'CANCELLED'
WHERE c.__END_AT IS NULL
GROUP BY c.customer_id, c.name, c.city;


CREATE OR REFRESH MATERIALIZED VIEW gold_daily_revenue
COMMENT 'Doanh thu theo ngày (không tính đơn CANCELLED)'
AS SELECT
  to_date(event_ts)          AS order_date,
  count(*)                   AS total_orders,
  coalesce(sum(amount), 0)   AS total_revenue
FROM fact_orders
WHERE status <> 'CANCELLED'
GROUP BY to_date(event_ts);