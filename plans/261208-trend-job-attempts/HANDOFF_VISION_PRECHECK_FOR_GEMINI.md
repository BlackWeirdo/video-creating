# HANDOFF cho Gemini — Dừng sớm phân tích xu hướng khi AI nhìn ảnh (vision) không dùng được

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: [REVIEW_ROUND1.md](REVIEW_ROUND1.md) mục 3. Người dùng yêu cầu (2026-12-08): `analyse_trend` phải kiểm route vision **trước** khi tải video và chạy rea, rồi dừng sớm khi không còn provider dùng được (ví dụ gateway trả lỗi 402).
> Nếu chưa làm F1 của `REVIEW_ROUND1.md` (test migration ghi cứng phiên bản 49), làm F1 trước, 1 commit riêng. Sau đó làm 3 commit ở mục 4 rồi dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Vấn đề (đã đo trên máy thật, 2026-12-08)

- `config.toml`: `[ai.routes].vision = ["claude_api"]`. `claude_api` chạy qua gateway bên thứ 3 `api.shopdonk.com`. Trong khoảng 10:30:47–10:49:08 ngày 08/12, gateway trả `Error code: 402 - {'error': {'type': 'insufficient_balance', ...}}` cho cả 6 lời gọi (2 vision, 3 writer, 1 checker haiku). Lời gọi thành công cuối cùng là 07/12 22:29.
- Người dùng thấy dashboard của gateway vẫn còn tiền. Claude gọi thử bằng đúng khóa bên thứ 3 đang cấu hình:
  - 11:17, `claude-haiku-5-5`, `max_tokens = 16`: nhận **200**.
  - 11:20, `claude-opus-5-5` (model của role vision và writer), `max_tokens = 4096` như app: nhận **402** `insufficient_balance`.
  - 12:17, `claude-opus-5-5`, `max_tokens = 16`: nhận **200**.
  - 12:17, `claude-haiku-5-5`, `max_tokens = 4096`: nhận **200**, dù cùng tổ hợp này từng bị 402 lúc 10:42.

  Dashboard ShopDonk (ảnh người dùng gửi, ghi nhận lúc 04:26Z) cho thấy: số dư còn **$988.96** / $1,040; "lần sử dụng gần nhất" là 04:17:19Z, tức lời gọi haiku lúc 11:17. Lời gọi opus bị 402 lúc 11:20 không được ghi nhận.

  Kết luận: 402 **không** do số dư tài khoản người dùng, cũng không gắn cố định với model hay với `max_tokens`. Đây là lỗi **tạm thời phía gateway**, thay đổi theo thời gian: kéo dài ít nhất từ 10:30 tới 11:20 và đã hết với hai tổ hợp kiểm lúc 12:17. Có thể nguồn cấp phía trên của ShopDonk có vấn đề hoặc có giới hạn theo khung giờ. App không tự sửa được. Gateway này còn đòi `max_tokens >= 16`: gửi `1` thì nhận 400 `invalid_request_error`.
- `call_api_with_retry` ([retry.py:29–63](../../src/videocreator/ai/retry.py)) không biết lỗi 402. Nó ném `AIError` thường, nên router chỉ ghi `mark_provider_error` mà **không** cho provider tạm nghỉ ([router.py:159–163](../../src/videocreator/ai/router.py)). Job sau vẫn gọi lại `claude_api`, và lại nhận 402.
- `analyse_trend_item` chỉ gọi Claude ở **bước cuối cùng** ([analyse.py](../../src/videocreator/trends/analyse.py), `vp.describe_video`), sau khi đã tải video, chạy rea, chạy Whisper và trích khung hình. Vì vậy `#203` mất 9,4 phút và `#204` mất 18,35 phút trên slot compute duy nhất, rồi mới thất bại vì 402. Còn khoảng 25 job `analyse_trend` đang chờ, mỗi job sẽ lặp lại đúng như thế.
- Role writer và checker vẫn gọi `claude_api` trước (nhận 402) rồi mới chuyển sang `claude_cli`. Lỗi này thấy trong log của job `#277` và `#278`.
- UI web-next hiện **không** cho biết provider nào đang tạm nghỉ, và không có nút đánh thức. Endpoint `POST /api/v1/ai/providers/{name}/wake` ([routes_ai_v1.py:78](../../src/videocreator/api/v1/routes_ai_v1.py)) có sẵn nhưng chưa có UI nào gọi. Nút "Kiểm tra kết nối" gọi `GET /v1/models` ([claude.py:163](../../src/videocreator/ai/claude.py)), không tốn token nên không phát hiện được lỗi 402.

