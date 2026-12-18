"""Kết quả mong đợi sau từng bước demo (đã tính bằng mô phỏng logic AUTO CDC).

Mỗi bước: thư mục dữ liệu cần upload, có full refresh hay không, và các con số
phải khớp sau khi pipeline chạy xong.
"""

STEPS = [
    {
        "name": "1. Initial load",
        "dir": "step1_initial_load",
        "full_refresh": True,
        "expect": {
            "bronze_customers": 5, "dim_customers_all": 5, "dim_customers_current": 5,
            "bronze_orders": 6, "silver_orders_quarantine": 0, "fact_orders": 6,
            "total_orders": 6, "total_revenue": 2540000, "cancelled_orders": 0,
        },
    },
    {
        "name": "2. Incremental load",
        "dir": "step2_incremental",
        "expect": {
            "bronze_customers": 7, "dim_customers_all": 7, "dim_customers_current": 7,
            "bronze_orders": 9, "fact_orders": 9,
            "total_orders": 9, "total_revenue": 3780000, "cancelled_orders": 0,
        },
    },
    {
        "name": "3. CDC update customers (SCD2)",
        "dir": "step3_cdc_update_customers",
        "expect": {
            "bronze_customers": 9, "dim_customers_all": 9, "dim_customers_current": 7,
            "c002_versions": 2, "c002_current_city": "Da Nang",
        },
    },
    {
        "name": "4. CDC update orders (SCD1)",
        "dir": "step4_cdc_update_orders",
        "expect": {
            "bronze_orders": 13, "fact_orders": 9,
            "o1001_status": "SHIPPED", "o1004_amount": 520000,
            "total_orders": 8, "total_revenue": 3590000, "cancelled_orders": 1,
        },
    },
    {
        "name": "4b. Late out-of-order event",
        "dir": "step4b_late_event",
        "expect": {"bronze_orders": 14, "fact_orders": 9, "o1001_status": "SHIPPED"},
    },
    {
        "name": "5. CDC delete",
        "dir": "step5_cdc_delete",
        "expect": {
            "bronze_customers": 10, "dim_customers_all": 9, "dim_customers_current": 6,
            "bronze_orders": 15, "fact_orders": 8, "o1003_rows": 0, "c007_closed": 1,
            "total_orders": 7, "total_revenue": 3510000, "cancelled_orders": 1,
        },
    },
    {
        "name": "6. Data quality",
        "dir": "step6_data_quality",
        "expect": {
            "bronze_customers": 13, "silver_customers_clean": 11,
            "dim_customers_all": 10, "dim_customers_current": 7,
            "bronze_orders": 21, "silver_orders_clean": 17, "silver_orders_quarantine": 4,
            "fact_orders": 10,
            "total_orders": 9, "total_revenue": 18890000, "cancelled_orders": 1,
        },
    },
]

# Câu SQL cho từng chỉ số (tên bảng ngắn, chạy trong catalog/schema của môi trường)
METRICS = {
    "bronze_customers": "SELECT count(*) FROM bronze_customers",
    "silver_customers_clean": "SELECT count(*) FROM silver_customers_clean",
    "dim_customers_all": "SELECT count(*) FROM dim_customers",
    "dim_customers_current": "SELECT count(*) FROM dim_customers WHERE __END_AT IS NULL",
    "bronze_orders": "SELECT count(*) FROM bronze_orders",
    "silver_orders_clean": "SELECT count(*) FROM silver_orders_clean",
    "silver_orders_quarantine": "SELECT count(*) FROM silver_orders_quarantine",
    "fact_orders": "SELECT count(*) FROM fact_orders",
    "total_orders": "SELECT total_orders FROM gold_sales_summary",
    "total_revenue": "SELECT CAST(total_revenue AS BIGINT) FROM gold_sales_summary",
    "cancelled_orders": "SELECT cancelled_orders FROM gold_sales_summary",
    "c002_versions": "SELECT count(*) FROM dim_customers WHERE customer_id = 'C002'",
    "c002_current_city": "SELECT city FROM dim_customers WHERE customer_id = 'C002' AND __END_AT IS NULL",
    "o1001_status": "SELECT status FROM fact_orders WHERE order_id = 'O1001'",
    "o1004_amount": "SELECT CAST(amount AS BIGINT) FROM fact_orders WHERE order_id = 'O1004'",
    "o1003_rows": "SELECT count(*) FROM fact_orders WHERE order_id = 'O1003'",
    "c007_closed": "SELECT count(*) FROM dim_customers WHERE customer_id = 'C007' AND __END_AT IS NOT NULL",
}
