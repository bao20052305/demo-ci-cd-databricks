# CI/CD cho pipeline E-Commerce SDP với Declarative Automation Bundles + GitHub Actions

## 1. Bức tranh tổng thể

```
 máy bạn (dev)                     GitHub                                   Databricks (1 workspace, 1 catalog)
 ─────────────                     ──────                                   ───────────────────────────────────
 sửa code
 databricks bundle deploy -t dev ─────────────────────────────────────────► schema dev_<user>_ecommerce  ([dev] pipeline)
 git push nhánh feature
         │
         ▼
 Pull Request ──► CI (ci.yml)
                   ├─ validate staging + prod
                   ├─ plan prod (xem trước thay đổi)
                   └─ deploy -t staging ──────────────────────────────────► schema ecommerce_staging
                      chạy 7 bước demo + kiểm tra số liệu ◄───────────────  (upload data, run pipeline, query)
         │  (CI xanh + review)
         ▼
 Merge vào main ──► CD (cd.yml) ── (duyệt tay nếu bật) ── deploy -t prod ─► schema ecommerce_prod (job chạy 6h sáng)
```

| Target | Khi nào deploy | Ai deploy | Schema | Lịch chạy job |
|---|---|---|---|---|
| `dev` | Khi bạn đang phát triển | Bạn, từ máy cá nhân | `dev_<user>_ecommerce` (tự thêm tiền tố) | Tạm dừng |
| `staging` | Mỗi Pull Request | GitHub Actions (service principal) | `ecommerce_staging` | Tạm dừng, chỉ CI gọi |
| `prod` | Khi merge vào `main` | GitHub Actions (service principal) | `ecommerce_prod` | 6:00 sáng mỗi ngày |

Cả 3 môi trường dùng chung catalog `demo_declarative_pipeline` và tách nhau bằng schema. Bundle **tự tạo** schema, volume `raw`, pipeline và job cho từng môi trường.

## 2. Cấu trúc repo

```
ecommerce-sdp/
├── databricks.yml                     ← bundle: biến + 3 target
├── resources/
│   ├── ecommerce.storage.yml          ← schema + volume "raw"
│   ├── ecommerce.pipeline.yml         ← pipeline SDP (landing_path tự trỏ đúng volume từng môi trường)
│   └── ecommerce.job.yml              ← job chạy pipeline hằng ngày
├── src/transformations/               ← 01_bronze.sql, 02_silver.sql, 03_gold.sql
├── data/step1_.../ ... step6_.../     ← dữ liệu test (KHÔNG sync lên workspace)
├── tests/integration/
│   ├── expected.py                    ← kết quả mong đợi sau từng bước
│   ├── run_scenarios.py               ← upload → run pipeline → query → so sánh
│   └── requirements.txt
└── .github/workflows/
    ├── ci.yml                         ← Pull Request
    └── cd.yml                         ← merge vào main
```

## 3. Thiết lập một lần

### 3.1 Sửa thông tin trong `databricks.yml`

- Thay cả 3 chỗ `https://<your-workspace>.cloud.databricks.com` bằng URL workspace của bạn (copy từ thanh địa chỉ trình duyệt, chỉ lấy phần `https://...com`).
- Thay `your.email@example.com` bằng email nhận cảnh báo khi job lỗi.

### 3.2 Tạo service principal cho GitHub Actions

CI/CD **không** nên dùng tài khoản cá nhân. Hãy tạo một "tài khoản máy" riêng:

1. **Settings → Identity and access → Service principals → Add service principal** → đặt tên `github-cicd`.
2. Mở service principal vừa tạo → tab **Secrets** → **Generate secret**. Lưu lại **Client ID** và **Secret**. Secret chỉ hiển thị một lần.
3. Cấp quyền trong SQL editor:
   ```sql
   -- Cho phép tạo schema trong catalog (bundle sẽ tạo ecommerce_staging, ecommerce_prod)
   GRANT USE CATALOG, CREATE SCHEMA ON CATALOG demo_declarative_pipeline TO `<client-id-của-service-principal>`;
   ```
4. **SQL Warehouses → chọn warehouse (ví dụ Serverless Starter Warehouse) → Permissions** → thêm service principal với quyền **Can use**. Integration test dùng warehouse này để chạy các câu kiểm tra.
5. Copy **ID của warehouse**: mở warehouse → **Connection details**, lấy phần cuối của *HTTP path*, ví dụ `/sql/1.0/warehouses/`**`abc123def456`**.

> **Nếu workspace không cho tạo service principal** (một số gói miễn phí giới hạn tính năng này): tạo **Personal Access Token** (Settings → Developer → Access tokens). Lưu token vào secret `DATABRICKS_TOKEN`, rồi trong 2 file workflow thay 2 dòng `DATABRICKS_CLIENT_ID` và `DATABRICKS_CLIENT_SECRET` bằng `DATABRICKS_TOKEN: ${{ secrets.DATABRICKS_TOKEN }}`. Cách này chỉ nên dùng khi học.

### 3.3 Tạo repo GitHub và đẩy code lên

```bash
cd ecommerce-sdp
git init -b main
git add .
git commit -m "Initial E-commerce SDP bundle with CI/CD"
git remote add origin https://github.com/<user>/ecommerce-sdp.git
git push -u origin main
```

### 3.4 Khai báo secrets và variables trên GitHub

Repo → **Settings → Secrets and variables → Actions**:

| Loại | Tên | Giá trị |
|---|---|---|
| Secret | `DATABRICKS_HOST` | `https://<your-workspace>.cloud.databricks.com` |
| Secret | `DATABRICKS_CLIENT_ID` | Client ID của service principal |
| Secret | `DATABRICKS_CLIENT_SECRET` | Secret của service principal |
| Variable | `DATABRICKS_WAREHOUSE_ID` | ID warehouse ở bước 3.2.5 |