## 2. Phạm vi

1. Lỗi 402 (`insufficient_balance` hoặc hết tiền) phải cho provider trả phí **tạm nghỉ**.
2. `analyse_trend` kiểm route vision trước khi tải video. Nếu mọi provider trong route đang nghỉ thì job chuyển sang `waiting_quota`, kèm thời điểm thức dậy.
3. Trang Cài đặt hiện provider đang nghỉ và có nút "Dùng lại ngay".

Không làm gì khác (mục 7).

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `retry.py`: thêm `PAYMENT_REST_S = 2 * 3600` cạnh `QUOTA_REST_S`. Trong `call_api_with_retry`, **ngay sau** nhánh auth: nếu `getattr(exc, "status_code", None) == 402`, hoặc `lower` chứa `"insufficient_balance"` hay `"credit balance is too low"`, thì `raise ProviderQuotaExhausted(provider, f"{label} payment required: {msg}", retry_after_s=PAYMENT_REST_S) from exc`, **không** retry và không sleep. | Lỗi 402, dù do tài khoản hết tiền hay do gateway (như ShopDonk ngày 08/12), không tự hết sau 1–2 s (ngày 08/12 kéo dài khoảng 1–2 giờ), nên phải cho nghỉ đủ dài. Chỉ dựa vào status `402` hoặc chuỗi đặc trưng, **không** dùng marker số `"402"` trong `_matches_any`: regex ở đó chỉ chặn chữ số liền kề, nên request ID kiểu `ab402cd` sẽ khớp nhầm và gây nghỉ oan 2 giờ. `"credit balance is too low"` là câu Anthropic chính hãng trả về khi hết tiền. Router sẵn có ([router.py:137–153](../../src/videocreator/ai/router.py)) sẽ gọi `mark_provider_resting(duration_s=exc.retry_after_s)`. Key pool ([claude.py:405–409](../../src/videocreator/ai/claude.py)) vẫn thử khóa thứ hai như cũ. |
| D2 | `RoutedProvider` thêm method `rest_seconds(self) -> int \| None`. Lấy `names = self._route_list(load_settings(self.paths.config_file))`, rồi `resting = [n for n in names if is_provider_resting(self.paths.db_file, n)[0]]`. Nếu `names` rỗng, hoặc `len(resting) < len(names)`, thì trả `None`. Ngược lại trả `earliest_recovery_seconds(self.paths.db_file, resting)`. | Quy tắc đơn giản: chỉ chặn khi **mọi** provider của role đều đang nghỉ. Không mô phỏng lại `api_fallback`, vì trường hợp đó router vẫn tự xử lý lúc gọi như hiện nay. Không phải dựng provider, nên không đụng tới khóa hay secrets. |
| D3 | `analyse_trend_item`: trong nhánh có video (`source not in NO_VIDEO_SOURCES`), **trước** `fetch_reference_video_detailed`, nếu `vision_provider is None` thì tính `wait_s = get_provider(paths, "vision").rest_seconds()`. Nếu `wait_s is not None` thì `raise QuotaWaitRequested("AI nhìn ảnh (vision) đang tạm nghỉ vì nhà cung cấp báo lỗi hạn mức hoặc thanh toán.", retry_after_s=wait_s)`. | Không tốn lượt tải trong ngày, không chạy rea, không giữ slot compute. `links.py` đã bắt `QuotaWaitRequested` và đặt trend về `queued` ([links.py:192–195](../../src/videocreator/trends/links.py)). `run_one_job` cho job sang `waiting_quota` với `wake_after = bây giờ + wait_s` (`provider_managed=False`), và commit `31d5929` đã trả lại lượt `attempts`. `wake_expired_quota_jobs` chỉ đánh thức job khi đã qua `wake_after`, nên không có vòng lặp. Test truyền `vision_provider` sẵn thì không chạy kiểm tra này, nên test cũ không đổi. |
| D4 | Web-next, tab Cài đặt → Kho khóa API (`web-next/src/app/settings/AiKeysPoolTab.tsx`): thêm component `RestingProvidersNotice`, đặt ngay trên `AnthropicConfigCard`, cùng kiểu với `WriterSubscriptionHint`. Component lấy `GET /api/v1/ai/routes` qua `useApiQuery`. Với mỗi `provider_states` có `Number(resting_until) > Date.now() / 1000`, hiện 1 dòng: `"{name} đang tạm nghỉ đến {HH:mm dd/MM}: {last_error tối đa 160 ký tự}"`, kèm nút **"Dùng lại ngay"** gọi `apiFetch("/api/v1/ai/providers/{name}/wake", { method: "POST" })`, rồi tải lại. Thêm một câu nhỏ: "Chỉ bấm khi lỗi phía nhà cung cấp đã được xử lý; nếu vẫn lỗi, provider sẽ tạm nghỉ lại 2 giờ." Không có provider nào đang nghỉ thì không hiện gì. | Không có UI thì khi lỗi phía nhà cung cấp đã hết, người dùng vẫn phải chờ tối đa 2 giờ mà không biết lý do. Endpoint đánh thức đã có: nó xoá trạng thái nghỉ và đưa mọi job `waiting_quota` về `queued`. **Không** thêm endpoint mới, không đổi API. |
| D5 | **Không** đổi: `QUOTA_REST_S`, các marker 429, thứ tự route, `api_fallback`, `probe_claude_api_connection`, `wake_expired_quota_jobs`, các role writer, checker và studio. Không thêm cột DB. | Sửa đúng chỗ hỏng. |

