# Báo cáo triển khai & kiểm trên máy thật — Dừng sớm phân tích xu hướng khi AI nhìn ảnh (vision) tạm nghỉ (2026-12-08)

> Thực hiện theo [HANDOFF_VISION_PRECHECK_FOR_GEMINI.md](HANDOFF_VISION_PRECHECK_FOR_GEMINI.md) và F1 của [REVIEW_ROUND1.md](REVIEW_ROUND1.md).

---

## 1. Commit

Nguyên văn `git log --oneline -4`:

```text
aa565b9 feat(ui): show resting AI providers with a wake button in settings
2e0d3ce fix(trends): wait for a usable vision provider before downloading a reference
f224879 fix(ai): rest a paid provider for two hours on HTTP 402
64df83e test(jobs): stop pinning the latest schema version in the 049 test
```

---

## 2. Test đỏ rồi xanh

### 2.1. Test 1 của Commit 1 (`test_claude_api_402_raises_quota_exhausted_without_retry`)

Lệnh chạy:

```powershell
uv run pytest -q tests/test_p2_ai_out_of_credit.py -k test_claude_api_402_raises_quota_exhausted_without_retry
```

- **Khi đỏ** (trước khi thêm nhánh kiểm HTTP 402 / `"insufficient_balance"` / `"credit balance is too low"` trong `src/videocreator/ai/retry.py`):
  - Dòng lỗi cuối:
    ```text
    E               videocreator.ai.base.AIError: Claude API call failed: Error code: 402 - {'type': 'error', 'error': {'type': 'insufficient_balance', 'message': 'insufficient balance'}}
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed, 2 deselected in 7.86s
    ```

- **Khi xanh** (sau khi sửa `src/videocreator/ai/retry.py` với `PAYMENT_REST_S = 2 * 3600`):
  - Dòng tổng kết nguyên văn:
    ```text
    1 passed, 2 deselected in 3.31s
    ```
  - Toàn bộ file `uv run pytest -q tests/test_p2_ai_out_of_credit.py` tại Commit 1 (`f224879`):
    ```text
    3 passed in 9.01s
    ```

### 2.2. Test 2 của Commit 2 (`test_analyse_trend_item_waits_for_vision_provider_before_downloading`)

Lệnh chạy:

```powershell
uv run pytest -q tests/test_p2_ai_out_of_credit.py -k test_analyse_trend_item_waits_for_vision_provider_before_downloading
```

- **Khi đỏ** (trước khi thêm kiểm tra `get_provider(paths, "vision").rest_seconds()` trước `fetch_reference_video_detailed` trong `src/videocreator/trends/analyse.py`):
  - Dòng lỗi cuối:
    ```text
    E       videocreator.ai.base.AIError: No eligible AI provider could run for role 'vision' (policy=ask)
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed, 5 deselected in 3.34s
    ```

- **Khi xanh** (sau khi sửa `src/videocreator/trends/analyse.py`):
  - Dòng tổng kết nguyên văn:
    ```text
    1 passed, 5 deselected in 0.73s
    ```
  - Toàn bộ file `uv run pytest -q tests/test_p2_ai_out_of_credit.py` tại Commit 2 (`2e0d3ce`):
    ```text
    6 passed in 6.26s
    ```

---

## 3. Test mục tiêu

- **F1 (`REVIEW_ROUND1.md` mục 2 — `uv run pytest -q tests/test_jobs.py` tại `64df83e`):**
  ```text
  15 passed in 5.99s
  ```

- **Bộ pytest mục tiêu mục 4 (`uv run pytest -q tests/test_p2_ai_out_of_credit.py tests/test_router.py tests/test_claude_provider_mode.py tests/test_p0_trend_analysis_rea.py tests/test_p2_reference_head_trim.py tests/test_jobs.py` tại `aa565b9`):**
  ```text
  40 passed, 1 skipped, 1 deselected in 44.60s
  ```

