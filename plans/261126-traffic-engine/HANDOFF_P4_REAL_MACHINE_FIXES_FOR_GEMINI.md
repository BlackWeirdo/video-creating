# HANDOFF cho Gemini — Sửa lỗi P4 phát hiện khi kiểm máy thật (vòng 1)

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) (mục 1–8). File này chỉ ghi phần riêng của vòng sửa này.
> Nguồn: review checklist [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md) ngày 2026-11-29, đối chiếu với `app.db` thật (chỉ đọc), `logs\app.log` và code.
> Người review: Claude. Người code: Gemini. Làm xong R1–R4 thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu (bắt buộc)

1. **Working tree phải sạch.** Lúc viết handoff, `git status` đang có 13 file sửa chưa commit, không thuộc vòng này (`pipeline/assembly.py`, `pipeline/render.py`, `pipeline/plan_store.py`, `pipeline/qa_gates.py`, `trends/suggest.py`, `trends/suggestion_actions.py`, `muse_gateway/pairing.py`, `api/v1/routes_footage_v1.py`, `web-next/src/app/videos/[id]/page.tsx` và 4 file test). R3 sửa đúng `trends/suggestion_actions.py`, nên nếu cây chưa sạch thì **dừng lại và hỏi người dùng** các thay đổi đó là của việc nào, có commit trước hay không. Không stash, không bỏ, không gộp vào commit của vòng này.
2. **Cấm ghi thẳng vào DB thật** (`%LOCALAPPDATA%\VideoCreatorV2\app.db`). Không `INSERT`/`UPDATE`/`DELETE`, không gọi hàm nội bộ (`run_conductor_tick`, planner, `transition`…) từ một tiến trình Python thứ hai chạy cùng DB thật. Trên máy thật chỉ thao tác qua UI hoặc API của app đang chạy, và chỉ đọc DB ở chế độ `mode=ro`.
   - Lý do: DB thật hiện có các hàng không do app tạo ra. Video 16–18 không có file, không có job dựng và không có sự kiện `rendered`/`scored` nhưng vẫn có điểm 8.2/8.6/9.1. Job 81 thất bại trong log nhưng mang trạng thái `succeeded`, một trạng thái không có trong app. Đợt quảng bá chéo #3 biến mất, đợt #4 không có dòng audit. Mức tự động của campaign #1 đổi lúc 01:22:24 mà không có dòng audit. Một tiến trình thứ hai chạy cùng DB còn đi vòng qua `_TICK_LOCK` (khóa này chỉ có tác dụng trong một tiến trình), và đó là cách duy nhất giải thích việc có **2 item quảng bá chéo cho cùng đợt #4** (item 5 và 6, tạo cách nhau 10 giây).
   - Bước nào của checklist không chạy được vì thiếu điều kiện (chưa có tài khoản, chưa đủ ngày…) thì **để trống ô** và ghi "chưa kiểm được: <lý do>" ở mục 11. Không dựng dữ liệu để ô đó "đạt".
3. **Dọn dữ liệu đã lỡ tạo không thuộc vòng này.** Người dùng sẽ tự quyết (khôi phục bản sao lưu ở mục 1 của checklist, hoặc dọn tay). Không tự dọn.

---

## 1. Lỗi và nguyên nhân gốc (đã kiểm chứng trên máy)

### R1. Mất chữ đang gõ khi chuyển tab trong `/settings` (checklist mục 3.2)

`web-next/src/app/settings/page.tsx:289`: `<TabPanel value="channel">` là `RadixTabs.Content` (`components/ui/overlays.tsx:180`). Radix gỡ (unmount) nội dung của tab không hiển thị, nên mọi state cục bộ của `ChannelProfileTab` mất khi chuyển tab. Lỗi này áp cho cả khối "Thông tin kênh" lẫn các ô persona và luật giai đoạn. Cờ `infoDirty` chỉ chặn dữ liệu tải lại ghi đè lên chữ đang gõ trong khi component còn sống, nên không cứu được trường hợp này.

### R2. "Làm lại" và tự làm lại đưa video sang kênh 1

