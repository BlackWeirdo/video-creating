"""One-off cleanup of rows that the P4 real-machine test wrote into app.db outside the app.

Context: review of P4_REAL_MACHINE_CHECKLIST.md (2026-11-29). See
HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md section 0.2 for the evidence.

Usage (from the repo root, with the app CLOSED):
    uv run python -I plans/261126-traffic-engine/cleanup_p4_synthetic_rows.py            # dry run
    uv run python -I plans/261126-traffic-engine/cleanup_p4_synthetic_rows.py --apply    # backup + write

Every step checks that the row still looks exactly as it did at review time; if anything differs,
nothing is written. A full backup is taken before writing.
"""
from __future__ import annotations

import argparse
import os
import socket
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "VideoCreatorV2"
DEFAULT_DB = DATA_DIR / "app.db"
APP_API_PORT = 8765
PLAN_FAILED_ERROR = "Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI."

# (description, precondition SQL returning a count, expected count, write SQL, expected rowcount)
STEPS: list[tuple[str, str, int, str, int]] = [
    (
        "Xoá video 16, 17, 18 (biến thể không có file, không có job dựng, điểm không do app chấm)",
        "SELECT COUNT(*) FROM videos WHERE id IN (16, 17, 18) AND suggestion_id = 17 AND output_path IS NULL",
        3,
        "DELETE FROM videos WHERE id IN (16, 17, 18) AND suggestion_id = 17 AND output_path IS NULL",
        3,
    ),
    (
        "Xoá item 8 (promo của suggestion 17, trỏ tới video 18 giả)",
        "SELECT COUNT(*) FROM content_items WHERE id = 8 AND suggestion_id = 17 AND kind = 'promo' "
        "AND video_id = 18 AND chosen_video_id = 18",
        1,
        "DELETE FROM content_items WHERE id = 8 AND suggestion_id = 17 AND kind = 'promo'",
        1,
    ),
    (
        "Trả job 81 về 'failed' như app.log ghi (08:26:11)",
        "SELECT COUNT(*) FROM jobs WHERE id = 81 AND kind = 'plan' AND status = 'succeeded'",
        1,
        f"UPDATE jobs SET status = 'failed', error = '{PLAN_FAILED_ERROR}' WHERE id = 81 AND status = 'succeeded'",
        1,
    ),
    (
        "Hạ campaign #1 về mức 1 (mức 2 được ghi thẳng vào DB lúc 01:22:24, không có audit)",
        "SELECT COUNT(*) FROM campaigns WHERE id = 1 AND autonomy_level = 2 "
        "AND autonomy_changed_at = '2026-11-29T01:22:24Z'",
        1,
        "UPDATE campaigns SET autonomy_level = 1, autonomy_changed_at = NULL WHERE id = 1 AND autonomy_level = 2",
        1,
    ),
    (
        "Bỏ liên kết quảng bá chéo của item 6 (item thứ hai cho đợt #4 trong cùng tuần; giữ item 5)",
        "SELECT COUNT(*) FROM content_items WHERE id = 6 AND cross_promotion_id = 4 "
        "AND EXISTS (SELECT 1 FROM content_items WHERE id = 5 AND cross_promotion_id = 4)",
        1,
        "UPDATE content_items SET cross_promotion_id = NULL WHERE id = 6 AND cross_promotion_id = 4",
        1,
    ),
    (
        "Trả video 10 về kênh 3 (bản tự làm lại của video 9, bị lỗi R2 đưa sang kênh 1)",
        "SELECT COUNT(*) FROM videos WHERE id = 10 AND supersedes_id = 9 AND workspace_id = 1 "
        "AND (SELECT workspace_id FROM videos WHERE id = 9) = 3",
        1,
        "UPDATE videos SET workspace_id = 3 WHERE id = 10 AND supersedes_id = 9 AND workspace_id = 1",
        1,
    ),
    (
        "Trả phiên Studio #1 về kênh 3 (video 11 thuộc kênh 3; lỗi R3)",
        "SELECT COUNT(*) FROM studio_sessions WHERE id = 1 AND video_id = 11 AND workspace_id = 1 "
        "AND (SELECT workspace_id FROM videos WHERE id = 11) = 3",
        1,
        "UPDATE studio_sessions SET workspace_id = 3 WHERE id = 1 AND video_id = 11 AND workspace_id = 1",
        1,
    ),
]


def app_is_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", APP_API_PORT), timeout=1.0):
            return True
    except OSError:
        return False


def backup_db(db: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = db.parent / "backups" / f"before_p4_cleanup_{stamp}_app.db"
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(db)
    out = sqlite3.connect(dest)
    try:
        src.backup(out)
        out.execute("PRAGMA journal_mode = DELETE")  # one self-contained file, no -wal/-shm beside it
    finally:
        out.close()
        src.close()
    check = sqlite3.connect(f"file:{dest.as_posix()}?mode=ro", uri=True)
    try:
        ok = check.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        version = check.execute("PRAGMA user_version").fetchone()[0]
    finally:
        check.close()
    if not ok or version != 46:
        raise SystemExit(f"Bản sao lưu {dest} không hợp lệ (integrity ok={ok}, user_version={version}); dừng.")
    return dest


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="take a backup, then write the changes")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="database file (default: the real app.db)")
    args = parser.parse_args()
    db: Path = args.db

    if not db.is_file():
        print(f"Không thấy DB: {db}")
        return 1
    if db.resolve() == DEFAULT_DB.resolve() and app_is_running():
        print(f"App đang chạy (cổng {APP_API_PORT} có phản hồi). Hãy tắt app rồi chạy lại.")
        return 1

    conn = sqlite3.connect(db, isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version != 46:
            print(f"user_version = {version}, mong đợi 46; dừng.")
            return 1

        print(f"DB: {db}")
        mismatched = False
        for idx, (desc, pre_sql, pre_expected, _, _) in enumerate(STEPS, start=1):
            got = conn.execute(pre_sql).fetchone()[0]
            status = "OK" if got == pre_expected else f"KHÁC (đếm được {got}, mong đợi {pre_expected})"
            mismatched = mismatched or got != pre_expected
            print(f"  {idx}. {desc}: {status}")
        if mismatched:
            print("Dữ liệu đã đổi so với lúc review; không ghi gì. Gửi kết quả này cho Claude.")
            return 1
        if not args.apply:
            print("Chạy thử xong, chưa ghi gì. Thêm --apply để sao lưu rồi ghi.")
            return 0

        backup = backup_db(db)
        print(f"Đã sao lưu: {backup}")

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute("BEGIN IMMEDIATE")
        try:
            for idx, (desc, _, _, write_sql, write_expected) in enumerate(STEPS, start=1):
                changed = conn.execute(write_sql).rowcount
                if changed != write_expected:
                    raise RuntimeError(f"Bước {idx} đổi {changed} hàng, mong đợi {write_expected}")
                conn.execute(
                    "INSERT INTO audit_log (at, actor, action, object_type, object_id, detail) "
                    "VALUES (?, 'manual_cleanup', 'data.p4_cleanup', 'step', ?, ?)",
                    (now, idx, desc),
                )
            fk_problems = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_problems:
                raise RuntimeError(f"foreign_key_check báo lỗi: {fk_problems[:5]}")
            conn.execute("COMMIT")
        except Exception as exc:
            conn.execute("ROLLBACK")
            print(f"Đã huỷ, không ghi gì: {exc}")
            return 1

        integrity = conn.execute("PRAGMA integrity_check").fetchall()
        print(f"Đã ghi {len(STEPS)} bước. integrity_check = {integrity}")
        return 0 if integrity == [("ok",)] else 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