- **4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` tại `aa565b9`):**
  ```text
  9 passed in 29.92s
  ```

- **Frontend (`web-next/` tại `aa565b9`, đã đóng app trước khi chạy):**
  - `npm run lint` (exit code `0`, không có dòng lỗi/cảnh báo sau dòng lệnh):
    ```text
    > eslint src && tsc --noEmit
    ```
  - `npm test` (các dòng tổng kết cuối):
    ```text
    ℹ tests 28
    ℹ suites 7
    ℹ pass 28
    ℹ fail 0
    ℹ cancelled 0
    ℹ skipped 0
    ℹ todo 0
    ℹ duration_ms 561.4495
    ```
  - `npm run build` (dòng cuối):
    ```text
    Standalone static assets copied successfully.
    ```

*(Ghi chú về unit test component trong `web-next`: hiện `web-next/src/__tests__/*.test.ts` chỉ có 7 suite chạy `node --test` cho helper TypeScript thuần, chưa có hạ tầng test React component cho `src/app/settings/`, nên giữ nguyên không dựng mới theo đúng hướng dẫn ở Commit 3.)*

---

## 4. Full suite

Chạy sau Commit 3 (`aa565b9`), kiểm tra `git rev-parse --short HEAD` ngay trước và sau lệnh `uv run pytest -q`:

```text
HEAD_BEFORE=aa565b9
568 passed, 2 skipped, 37 deselected in 1070.24s (0:17:50)
HEAD_AFTER=aa565b9
```

- Hash lúc chạy: `aa565b9` (trùng khớp commit cuối).
- Số test đỏ: `0`.

---

## 5. Máy thật

Thực hiện sau khi hoàn tất cả 4 commit và `npm run build`. Không sửa `app.db`, không sửa `config.toml`, không đổi route; mọi truy vấn SQLite trên DB thật đều mở bằng URI `mode=ro`.

- **Thời điểm mở app:** `2026-12-08T15:39:34+07:00` (`app.log` ghi nhận khởi động server lúc `2026-12-08T15:39:37`).
- **Trường hợp xảy ra:** **Gateway `api.shopdonk.com` đã hết lỗi 402 trước lúc kiểm** — **không tái hiện được lỗi 402** trên request thật của app (`claude-opus-5-5`, `max_tokens = 4096`).
- **Job phân tích đầu tiên đã chạy xong hoàn chỉnh:**
  - `jobs.id = 205` (`kind = 'analyse_trend'`, `ref_id = 391`, nguồn `youtube`)
  - `started_at = '2026-12-08T08:39:37Z'` (`15:39:37` UTC+7)
  - `finished_at = '2026-12-08T08:56:14Z'` (`15:56:14` UTC+7)
  - **Thời gian chạy:** **997 giây** (**16 phút 37 giây**, tức **16,62 phút**)
  - Kết quả trong DB (`mode=ro`):
    - `jobs(id=205)`: `status = 'done'`, `step = 'Hoàn tất'`, `error = None`.
    - `trend_items(id=391)`: `analysis_status = 'done'`, `analysis_attempts = 0`.
    - `provider_state(name='claude_api')`: `{'name': 'claude_api', 'resting_until': None, 'last_error': None}` (`clear_provider_rest` xoá luôn chuỗi `last_error` cũ sau khi lời gọi thành công).
    - `ai_usage` ghi nhận 3 lời gọi `claude_api` (`claude-opus-5-5`) thành công của job `#205`:
      - `id = 340`: `role = 'vision'`, `input_units = 8372`, `output_units = 2742`, `cost_usd = 0.088328`, `created_at = '2026-12-08T08:55:08Z'` (`15:55:08` UTC+7)
      - `id = 341`: `role = 'vision'`, `input_units = 9473`, `output_units = 2709`, `cost_usd = 0.057973`, `created_at = '2026-12-08T08:56:01Z'` (`15:56:01` UTC+7)
      - `id = 342`: `role = 'writer'`, `input_units = 2940`, `output_units = 471`, `cost_usd = 0.02118`, `created_at = '2026-12-08T08:56:14Z'` (`15:56:14` UTC+7)
      - (và thêm 1 lời gọi `id = 343`: `role = 'writer'`, `input_units = 3770`, `output_units = 1490`, `cost_usd = 0.04488`, `created_at = '2026-12-08T09:01:24Z'` — không có lỗi 402 nào trong `app.log`).
  - Dòng `app.log` tương ứng:
    ```text
    2026-12-08T15:39:37 [INFO] videocreator.jobs: Starting job id=205 kind=analyse_trend lane=compute ref_id=391
    2026-12-08T15:53:00 [INFO] videocreator.trends.analyse: Trend #391 vision payload: 10 images, 539 KB base64 (frame side 560, storyboard side 800)
    2026-12-08T15:56:14 [INFO] videocreator.jobs: Finished job id=205 kind=analyse_trend
    2026-12-08T15:56:14 [INFO] videocreator.jobs: Starting job id=206 kind=analyse_trend lane=compute ref_id=390
    ```
- **Kiểm giao diện trang Cài đặt → Kho khóa API (`http://127.0.0.1:3200/settings`):**
  - Mở trực tiếp trên trình duyệt thật khi app đang chạy ở tab `Kho Khóa API (0)`: phía trên `AnthropicConfigCard` ("Cấu hình Anthropic Claude (Chính hãng / Bên thứ 3)") chỉ hiển thị hộp gợi ý `WriterSubscriptionHint` ("Dùng thuê bao Claude cho viết kịch bản"), **thông báo `RestingProvidersNotice` ("Nhà cung cấp AI đang tạm nghỉ" / nút "Dùng lại ngay") không hiện**, đúng thiết kế khi `provider_states` không có mục nào `Number(resting_until) > Date.now() / 1000`.
  - Ảnh chụp màn hình thực tế: `C:/Users/ADMIN/.gemini/antigravity/brain/81490812-b1a2-4dc8-ae12-d2f592a0b42d/browser_evidence/ef2a276a-f8f9-42de-a0df-979184266428/final_step_8.png`.
- Sau khi kiểm xong đã đóng sạch toàn bộ tiến trình desktop/server của ứng dụng.

---

## 6. Chưa làm hoặc chưa kiểm được

- Do gateway `api.shopdonk.com` đã hết lỗi 402 trước thời điểm kiểm trên máy thật (`15:39:34+07:00`) và tuân thủ nguyên tắc không sửa thủ công `app.db` hay `config.toml`, nhánh lỗi 402 trực tiếp trên máy thật (hiện dòng `claude_api đang tạm nghỉ đến …` trên UI thật và đẩy 3 job thật `#206`–`#208` sang `waiting_quota`) không phát sinh trong phiên chạy thật này. Toàn bộ luồng HTTP 402 → nghỉ 2 giờ (`PAYMENT_REST_S = 7200`) → precheck `rest_seconds()` chặn trước khi tải video → job chuyển sang `waiting_quota` với `attempts = 0` đã được kiểm chứng đầy đủ bằng HTTP server cục bộ thật và SQLite thật trong `tests/test_p2_ai_out_of_credit.py`.
- Ngoài điểm phụ thuộc trạng thái gateway bên ngoài nêu trên: không còn hạng mục nào chưa làm.