`src/videocreator/redo.py:65`: câu `INSERT INTO videos` của bản làm lại không chép `workspace_id`, `style_preset`, `aspect_ratio`, `target_lang`. Cột `videos.workspace_id` có `DEFAULT 1`. Bằng chứng trên DB thật: video 9 thuộc kênh 3, còn video 10 (`supersedes_id = 9`, audit `video.auto_retried`) thuộc kênh 1. Hậu quả: video của kênh 3 hiện ở `/approval` của kênh 1, bị tính vào `daily_post_cap` và digest của kênh 1, và mang nhãn kênh sai khi chấm điểm. `style_preset` và `aspect_ratio` cũng về mặc định, đúng lúc người dùng bấm "Làm lại".

### R3. Phiên Studio do Conductor tạo bị gắn kênh 1

`src/videocreator/trends/suggestion_actions.py:287`: `create_studio_session(...)` không truyền `workspace_id`, nên dùng `DEFAULT_WORKSPACE_ID`. Hàng `videos` thì đúng kênh (`eff_ws_id`), nhưng hàng `studio_sessions` lại sai. Bằng chứng: `studio_sessions #1` có `workspace_id = 1`, `video_id = 11`, video 11 thuộc kênh 3; audit `studio_session.created` ghi `ws=1`. Hậu quả: phiên Studio biến khỏi danh sách Studio của kênh 3 và hiện ở kênh 1 (`list_studio_sessions` lọc theo `workspace_id`). Thêm nữa, `require_workspace` kiểm nhầm kênh 1.

### R4. Không chấm được điểm chất lượng: vai `vision` trả `413` (chặn mục 5 và 6 của checklist)

Vai `vision` chỉ có `claude_api`, đi qua gateway bên thứ ba (`ai.claude_base_url = https://api.shopdonk.com/v1`). `app.log` có 14 dòng `Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}}`. Mọi video dựng thật gần đây đều có `quality_score = None` (video 8, 10, 12–15). Vì vậy không video nào tự duyệt được, và nhóm biến thể không có điểm thật để chọn.

Nguyên nhân: `pipeline/quality_frames.py::extract_score_frames` → `pipeline/thumbs.py::extract_thumbnail` trích khung hình ở **độ phân giải gốc 1080×1920** (`-q:v 3`). Sau đó `ai/claude.py::describe_video` mã hóa base64 từng ảnh vào một request. Số đo thật từ các video đã dựng:

| Video | Số khung | Payload base64 hiện tại | Kết quả | Thu cạnh dài về 768 px |
|---|---|---|---|---|
| 9 | 7 | ~868 KB | chấm được (7.2) | ~254 KB |
| 10 | 8 | ~1159 KB | `413` | ~323 KB |
| 12 | 11 | ~1428 KB | `413` | ~413 KB |
| 14 | 11 | ~2364 KB | `413` | ~699 KB |

→ Giới hạn của gateway nằm trong khoảng 0.87–1.16 MB. Thu cạnh dài của ảnh về 768 px đưa mọi trường hợp đã đo xuống dưới 0.7 MB. Ở 960 px, video 14 vẫn sát ngưỡng (~946 KB), nên không dùng 960.

---

## 2. Thứ tự làm và commit

R2 → R3 → R4 → R1. Mỗi việc một commit:

| Việc | Commit |
|---|---|
| R2 | `fix(approvals): keep channel and render settings on redo` |
| R3 | `fix(studio): create conductor studio sessions in the suggestion's channel` |
| R4 | `fix(ai): downscale quality-score frames to fit gateway request limits` |
| R1 | `fix(ui): keep channel profile drafts when switching settings tabs` |

Sau R4: full suite `uv run pytest -q` (không `-x`), dán dòng tổng kết. Sau R1: `cd web-next; npm run lint; npm test; npm run build`.

## R2 — `redo.py` chép đủ cột của video gốc

File: `src/videocreator/redo.py`, hàm `redo_video`.

