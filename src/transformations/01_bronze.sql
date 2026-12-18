-- =====================================================================
-- BRONZE: Auto Loader (read_files + STREAM) -> Streaming Table
-- landing_path được bundle truyền vào qua "configuration" của pipeline,
-- mỗi môi trường (dev / staging / prod) trỏ tới volume riêng.
-- Tên bảng KHÔNG ghi catalog/schema -> tạo trong catalog/schema của pipeline.
-- =====================================================================

CREATE OR REFRESH STREAMING TABLE bronze_customers
COMMENT 'Raw customer records + change events (CSV)'
AS SELECT
  *,
  _metadata.file_name  AS source_file,
  current_timestamp()  AS ingested_at
FROM STREAM read_files(
  '${landing_path}/customers',
  format      => 'csv',
  header      => true,
  schemaHints => 'customer_id STRING, updated_at TIMESTAMP'
);

CREATE OR REFRESH STREAMING TABLE bronze_orders
COMMENT 'Raw orders + order change events (JSON lines)'
AS SELECT
  *,
  _metadata.file_name  AS source_file,
  current_timestamp()  AS ingested_at
FROM STREAM read_files(
  '${landing_path}/orders',
  format      => 'json',
  schemaHints => 'order_id STRING, customer_id STRING, amount DECIMAL(12,2), status STRING, operation STRING, event_ts TIMESTAMP'
);