## 4. Việc cần làm — 3 commit

### Commit 1: `fix(ai): rest a paid provider for two hours on HTTP 402`

- `src/videocreator/ai/retry.py`: D1.
- Test mới (ví dụ `tests/test_p2_ai_out_of_credit.py`). Dùng HTTP server cục bộ thật theo mẫu `_LocalAnthropicProxy` trong `tests/test_claude_provider_mode.py`. `POST /v1/messages` trả `402` với body `{"type": "error", "error": {"type": "insufficient_balance", "message": "insufficient balance"}}`. Server đếm số request.
  1. `ClaudeAPIProvider` ở chế độ `third_party` trỏ vào server. `generate_json` ném `ProviderQuotaExhausted` với `retry_after_s == PAYMENT_REST_S`. Server nhận **đúng 1** `POST`: chế độ bên thứ 3 không dùng key pool, và không được retry.
  2. Gọi qua `RoutedProvider(paths, "vision")` với route `vision = ["claude_api"]` (ghi vào `config.toml` của `tmp_path` theo mẫu các test router). Sau lời gọi, `is_provider_resting(db, "claude_api")` trả `True`, và `resting_until` cách hiện tại khoảng `PAYMENT_REST_S` (sai số ±60 s).
  3. Server trả `413` với body có request ID chứa `402` giữa hai chữ cái (ví dụ `"ab402cd"`). Provider **không** bị cho nghỉ. Đây là ca chống khớp nhầm.
  - Ghi vào báo cáo: chạy test 1 **trước** khi sửa `retry.py` thì phải đỏ, sau khi sửa thì xanh.

### Commit 2: `fix(trends): wait for a usable vision provider before downloading a reference`

