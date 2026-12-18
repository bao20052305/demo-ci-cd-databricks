-- =====================================================================
-- SILVER
--  1) Làm sạch + Expectations (streaming table)
--  2) AUTO CDC: customers -> SCD Type 2, orders -> SCD Type 1
--  Lưu ý: điều kiện "operation = 'DELETE' OR ..." để sự kiện xóa
--  (chỉ có key) không bị expectation loại bỏ.
-- =====================================================================

-- ---------- CUSTOMERS: làm sạch ----------
CREATE OR REFRESH STREAMING TABLE silver_customers_clean (
  CONSTRAINT valid_customer_id EXPECT (customer_id IS NOT NULL)                         ON VIOLATION DROP ROW,
  CONSTRAINT valid_operation   EXPECT (operation IN ('INSERT','UPDATE','DELETE'))       ON VIOLATION DROP ROW,
  CONSTRAINT valid_email       EXPECT (operation = 'DELETE' OR email LIKE '%_@_%._%')   ON VIOLATION DROP ROW
)
COMMENT 'Customer change events sau khi làm sạch'
AS SELECT
  customer_id,
  trim(name)        AS name,
  lower(trim(email)) AS email,
  trim(city)        AS city,
  upper(operation)  AS operation,
  updated_at
FROM STREAM(bronze_customers);

-- ---------- ORDERS: làm sạch ----------
CREATE OR REFRESH STREAMING TABLE silver_orders_clean (
  CONSTRAINT valid_order_id    EXPECT (order_id IS NOT NULL)                                                       ON VIOLATION DROP ROW,
  CONSTRAINT valid_operation   EXPECT (operation IN ('INSERT','UPDATE','DELETE'))                                  ON VIOLATION DROP ROW,
  CONSTRAINT valid_customer    EXPECT (operation = 'DELETE' OR customer_id IS NOT NULL)                            ON VIOLATION DROP ROW,
  CONSTRAINT valid_amount      EXPECT (operation = 'DELETE' OR (amount IS NOT NULL AND amount > 0))                ON VIOLATION DROP ROW,
  CONSTRAINT valid_status      EXPECT (operation = 'DELETE' OR status IN ('PLACED','SHIPPED','DELIVERED','CANCELLED')) ON VIOLATION DROP ROW,
  -- mức WARN: vẫn giữ dòng, chỉ ghi nhận metrics
  CONSTRAINT suspicious_amount EXPECT (operation = 'DELETE' OR amount <= 10000000)
)
COMMENT 'Order change events sau khi làm sạch'
AS SELECT
  order_id,
  customer_id,
  amount,
  upper(status)    AS status,
  upper(operation) AS operation,
  event_ts
FROM STREAM(bronze_orders);

-- ---------- ORDERS: bảng cách ly (quarantine) để quan sát dữ liệu lỗi ----------
CREATE OR REFRESH STREAMING TABLE silver_orders_quarantine
COMMENT 'Các order event vi phạm rule DROP (để demo Data Quality)'
AS SELECT *
FROM STREAM(bronze_orders)
WHERE NOT coalesce(
        order_id IS NOT NULL
    AND upper(operation) IN ('INSERT','UPDATE','DELETE')
    AND (upper(operation) = 'DELETE' OR (
             customer_id IS NOT NULL
         AND amount IS NOT NULL AND amount > 0
         AND upper(status) IN ('PLACED','SHIPPED','DELIVERED','CANCELLED'))),
    false);

-- ---------- AUTO CDC: customers -> SCD TYPE 2 ----------
CREATE OR REFRESH STREAMING TABLE dim_customers
COMMENT 'Customer dimension - SCD Type 2 (giữ lịch sử)';

CREATE FLOW customers_cdc_flow AS AUTO CDC INTO dim_customers
FROM STREAM(silver_customers_clean)
KEYS (customer_id)
APPLY AS DELETE WHEN operation = 'DELETE'
SEQUENCE BY updated_at
COLUMNS * EXCEPT (operation)
STORED AS SCD TYPE 2;

-- ---------- AUTO CDC: orders -> SCD TYPE 1 ----------
CREATE OR REFRESH STREAMING TABLE fact_orders
COMMENT 'Orders - SCD Type 1 (luôn là trạng thái mới nhất)';

CREATE FLOW orders_cdc_flow AS AUTO CDC INTO fact_orders
FROM STREAM(silver_orders_clean)
KEYS (order_id)
APPLY AS DELETE WHEN operation = 'DELETE'
SEQUENCE BY event_ts
COLUMNS * EXCEPT (operation)
STORED AS SCD TYPE 1;