### 3.5 Tạo Environments (khuyến nghị)

Repo → **Settings → Environments**:
- `staging`: không cần cấu hình gì thêm.
- `production`: bật **Required reviewers** và chọn chính bạn. Khi đó mỗi lần CD chạy sẽ **chờ bạn bấm Approve** rồi mới deploy lên prod.

### 3.6 Bảo vệ nhánh `main` (khuyến nghị)

**Settings → Branches → Add rule** cho `main`:
- ✅ Require a pull request before merging
- ✅ Require status checks to pass: chọn `Validate bundle` và `Deploy staging + integration test`

Với cấu hình này, **không ai merge được** code làm hỏng pipeline.

## 4. Quy trình làm việc hằng ngày

### 4.1 Phát triển trên môi trường dev (máy cá nhân)

```bash
# Cài CLI (1 lần): https://docs.databricks.com/dev-tools/cli/install
databricks auth login --host https://<your-workspace>.cloud.databricks.com

git checkout -b feature/add-daily-revenue
# ... sửa src/transformations/03_gold.sql ...

databricks bundle validate            # mặc định target dev
databricks bundle deploy              # tạo/cập nhật [dev <tên bạn>] ecommerce_pipeline_dev
```
Sau đó upload dữ liệu vào volume `dev_<user>_ecommerce.raw`, chạy pipeline trên UI và kiểm tra như bài demo.

### 4.2 Mở Pull Request

```bash
git add . && git commit -m "Add daily revenue MV"
git push -u origin feature/add-daily-revenue
```
Mở PR vào `main` trên GitHub. CI tự chạy:

1. **Validate bundle**: kiểm tra cấu hình của staging và prod. Bước **Plan prod** in ra những gì sẽ được tạo, sửa hoặc xóa ở production, để reviewer xem trước.
2. **Deploy staging + integration test** (khoảng 15–30 phút):
   - `bundle deploy -t staging` tạo hoặc cập nhật schema, volume, pipeline và job ở staging.
   - `run_scenarios.py` dọn volume, rồi chạy lần lượt 7 bước: upload file → chạy pipeline → kiểm tra số liệu.
   - Log ví dụ:
     ```
     === 4. CDC update orders (SCD1) ===
       upload step4_cdc_update_orders/orders/orders_04_update.json -> /Volumes/.../raw/orders/...
       pipeline COMPLETED
       [PASS] bronze_orders: expected=13 actual=13
       [PASS] fact_orders: expected=9 actual=9
       [PASS] o1001_status: expected=SHIPPED actual=SHIPPED
       [PASS] total_revenue: expected=3590000 actual=3590000
     ```
   - Chỉ cần một kiểm tra FAIL là job đỏ và PR không merge được.

### 4.3 Merge → deploy production

Merge PR → **CD** chạy → (nếu bật Required reviewers) bạn bấm **Review deployments → Approve** → `bundle deploy -t prod`. Pipeline và job ở `ecommerce_prod` được cập nhật. Job sẽ chạy lúc 6:00 sáng hằng ngày.

> Dữ liệu thật của production được đưa vào volume `ecommerce_prod.raw` bởi hệ thống nguồn. CD chỉ deploy **code và cấu hình**, không đụng vào dữ liệu.

## 5. Một vài điểm hay hỏi

**Tại sao test chạy trên staging chứ không chạy trên prod?** Integration test **dọn sạch volume và full refresh** để chạy lại từ đầu. Làm vậy trên prod sẽ mất dữ liệu thật.

**Tại sao đặt `concurrency` trong workflow?** Hai PR cùng chạy trên staging sẽ đè dữ liệu của nhau. `concurrency: databricks-staging` buộc các lần chạy phải xếp hàng chờ nhau.

**Muốn thêm một tình huống test mới?** Thêm thư mục `data/step7_.../` và thêm một phần tử vào `STEPS` trong `expected.py`. Nếu cần chỉ số mới, thêm câu SQL vào `METRICS`.

**Muốn xóa toàn bộ một môi trường?**
```bash
databricks bundle destroy -t staging
```
Lệnh này xóa pipeline, job, schema và volume mà bundle đã tạo cho target đó.

**Deploy staging hoặc prod từ máy cá nhân bị lỗi `run_as` hoặc `permissions`?** Target ở chế độ `mode: production` yêu cầu deploy bằng service principal (hoặc phải khai báo `run_as`). Đây là cơ chế bảo vệ có chủ đích: production chỉ nên được deploy từ CI/CD.

## 6. Khắc phục lỗi thường gặp

| Lỗi | Nguyên nhân / cách sửa |
|---|---|
| `PERMISSION_DENIED ... CREATE SCHEMA` | Chưa chạy lệnh GRANT ở bước 3.2.3 cho service principal |
| `jq: ... null` khi lấy pipeline id | Bước deploy chưa thành công. Xem log của bước *Deploy bundle to staging* |
| SQL lỗi `warehouse ... does not exist` hoặc không có quyền | Sai `DATABRICKS_WAREHOUSE_ID`, hoặc service principal chưa có quyền **Can use** trên warehouse |
| Pipeline FAILED ở bước 1 với lỗi đường dẫn không tồn tại | Volume chưa có thư mục. Script đã tự tạo, nên hãy kiểm tra lại quyền ghi vào volume |
| Số liệu lệch ở bước 6 | Xem bảng `silver_orders_quarantine` và tab *Data quality* của pipeline staging |
| `bundle plan` báo không có lệnh | CLI cũ. Action `databricks/setup-cli@main` luôn cài bản mới nhất, nên hãy kiểm tra lại bước setup-cli |