- `src/videocreator/ai/router.py`: D2.
- `src/videocreator/trends/analyse.py`: D3.
- Test (SQLite thật):
  1. `RoutedProvider.rest_seconds`:
     - route `["claude_api"]` và `claude_api` đang nghỉ 2 giờ → trả khoảng 7 200;
     - route `["claude_api", "claude_cli"]` và chỉ `claude_api` nghỉ → `None`;
     - không provider nào nghỉ → `None`.
  2. `analyse_trend_item(paths, tid, downloader_fn=<hàm ghi lại lời gọi>)`, **không** truyền `vision_provider`, route vision chỉ có `claude_api` đang nghỉ. Phải ném `QuotaWaitRequested`, và: `downloader_fn` **không** được gọi; không có dòng `reference_videos`; không có thư mục `rea_{tid}`.
  3. Mức job: đăng ký handler `analyse_trend` thật (`run_analyse_trend_job`) vào `JobRegistry`, `enqueue_job`, rồi `run_one_job`. Kết quả mong đợi:
     - job ở `waiting_quota`, `attempts == 0`, `wake_after` cách hiện tại khoảng 2 giờ, `step` bắt đầu bằng `Tạm chờ hạn mức: AI nhìn ảnh`;
     - `trend_items.analysis_status == 'queued'`, `analysis_attempts == 0`.
  4. Route vision có provider không nghỉ: hành vi như cũ. Test hiện có đã phủ ca này, nên không phải sửa test cũ.
  - Ghi vào báo cáo: test 2 đỏ trước khi sửa `analyse.py`, xanh sau khi sửa.

### Commit 3: `feat(ui): show resting AI providers with a wake button in settings`

- `web-next/src/app/settings/AiKeysPoolTab.tsx` (hoặc một file component mới trong `web-next/src/app/settings/`): D4. Chữ trên UI bằng tiếng Việt. Dùng `Card` / `Badge` / `Button` có sẵn, theo kiểu `WriterSubscriptionHint`.
- Nếu `web-next` đã có unit test cho các component trong settings thì thêm 1 test: dữ liệu có 1 provider nghỉ thì hiện nút, không có thì không hiện. Nếu chưa có test kiểu này thì không cần dựng mới.
- `npm run lint`, `npm test`, `npm run build` phải sạch. Nhớ đóng app trước khi build.

### Chạy test

- `uv run pytest -q tests/test_p2_ai_out_of_credit.py tests/test_router.py tests/test_claude_provider_mode.py tests/test_p0_trend_analysis_rea.py tests/test_p2_reference_head_trim.py tests/test_jobs.py`, cộng thêm file test mới nếu có.
- 4 test kiến trúc, gồm `test_arch_route_snapshot.py`. Vòng này không thêm route, nên snapshot phải giữ nguyên.
- Full suite `uv run pytest -q`, chạy **sau** commit 3, để dòng tổng kết ứng với đúng hash (mục 6).

## 5. Kiểm trên máy thật

Làm sau cả 3 commit và `npm run build`. Mở app bình thường. Ghi lại thời điểm mở.

**Nếu gateway vẫn trả 402 cho request của app** (lúc 11:20 ngày 08/12 vẫn còn):

1. Job `analyse_trend` đầu tiên chạy hết các bước rồi thất bại vì 402. Đây là lần phát hiện duy nhất và chấp nhận được. Ghi `id`, `started_at`, `finished_at`.
2. Đọc DB bằng `mode=ro`: `SELECT name, resting_until, last_error FROM provider_state WHERE name = 'claude_api'`. `resting_until` phải xấp xỉ thời điểm 402 cộng 2 giờ. Đổi sang giờ UTC+7 khi ghi.
3. 3 job `analyse_trend` kế tiếp: `status = 'waiting_quota'`, `attempts = 0`, `wake_after` xấp xỉ `resting_until`. Thời gian từ claim tới lúc chuyển sang chờ tính bằng **giây**, đọc từ dòng `Starting job` / `waiting for quota` trong `app.log`.
4. Sau thời điểm 402, `SELECT COUNT(*) FROM reference_videos WHERE downloaded_at > '<thời điểm 402, UTC>'` phải bằng 0.
5. Sau thời điểm 402, `app.log` không còn dòng `Provider 'claude_api' failed` cho các role writer và checker (nếu trong khoảng đó có job plan hay resolve_assets chạy).
6. Cài đặt → Kho khóa API hiện dòng `claude_api đang tạm nghỉ đến …`. Chụp màn hình hoặc chép nguyên văn dòng đó. **Không** bấm "Dùng lại ngay" khi ShopDonk chưa xử lý xong, vì bấm sẽ làm một job nữa chạy khoảng 15 phút rồi lại 402.

