# Phase R0 — Chốt nền và đo baseline

Mục tiêu: có một điểm xuất phát an toàn và số liệu "trước" để so sánh với các phase sau. **Phase này không sửa code.**

## WP-0.1 — Review U1–U4 (Claude)

Gemini đã commit `dac010a`, `58c2dbc`, `edd08d8`, `a9d0cc1`. Claude đã review ngày 2026-12-10 và tìm thấy 4 lỗi. Handoff sửa: [HANDOFF_FIXES_FOR_GEMINI.md](../261210-publish-unblock/HANDOFF_FIXES_FOR_GEMINI.md). Phải review xong vòng sửa này mới sang R1.

## WP-0.2 — Sao lưu code (người dùng tự làm)

- `feat/muse-gateway` đang đi trước `main` gần 300 commit, và có hơn 40 commit chưa push.
- Merge vào `main` rồi push lên `origin`.
- Đặt tag `pre-refactor-2026-12` tại commit cuối trước R1.

Claude không tự push (đây là thao tác ra bên ngoài).

## WP-0.3 — Đo baseline (Gemini, không commit)

Ghi vào cột "Baseline (R0)" của [plan.md](plan.md) mục 6, kèm lệnh đã chạy:

1. **Số dòng:**
   - Python: `git ls-files "src/*.py" | xargs cat | wc -l` (Git Bash).
   - TS: tương tự với `web-next/src` (`*.ts`, `*.tsx`).
2. **Test:**
   - `uv run pytest -q --durations=30`. Chép dòng tổng kết, giờ bắt đầu và giờ kết thúc, cùng 30 test chậm nhất.
   - Lưu danh sách 30 test chậm nhất vào `plans/261210-refactor/review/r0-durations.txt`; R3 sẽ dùng file này.
3. **Dung lượng:** `.venv`, `runtime/*`, `web-next/.next/standalone`, `tools/studio`, `tools/muse-gateway`, `%LOCALAPPDATA%\VideoCreatorV2\models\*`. Nếu đã có bộ cài staging (`installer/dist`) thì đo luôn.
4. **RAM khi nghỉ:**
   - Mở app, chờ 5 phút không thao tác.
   - Trong PowerShell: `Get-Process python*, pythonw*, node, msedgewebview2 | Group-Object ProcessName`, rồi cộng `WorkingSet64` theo nhóm.
   - Ghi số tiến trình và số MB của từng nhóm.
   - Đóng app bằng nút X.
5. **Job đang chờ của các loại sẽ bị xóa** (đọc DB chỉ đọc):

   ```sql
   SELECT kind, status, COUNT(*) FROM jobs
   WHERE kind IN ('autopilot_tick','workflow_run','batch_run','news_render','novel_render','podcast_render','lipsync_render','localize_extract','localize_render')
   GROUP BY 1, 2
   ```

   Nếu còn job `queued`, `running` hoặc `waiting_quota` thì báo người dùng hủy trên UI trước R1.
6. **Cửa sổ lặp:** chạy [review/dupes.py](review/dupes.py) với cửa sổ 8 dòng:
   - `uv run python -I -X utf8 plans/261210-refactor/review/dupes.py src/videocreator 8 .py`
   - lặp lại cho `tests` (`.py`) và `web-next/src` (`.ts,.tsx`).

   Ghi dòng `dup-window-starts` của từng lần chạy. Số đo ngày 2026-12-10: `src` 655, `tests` 784, `web-next/src` 206.

## Tiêu chí xong

Bảng mục 6 có đủ cột Baseline; WP-0.1 đạt; WP-0.2 đã push (người dùng xác nhận).