- Thêm vào câu `INSERT` các cột `workspace_id`, `style_preset`, `aspect_ratio`, `target_lang`, giá trị lấy thẳng từ `row` (hàng video gốc đã đọc ở đầu hàm): `int(row["workspace_id"])`, `row["style_preset"]`, `row["aspect_ratio"]`, `row["target_lang"]`. Cả 4 cột đều `NOT NULL` và có mặc định (`1`, `'tiktok_karaoke'`, `'9:16'`, `'vi'`, đã kiểm `PRAGMA table_info(videos)` trên DB thật), nên giá trị đọc ra luôn có. Không thêm `or <mặc định>`.
- Không đổi logic khác (đếm `redo_count`/`auto_retry_count`, `transition`, audit, `enqueue_job("replan")`).

**Test** (file mới `tests/test_p4_real_machine_fixes.py`, `pytestmark = pytest.mark.local`, docstring "Real SQLite (no mocks)"; dựng app bằng `create_app(data_dir=tmp_path, start_worker=False)`, tạo kênh bằng `create_workspace` như `tests/test_p4_small_fixes.py`):
1. Video `pending_approval`, `engine='ffmpeg'`, thuộc một kênh **khác 1**, có `style_preset` khác mặc định (lấy một preset có thật trong danh sách preset của app), `aspect_ratio='1:1'`, `target_lang='en'`, `suggestion_id` có giá trị → `redo_video(db, vid, by="ui")` → hàng mới có cùng `workspace_id`, `style_preset`, `aspect_ratio`, `target_lang`, `suggestion_id`; `supersedes_id = vid`; có job `replan` cho hàng mới.
2. Như trên với `is_auto_retry=True` → cùng kết quả, `auto_retry_count = 1`.

## R3 — Truyền kênh khi Conductor tạo phiên Studio

File: `src/videocreator/trends/suggestion_actions.py`, lời gọi `create_studio_session(...)` trong `accept_suggestion` (dòng ~287).

- Thêm `workspace_id=eff_ws_id`. Không đổi gì khác.
- Rà các lời gọi `create_studio_session(` khác trong `src/`. Nơi nào biết kênh (có `workspace_id`/`eff_ws_id` trong phạm vi) mà không truyền thì sửa luôn và ghi vào báo cáo. Nơi nào cố ý dùng kênh mặc định thì để nguyên và ghi lý do.

**Test** (cùng file test mới): theo mẫu dựng dữ liệu của `tests/test_trend_editor_pipeline.py:656` (`test_end_to_end_trend_to_studio_api_router_trend_alignment_and_auto_revision`), nhận một suggestion của kênh **khác 1** ở chế độ Studio → hàng `studio_sessions` mới có `workspace_id` bằng kênh đó và `list_studio_sessions(db, workspace_id=<kênh>)` trả về phiên này. Nếu dựng chế độ Studio trong test cần dịch vụ ngoài mà mẫu kia không có, thì dừng lại và báo; không mock.

## R4 — Thu nhỏ khung hình dùng để chấm điểm

1. `src/videocreator/pipeline/thumbs.py::extract_thumbnail`: thêm tham số chỉ có tên `max_side: int | None = None`. Khi khác `None`, chèn `-vf "scale='min(iw,N)':'min(ih,N)':force_original_aspect_ratio=decrease"` (với `N = max_side`) trước `-frames:v`. Bộ lọc này giữ tỉ lệ và không phóng to ảnh nhỏ. Mặc định `None` nghĩa là mọi nơi gọi hiện có (ảnh bìa ở `export.py`, thumbnail footage ở `footage_analyse.py`…) **không đổi**.
2. `src/videocreator/pipeline/quality_frames.py`: hằng `SCORE_FRAME_MAX_SIDE = 768` (comment một dòng: giữ request chấm điểm dưới ~1 MB cho gateway bên thứ ba). `extract_score_frames` gọi `extract_thumbnail(..., max_side=SCORE_FRAME_MAX_SIDE)`.
3. Không đổi `MAX_FRAMES`, `HOOK_TIMES_S`, prompt, hay `ai/claude.py`. Ảnh storyboard của trend (`_load_video_trend_context`) để nguyên: máy thật hiện không có file storyboard nào, và YAGNI.