**Nếu gateway đã hết lỗi trước lúc kiểm:** ghi rõ là không tái hiện được 402, ghi job phân tích đầu tiên đã xong (`id`, thời gian chạy), và ghi là thông báo không hiện.

Không sửa DB, không sửa `config.toml`, không đổi route.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261208-trend-job-attempts/HANDOFF_REVIEW_VISION_PRECHECK_REAL_MACHINE.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude review dựa trên file này và **không chạy lại full suite**, nên mọi dòng tổng kết phải được chép nguyên văn.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -4` (gồm cả F1 nếu làm trong vòng này).
2. **Test đỏ rồi xanh:** test 1 của commit 1 và test 2 của commit 2. Với mỗi test, chép dòng tổng kết khi đỏ (kèm dòng lỗi cuối) và khi xanh.
3. **Test mục tiêu:** dòng tổng kết của lệnh ở mục 4, của 4 test kiến trúc, và của `npm run lint`, `npm test`, `npm run build` (dòng cuối của mỗi lệnh).
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` lúc chạy. Hash này phải trùng commit cuối. Có test đỏ thì chép tên từng test và dòng lỗi.
5. **Máy thật:** các điểm của mục 5 ứng với trường hợp đã xảy ra, kèm số liệu.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- Job phát hiện ra 402 vẫn chạy hết rea rồi mới thất bại. Cache rea được giữ lại, nên lần thử lại chỉ còn khoảng 5 phút.
- Hết 2 giờ nghỉ mà gateway vẫn trả 402 thì sẽ có thêm một job chạy khoảng 15–18 phút rồi 402 lại. Trường hợp này xảy ra tối đa 1 lần mỗi khoảng 2 giờ 15 phút.
- "Kiểm tra kết nối" dùng `GET /v1/models`, không phát hiện được lỗi 402, nên không thể tự xoá trạng thái nghỉ. Khi `/v1/models` trả 404 hoặc 405, nút này chuyển sang `POST /v1/messages` với `max_tokens = 1` ([claude.py:174–182](../../src/videocreator/ai/claude.py)). Với gateway `api.shopdonk.com`, lời gọi đó sẽ nhận 400 vì gateway đòi `max_tokens >= 16`.
- Thời gian nghỉ 2 giờ (không phải 6 giờ như bản đầu): 402 ngày 08/12 là lỗi tạm thời phía gateway. Nó kéo dài ít nhất từ 10:30 tới 11:20. Lúc 12:17, opus với `max_tokens = 16` và haiku với `max_tokens = 4096` đều qua, dù haiku với 4096 từng bị 402 lúc 10:42. Nghỉ 2 giờ thì app tự chạy lại trong cùng buổi. Nếu lỗi kéo dài, mỗi khoảng 2 giờ 15 phút tốn thêm một lần chạy uổng 15–18 phút. Khi biết gateway đã hết lỗi sớm hơn, người dùng bấm "Dùng lại ngay" (D4). Không giảm `max_tokens` trong vòng này.
- `POST /ai/providers/{name}/wake` đưa **mọi** job `waiting_quota` về `queued`, kể cả job đang chờ lượt tải trong ngày. Các job đó sẽ quay lại chờ, và sau `31d5929` thì không tốn `attempts`.
- Slot compute vẫn bị một job xu hướng chạy nền giữ tối đa khoảng 18 phút. `papercraft_render` vẫn phải đợi. Việc này không thuộc vòng này.
