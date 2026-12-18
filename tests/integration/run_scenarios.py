"""Integration test: chạy lại 7 bước demo trên môi trường staging đã deploy.

Với mỗi bước:
  1. upload file của bước đó vào volume  /Volumes/<catalog>/<schema>/raw/{customers,orders}
  2. chạy 1 update của pipeline (bước 1 là full refresh)
  3. chạy các câu SQL kiểm tra trên SQL warehouse và so với expected.py

Biến môi trường cần có:
  DATABRICKS_HOST, DATABRICKS_CLIENT_ID, DATABRICKS_CLIENT_SECRET (hoặc DATABRICKS_TOKEN)
  DATABRICKS_WAREHOUSE_ID   ID của SQL warehouse dùng để chạy câu kiểm tra
  PIPELINE_ID               lấy từ `databricks bundle summary`
  IT_CATALOG, IT_SCHEMA     catalog/schema của môi trường staging

Exit code 0 = tất cả bước pass, 1 = có bước fail.
"""
import os
import sys
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.sql import StatementState

sys.path.insert(0, str(Path(__file__).parent))
from expected import METRICS, STEPS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"

CATALOG = os.environ["IT_CATALOG"]
SCHEMA = os.environ["IT_SCHEMA"]
PIPELINE_ID = os.environ["PIPELINE_ID"]
WAREHOUSE_ID = os.environ["DATABRICKS_WAREHOUSE_ID"]
VOLUME = f"/Volumes/{CATALOG}/{SCHEMA}/raw"

w = WorkspaceClient()


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- volume
def clean_volume() -> None:
    """Xóa toàn bộ file cũ trong customers/ và orders/ để chạy lại từ đầu."""
    for sub in ("customers", "orders"):
        path = f"{VOLUME}/{sub}"
        try:
            entries = list(w.files.list_directory_contents(path))
        except NotFound:
            entries = []
        for e in entries:
            if not e.is_directory:
                w.files.delete(e.path)
        w.files.create_directory(path)
    log(f"Đã dọn sạch {VOLUME}")


def upload_step(step_dir: str) -> None:
    src = DATA_DIR / step_dir
    for f in sorted(src.rglob("*")):
        if f.is_file():
            sub = f.parent.name                     # customers | orders
            target = f"{VOLUME}/{sub}/{f.name}"
            with open(f, "rb") as fh:
                w.files.upload(target, fh, overwrite=True)
            log(f"  upload {f.relative_to(DATA_DIR)} -> {target}")


# ---------------------------------------------------------------- pipeline
def run_pipeline(full_refresh: bool, timeout_s: int = 1800) -> None:
    upd = w.pipelines.start_update(pipeline_id=PIPELINE_ID, full_refresh=full_refresh)
    log(f"  pipeline update {upd.update_id} (full_refresh={full_refresh})")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        info = w.pipelines.get_update(PIPELINE_ID, upd.update_id).update
        state = info.state.value if info and info.state else "CREATED"
        if state == "COMPLETED":
            log("  pipeline COMPLETED")
            return
        if state in ("FAILED", "CANCELED"):
            raise RuntimeError(f"Pipeline update {upd.update_id} kết thúc với trạng thái {state}")
        time.sleep(15)
    raise TimeoutError("Pipeline update quá thời gian chờ")


# ---------------------------------------------------------------- SQL
def query_scalar(sql: str):
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=sql,
        catalog=CATALOG, schema=SCHEMA, wait_timeout="50s",
    )
    while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        resp = w.statement_execution.get_statement(resp.statement_id)
    if resp.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"SQL lỗi: {sql}\n{resp.status.error}")
    rows = resp.result.data_array if resp.result else None
    return rows[0][0] if rows else None


def normalize(v):
    if v is None:
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return v


# ---------------------------------------------------------------- main
def main() -> int:
    log(f"Môi trường: {CATALOG}.{SCHEMA}  pipeline={PIPELINE_ID}")
    clean_volume()
    failures = []

    for step in STEPS:
        log(f"\n=== {step['name']} ===")
        upload_step(step["dir"])
        run_pipeline(full_refresh=step.get("full_refresh", False))

        for metric, expected in step["expect"].items():
            actual = normalize(query_scalar(METRICS[metric]))
            ok = actual == expected
            log(f"  [{'PASS' if ok else 'FAIL'}] {metric}: expected={expected} actual={actual}")
            if not ok:
                failures.append(f"{step['name']} / {metric}: expected={expected} actual={actual}")

    log("\n================ KẾT QUẢ ================")
    if failures:
        log(f"{len(failures)} kiểm tra FAIL:")
        for f in failures:
            log(f"  - {f}")
        return 1
    log("Tất cả kiểm tra PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