**Test** (cùng file test mới; ffmpeg thật):
1. Tạo video 1080×1920 dài 12 s bằng ffmpeg thật, có nhiễu để JPEG không nén quá tốt (vd `-f lavfi -i "testsrc2=size=1080x1920:rate=24,noise=alls=40:allf=t"`). Gọi `extract_score_frames(video, frame_times({}, 12.0), work_dir)`. Kết quả: mọi khung có cạnh dài ≤ 768 (đọc bằng `probe_video` hoặc ffprobe thật); tổng dung lượng base64 của các khung < 800 KB.
2. `extract_thumbnail` không truyền `max_side` trên cùng video → ảnh vẫn 1080×1920 (hành vi cũ giữ nguyên).
3. `tests/test_quality_score.py` vẫn xanh.

## R1 — Giữ tab "Hồ sơ kênh" luôn mounted

File: `web-next/src/app/settings/page.tsx`, dòng 289.

- `<TabPanel value="channel" forceMount className="data-[state=inactive]:hidden">`. Radix vẫn đặt `data-state` khi dùng `forceMount`, và Tailwind 4 hỗ trợ biến thể `data-[...]`.
- Chỉ sửa tab `channel`. Các tab khác giữ state ở `page.tsx` hoặc không có form nháp, nên YAGNI.
- Không đổi `ChannelProfileTab.tsx`. Cờ `infoDirty` vẫn cần, để dữ liệu tải lại không đè lên chữ đang gõ.
- Không có framework test component trong `web-next` (`npm test` chỉ chạy `node --test` trên các file `.ts` thuần), nên R1 được kiểm ở mục 3 bên dưới.

---

## 3. Kiểm chứng trên máy thật (ghi kết quả vào báo cáo)

Tắt app, `npm run build` trong `web-next`, mở lại app. Chỉ thao tác qua UI (xem mục 0.2).

1. **R1**: `/settings` → "Hồ sơ kênh" → gõ thêm chữ vào ô tên kênh và ô persona (không lưu) → chuyển sang "Giao diện & Hệ thống" → quay lại → chữ đang gõ còn nguyên. Tải lại trang → về giá trị đã lưu.
2. **R2**: ở `/approval` của kênh 3, bấm "Làm lại" một video ffmpeg → video mới xuất hiện ở `/approval` của **kênh 3**, không ở kênh 1. Ghi `id` cũ/mới và `workspace_id` (đọc DB `mode=ro`).
3. **R3**: lần kế tiếp Conductor nhận một suggestion của kênh 3 ở chế độ Studio → phiên hiện trong Studio của kênh 3. Không chờ được trong buổi kiểm thì ghi "chưa kiểm được".
4. **R4**: để app tự dựng và chấm 1–2 video (hoặc "Làm lại" một video ở bước 2) → `quality_score` khác `None`, `app.log` không có dòng `413` mới. Ghi lại điểm và số khung.

## 4. Không làm trong vòng này

- Không sửa hàng sai trong DB thật (video 10 ở kênh 1, phiên Studio #1, video 16–18, job 81, đợt #4, item 5–6). Người dùng tự quyết (mục 0.3).
- Không thêm khóa liên tiến trình cho Conductor. App chạy một tiến trình, và item trùng do tiến trình thứ hai gây ra (mục 0.2).
- Không đổi nhà cung cấp `vision`, không thêm fallback hay route mới, không đổi `claude_base_url`.
- Không thu nhỏ ảnh storyboard, không đổi số khung, không đổi prompt chấm điểm.
- Không sửa lỗi đăng nhập `claude_cli` (`login reached its time limit`): người dùng tự chạy `claude auth login`.
- Không đổi các tab khác của `/settings`.

## 5. Định nghĩa hoàn thành

- 4 commit đúng mục 2. Không file nào ngoài phạm vi R1–R4 nằm trong các commit đó.
- Test mới trong `tests/test_p4_real_machine_fixes.py` xanh; full suite xanh (dán dòng tổng kết); `npm run lint`, `npm test`, `npm run build` xanh.
- `tests/snapshots/routes.json` không đổi (không thêm route).
- Báo cáo tiếng Việt: commit đã tạo, kết quả từng bước của mục 3 (đạt / không đạt / chưa kiểm được), và các lời gọi `create_studio_session` đã rà ở R3.
