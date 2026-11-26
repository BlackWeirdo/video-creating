# Tài Liệu Kiến Trúc & Luồng Tác Vụ Hệ Thống — Video Creator V2 (Bản Review cho Claude)

> **Mục đích tài liệu:** Cung cấp bức tranh toàn cảnh, chính xác theo mã nguồn hiện tại của phần mềm **Video Creator V2** (kiến trúc, sơ đồ luồng tác vụ, danh mục 22 job ngầm, máy trạng thái dữ liệu và các điểm nợ kỹ thuật thực tế) để phục vụ đánh giá kiến trúc và tối ưu hóa luồng làm việc khi mở rộng sang **nhiều kênh / đa ngành hàng** (không còn bó hẹp ở ngách bán nhẫn / trang sức bạc của bản V1).

---

## 1. Bối Cảnh & Tổng Quan Kiến Trúc

**Video Creator V2** là ứng dụng Desktop chạy cục bộ trên Windows (`Single-machine Local-first Studio`), tự động hóa dây chuyền sản xuất video ngắn đa nền tảng (TikTok, YouTube Shorts, Instagram Reels, Facebook Reels, Threads).

### Ngăn xếp công nghệ (Runtime Stack)
- **Desktop Shell:** `pywebview` (Edge WebView2 trên Windows) đóng gói giao diện gốc, tự khởi chạy ngầm không hiện cửa sổ console (`installer/launch.vbs` → `videocreator.__main__`).
- **Backend API & Worker (`127.0.0.1:5173`):** Python + FastAPI (`src/videocreator/app.py`), chạy chung vòng lặp với:
  - `JobWorker`: Bộ xử lý hàng đợi kép (`io` lane & `compute` lane) trên SQLite.
  - `AppScheduler`: Bộ lập lịch ngầm (tự động săn xu hướng theo chu kỳ + quét bù khi vừa mở máy, chạy Autopilot đăng bài, thu thập số liệu sau đăng).
  - `TelegramBotService`: Gửi thông báo xu hướng nóng, đề xuất kịch bản và duyệt video từ xa qua điện thoại.
- **Frontend UI (`127.0.0.1:5174`):** Next.js 15 App Router (`web-next/`, chế độ `standalone`), kèm trình dựng timeline nhúng `/freecut` và trình dựng code-driven Remotion (`/studio`).
- **Lưu trữ & Bảo mật cục bộ (`%LOCALAPPDATA%\VideoCreatorV2`):**
  - `app.db`: SQLite chế độ WAL (quản lý toàn bộ trạng thái, hàng đợi job, kịch bản, lịch sử chi tiêu AI).
  - `secrets.bin`: Mã hóa khóa API/token bằng Windows DPAPI (`SecretsStore`).
  - `media/`: Chứa `footage/`, `assets/`, `reference/`, `render_cache/`, `output/`.
- **Định tuyến AI Đa Nhà Cung Cấp (`AIProvider` Router):** Hỗ trợ song song CLI đăng nhập sẵn (`claude`, `codex`, `gemini`) và API trả phí theo lượt (`Anthropic`, `OpenAI`, `Gemini`), phân vai theo tác vụ: `vision` (xem video/ảnh), `writer` (viết kịch bản), `checker` (kiểm chứng sự thật), `studio` (sinh mã Remotion).

---

## 2. Mô Hình Cách Ly Đa Kênh (`Workspaces`)

Mỗi kênh hoặc thương hiệu được quản lý như một **Workspace** độc lập trong bảng `workspaces` (`src/videocreator/workspaces.py`):

| Thuộc tính | Giá trị hỗ trợ | Ý nghĩa điều phối luồng |
| :--- | :--- | :--- |
| `niche` | Chuỗi tự do (`general`, `thời trang`, `tin tức`...) | Ngành hàng của kênh — truyền vào prompt gợi ý xu hướng và Studio chuyên biệt. |
| `content_policy` | `strict_footage` | **Kênh quay thật 100%:** Chỉ cho phép dựng từ cảnh quay thật trong Kho Footage; khóa các tính năng sinh cảnh AI hoặc Reup. |
| | `hybrid_remix` | **Kênh kết hợp:** Cho phép ghép cảnh quay thật với B-roll AI, Việt hóa video ngoại và tạo nền tạm khi thiếu cảnh. |
| | `full_ai` | **Kênh AI 100% (Không cần máy quay):** Mở toàn bộ Studio AI (Tin tức, Tiểu thuyết, Podcast, Nhân vật Lip-Sync, Muse Video, Nền chuyển động Studio). |
| `approval_mode` | `single` / `bulk` / `autopilot` | Duyệt từng video, duyệt hàng loạt, hoặc tự động lên lịch đăng khi điểm chất lượng đạt ngưỡng. |
| `default_aspect_ratio` | `9:16` / `16:9` / `1:1` | Khung hình mặc định khi khởi tạo kịch bản và xuất master. |
| `style_preset` | `tiktok_karaoke`, `neon_glow`, ... | Phong cách đốt phụ đề ASS và cấu hình trộn nhạc (Audio Ducking / SFX chuyển cảnh). |

---

## 3. Sơ Đồ Toàn Cảnh Luồng Tác Vụ Hiện Tại

### 3.1. Sơ đồ tổng thể từ Nguồn đầu vào → Sản xuất → Xuất bản → Phản hồi 72h

```mermaid
flowchart TD
    subgraph WS["Lớp Quản Trị Đa Kênh (Workspace Isolation)"]
        WCfg["Workspace đang chọn (Niche + Content Policy + Style + Khung hình)"]
    end

    subgraph IN["1. Nguồn Đầu Vào & Nguyên Liệu"]
        Ftg["Kho Footage & Shot (/footage) - Video tự quay"]
        Prd["Danh mục Sản phẩm (/products) - Thông số thật facts_json"]
        Trd["Xu hướng & Công thức (/trends) - YouTube, TikTok, IG, FB, Meta Ads"]
        Chr["Nhân vật & Giọng đọc (/characters) - Ảnh mẫu & TTS"]
        RawText["Nguồn chữ / RSS / Link ngoại (Tin tức, Truyện, Podcast, Reup)"]
    end

    subgraph QUEUE["2. Hàng Đợi Tác Vụ Kép (SQLite Dual-Lane JobWorker)"]
        IOLane["Luồng IO (Mạng & LLM): Quét trend, Viết kịch bản, Điều phối lô, Đăng bài"]
        CompLane["Luồng Compute (CPU/GPU): Tách cảnh, Whisper, FFmpeg Master, Remotion, LipSync"]
    end

    subgraph STUDIOS["3. Các Nhánh Sản Xuất & Biên Tập"]
        S1["Nhánh 1: Săn Trend -> Đề xuất -> Nhận ý tưởng (/trends -> /videos)"]
        S2["Nhánh 2: Việt hóa / Reup Video ngoại (/localize)"]
        S3["Nhánh 3: Sản xuất Hàng loạt & Test Hook A/B (/batch)"]
        S4["Nhánh 4: Tổ hợp Kênh AI (/news, /novel, /podcast, /lipsync, /muse)"]
        S5["Nhánh 5: Đồ thị Kéo thả tự động (/workflows)"]
    end

    subgraph CORE["4. Kho Kịch Bản Trung Tâm & Hậu Kỳ"]
        VidDB["Bảng trung tâm: videos (plan_json, shots, voice_lang, style_preset)"]
        EditUI["Biên tập lời bình & Âm tiết (/videos/id) | Timeline (/editor) | Remotion (/studio)"]
        Master["Kết xuất Master FFmpeg (-14 LUFS, Phụ đề ASS, Bắt nhịp Beat, Audio Ducking)"]
        QC["Kiểm định Kỹ thuật QC & Chấm điểm AI Vision (Khung đen, Đứng hình, Âm lượng)"]
    end

    subgraph OUT["5. Duyệt, Phân Phối Đa Kênh & Vòng Lặp Học Lại"]
        Appv["Duyệt đăng (/approval) & Telegram Bot"]
        Zip["Gói Đăng Bài 5 MXH (.zip: TikTok, Reels, Shorts, FB, Threads)"]
        Auto["Lịch đăng tự động (/autopilot)"]
        Metrics["Thu thập số liệu 72h (post_metrics) -> Ưu tiên công thức thắng vòng sau"]
    end

    WCfg --> IN
    Ftg & Prd & Trd & Chr & RawText --> QUEUE
    IOLane & CompLane --> STUDIOS
    S1 & S2 & S3 & S4 & S5 --> VidDB
    VidDB --> EditUI --> Master --> QC
    QC --> Appv
    Appv --> Zip
    Appv --> Auto --> Metrics
    Metrics -. "Phản hồi công thức hiệu quả cao" .-> S1
```

---

### 3.2. Sơ đồ chi tiết Nhánh "Săn Xu Hướng Tự Động → Đề Xuất → Kịch Bản & Dựng Video"

```mermaid
flowchart LR
    A["Watchlist theo Workspace (Từ khóa / Hashtag / Kênh) + Dán link lẻ"] --> B["Quét tay (scan_trends) hoặc Tự động theo chu kỳ (auto_scan_trends)"]
    B --> C["Tính điểm đột biến Outlier (So với trung vị kênh + Hệ số kênh nhỏ bứt phá)"]
    C --> D{"Bộ lọc HOT & Trần bảo vệ Quota 80%"}
    D -- "Đạt ngưỡng" --> E["Tải video tham khảo + Phân tích cấu trúc (analyse_trend: rea-video / Vision)"]
    E --> F["Sinh tối đa 3 Đề xuất/ngày (make_suggestions: đối chiếu Kho Shot + Công thức thắng 72h)"]
    F --> G["Người dùng bấm 'Nhận ý tưởng' (accept_suggestion)"]
    G --> H{"Kiểm tra Kho Shot của Workspace"}
    H -- "Có shot thật" --> I["Tác vụ plan (create_remix_plans): AI viết phân cảnh + Fact-check + Khử trùng Jaccard <= 70%"]
    H -- "Kho trống & Hybrid/Full AI" --> J["Tự tạo Nền Studio Chuyển Động tạm -> Tác vụ plan"]
    H -- "Kho trống & Strict Footage" --> K["Báo lỗi hướng dẫn nạp Footage & Giữ nguyên đề xuất (status = new)"]
    I & J --> L["Lưu vào bảng videos (đúng workspace_id) -> Hiển thị tại /videos"]
    L --> M["Bấm 'Dựng Video' (render) hoặc 'Đổi Phong cách' (restyle_video từ render_cache)"]
```

---

### 3.3. Máy trạng thái vòng đời Video (`videos.status`)

```mermaid
stateDiagram-v2
    [*] --> planned: Lập kịch bản (plan / batch / studio / tạo tay)
    planned --> rendering: Bắt đầu xuất MP4 (claim_for_render)
    rendering --> rendered: Xuất xong Master -14 LUFS + QC + Lưu render_cache
    rendering --> failed: Lỗi FFmpeg / Thiếu file gốc
    failed --> rendering: Bấm dựng lại
    rendered --> planned: Chấm điểm AI thấp hơn ngưỡng -> Tự viết lại (replan)
    rendered --> pending_approval: Đạt chuẩn -> Chờ người dùng duyệt
    pending_approval --> approved: Duyệt trên App / Telegram / Autopilot
    pending_approval --> rejected: Từ chối
    pending_approval --> rendering: Đổi phong cách phụ đề nhanh (restyle_video)
    approved --> scheduled: Đưa vào lịch đăng
    scheduled --> posted: Đăng thành công lên nền tảng
```

---

## 4. Danh Mục Toàn Bộ 22 Tác Vụ Ngầm (`JobRegistry`)

Hệ thống chia tác vụ vào 2 làn chạy song song độc lập (`src/videocreator/jobs.py` & `src/videocreator/job_handlers.py`) để tác vụ dựng video nặng không làm đơ các thao tác quét mạng hay sinh kịch bản:

| STT | `job.kind` | Làn (`lane`) | Ưu tiên | Hàm / Module thực thi | Vai trò trong luồng |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 1 | `analyse` | `compute` | User (10) | `pipeline/footage_analyse.py` | Tách cảnh tự động (PySceneDetect/FFmpeg), lọc cảnh mờ/rung từ video thô mới nạp. |
| 2 | `describe` | `io` | User (10) | `pipeline/describe.py` | Dùng AI Vision mô tả nội dung từng `shot`, gắn nhãn `tags` và nhận diện sản phẩm. |
| 3 | `scan_trends` / `trend_scan` | `io` | Bg (0) | `trends/scan_job.py` | Quét thủ công toàn bộ `watch_items` đang bật, chấm điểm Outlier và xếp hàng phân tích. |
| 4 | `auto_scan_trends` | `io` | Bg (0) | `trends/auto_hunter.py` | Nhân viên săn xu hướng tự động theo chu kỳ (1h–24h), quét bù khi mở máy, giữ dự phòng quota, lọc HOT và báo Telegram. |
| 5 | `analyse_trend` | `io` | Pinned/Bg | `trends/links.py` & `analyse.py` | Tải video xu hướng (`yt-dlp`), bóc tách khung hình/nhịp cắt (`rea-video`) và trích xuất công thức Hook. |
| 6 | `plan` | `io` | User (10) | `pipeline/plan_request.py` | Viết kịch bản phân cảnh chi tiết từ Kho Shot + Công thức xu hướng + Kiểm chứng thông số (`check_plan_facts`). |
| 7 | `replan` | `io` | User (10) | `pipeline/replan.py` | Viết lại kịch bản mới thay thế bản cũ (giữ lịch sử `supersedes_id` để không lặp lại tập cảnh cũ). |
| 8 | `render` | `compute` | User (10) | `pipeline/render.py` | Quy trình 5 bước FFmpeg: cắt cảnh → nối → lồng tiếng TTS → đốt phụ đề ASS + trộn nhạc `-14 LUFS` → kiểm định QC. |
| 9 | `restyle_video` | `compute` | User (10) | `pipeline/restyle.py` | Đổi nhanh kiểu chữ phụ đề / nhạc nền từ `render_cache` mà không cần cắt ghép hay đọc lại giọng TTS. |
| 10 | `studio` | `compute` | User (10) | `studio/agent.py` | Dựng video bằng mã React/Remotion do AI viết, có vòng tự chấm điểm Vision và tự sửa code (`v1` → `v2`). |
| 11 | `broll_suggest` | `io` | Bg (0) | `pipeline/broll_suggest.py` | Gợi ý câu lệnh quay/sinh cảnh phụ (B-roll) khi kho cảnh thiếu tư liệu. |
| 12 | `batch_run` | `io` | User (10) | `pipeline/batch_studio.py` | Sản xuất hàng loạt biến thể Hook A/B/C × nhiều phong cách phụ đề từ Sản phẩm, Xu hướng hoặc Prompt. |
| 13 | `localize_extract` | `compute` | User (10) | `pipeline/localize.py` | Bóc tách nhạc nền/giọng nói và nhận diện lời thoại gốc bằng Whisper cho luồng Việt hóa. |
| 14 | `localize_render` | `compute` | User (10) | `pipeline/localize.py` | Làm mờ phụ đề ngoại ngữ cũ, lồng giọng tiếng Việt khớp thời lượng và xuất thành phẩm Việt hóa. |
| 15 | `news_render` | `compute` | User (10) | `pipeline/news_studio.py` | Tổng hợp tin bài thành kịch bản bản tin ngắn, ghép ảnh minh họa + giọng đọc tin tức và xuất MP4. |
| 16 | `novel_render` | `compute` | User (10) | `pipeline/novel_studio.py` | Chia chương truyện dài thành chuỗi phân cảnh hình ảnh chuyển động + giọng kể chuyện. |
| 17 | `podcast_render` | `compute` | User (10) | `pipeline/podcast_studio.py` | Dựng video đối thoại 2 người dẫn (Host A & Host B) với giọng đọc xen kẽ mẫu chính xác 48kHz. |
| 18 | `lipsync_render` | `compute` | User (10) | `pipeline/lipsync_studio.py` | Đồng bộ khẩu hình khuôn mặt nhân vật khớp với file âm thanh lời thoại. |
| 19 | `muse_storyboard_assemble` | `compute` | User (10) | `muse_gateway/storyboard.py` | Điều phối đa tài khoản trên Muse Gateway sinh ảnh/video nhân vật nhất quán rồi ráp thành video hoàn chỉnh. |
| 20 | `editor_render` | `compute` | User (10) | `pipeline/editor.py` | Kết xuất dự án chỉnh sửa thủ công từ trình dựng Timeline trực quan. |
| 21 | `workflow_run` | `compute` | User (10) | `pipeline/workflow_engine.py` | Thực thi đồ thị kéo thả DAG (`Nhân vật / Sản phẩm / Tin tức -> Cảnh -> Giọng -> Xuất MP4 -> Gói đăng`). |
| 22 | `autopilot_tick` / `download_model` | `io` | Bg (0) | `autopilot.py` / `models_manager.py` | Tự động duyệt & đăng bài theo khung giờ vàng; tải mô hình AI cục bộ (Whisper, Piper, LipSync...). |

---

## 5. Chi Tiết 5 Nhánh Vận Hành Theo Mục Đích Kênh

1. **Kênh Bán Hàng / Thương Hiệu Có Quay Thật (`Strict Footage` hoặc `Hybrid Remix`):**
   - Nạp thông tin thật vào `/products` → Tải clip quay thô vào `/footage` (tự chạy `analyse` + `describe` ra Kho Shot) → Quét xu hướng ngành ở `/trends` → Bấm **Nhận ý tưởng** → Kiểm tra lời bình tại `/videos/[id]` → Xuất gói `.zip` 5 MXH tại `/approval`.
2. **Kênh Chuyển Ngữ / Reup Nội Dung Quốc Tế (`Hybrid Remix` hoặc `Full AI`):**
   - Tìm video ngoại đang lên xu hướng tại `/trends` → Bấm nút **Việt hóa** trên thẻ video (hoặc dán link tại `/localize`) → Hệ thống tách nhạc gốc + dịch lời khớp âm tiết → Sửa câu chữ nếu cần → Xuất MP4 lồng tiếng Việt.
3. **Kênh Thử Nghiệm Tốc Độ Cao / Performance Marketing (`/batch`):**
   - Chọn 1 xu hướng hoặc 1 danh sách chủ đề → Bấm **Tạo A/B** → Hệ thống nhân bản tự động các góc mở đầu khác nhau (Gợi tò mò / Bằng chứng trực diện / Thúc giục) phối với các kiểu chữ khác nhau để test hiệu quả giữ chân 3 giây đầu.
4. **Kênh Nội Dung AI Không Cần Quay Máy (`Full AI`):**
   - Vận hành trực tiếp trên các Studio chuyên biệt: **Tin tức** (`/news`), **Truyện kể** (`/novel`), **Podcast 2 MC** (`/podcast`), **Nhân vật ảo nhép môi** (`/characters` + `/lipsync`), hoặc **Đạo diễn phân cảnh AI** (`/muse`). Mọi đầu ra đều hội tụ về bảng `videos` để dùng chung bộ phụ đề, chuẩn hóa `-14 LUFS` và đóng gói đăng bài.
5. **Tự Động Hóa Đầu-Cuối Bằng Đồ Thị Kéo Thả (`/workflows` + `/autopilot`):**
   - Nối chuỗi khối xử lý cố định thành 1 mẫu quy trình cho kênh và kết hợp với lịch đăng tự động.

---

## 6. Báo Cáo Tự Rà Soát Các Điểm Nghẽn Hiện Tại (Dành Cho Claude Review)

Khi chuyển từ bài toán gốc của V1 (*chỉ làm video cho một xưởng trang sức bạc thủ công*) sang V2 (*phục vụ nhiều kênh với các chủ đề hoàn toàn khác nhau*), rà soát thực tế trên mã nguồn cho thấy **4 nhóm vấn đề kiến trúc cần được đánh giá và chuẩn hóa**:

### Vấn đề 1 — Còn 20 vị trí dính cứng ngữ cảnh "Trang sức bạc thủ công / S925" trong Prompt AI
Mặc dù tầng cơ sở dữ liệu (`workspaces.niche`) và bộ đề xuất xu hướng (`trends/suggest.py`) đã đọc động theo tên & ngành hàng của Workspace, **10 file xử lý cốt lõi từ thời V1 vẫn đang gắn cứng vai trò "thương hiệu trang sức bạc thủ công"**:
- `src/videocreator/pipeline/plan_prompts.py` (dòng 39, 44, 121, 189): Prompt lập kịch bản và Fact-Checker vẫn viết *"cho thương hiệu trang sức bạc thủ công"*, *"tuổi bạc S925, S950"*, khiến khi nhận đề xuất ở kênh ngành khác, văn phong kịch bản vẫn bị kéo về đồ thủ công/trang sức.
- `src/videocreator/pipeline/plan_validate.py` (dòng 188): Tiêu đề dự phòng mặc định là `"Video trang sức bạc"`.
- `src/videocreator/trends/analyse.py` (dòng 120): Prompt phân tích video xu hướng vẫn đóng vai *"chuyên gia phân tích cấu trúc video ngắn ngành trang sức bạc thủ công"*.
- `src/videocreator/pipeline/describe.py` (dòng 21, 37): Prompt AI Vision đọc cảnh quay thật vẫn tìm *"món trang sức trong khung hình"*.
- `src/videocreator/pipeline/quality_score.py` (dòng 131, 153): Prompt chấm điểm chất lượng video đầu ra vẫn chấm theo tiêu chí trang sức bạc.
- `src/videocreator/studio/prompts.py` (dòng 9) & `studio/plan.py` (dòng 154): Prompt Remotion Studio và câu mô tả mặc định còn nhắc trang sức thủ công.
- `src/videocreator/pipeline/broll_suggest.py`, `broll_generate.py`, `broll_ideas.py`: Luật cấm/cho phép khi sinh B-roll vẫn xoay quanh *"bàn thợ kim hoàn, bụi bạc, lửa khò"*.

### Vấn đề 2 — Độ cô lập dữ liệu (`Workspace Isolation`) chưa đồng đều 100% ở các mô-đun cũ
- Các bảng mới của V2 (`trend_items`, `watch_items`, `suggestions`, `videos`, `batch_runs`, `localize_projects`, `news_projects`, `novel_projects`, `podcast_scripts`, `workflows`) đã có cột `workspace_id`.
- Tuy nhiên, một số hàm tổng hợp gốc từ V1 như `summarize_shot_library()` và `winning_formulas_summary()` trong `src/videocreator/trends/suggest.py` hoặc `list_products()` trong `src/videocreator/pipeline/planner.py` vẫn đang truy vấn toàn cục trên `app.db` mà chưa lọc chặt theo `workspace_id`, dễ gây nhiễu ngữ cảnh khi người dùng nuôi nhiều kênh khác hẳn ngành nhau trên cùng một máy.

### Vấn đề 3 — Khoảng trống tư liệu hình ảnh khi Kênh mới chưa có Kho Footage thật
- Luồng `Xu hướng -> Đề xuất -> Lập kịch bản` vốn được thiết kế với giả định người dùng đã có sẵn Kho Shot phong phú.
- Khi thử nghiệm kênh mới tinh (0 footage), hệ thống hiện mới dừng ở mức tạo **Nền Studio Chuyển Động** tạm để không bị lỗi quy trình. Chưa có bước tự động nối thẳng từ *Phân cảnh kịch bản đang thiếu hình* (`missing_shots`) sang **Bộ sinh ảnh/video AI** (ví dụ Muse Gateway hoặc tích hợp Google Flow / Gemini Image + Veo theo cơ chế xoay vòng tài khoản) để lấp đầy hình ảnh minh họa theo từng câu thoại.

### Vấn đề 4 — Trải nghiệm điều hướng khi có tới 9 Studios trên thanh công cụ
- Hiện tại giao diện mở ra nhiều lối đi song song (`/trends`, `/videos`, `/batch`, `/localize`, `/news`, `/novel`, `/podcast`, `/characters`, `/lipsync`, `/muse`, `/editor`, `/studio`, `/workflows`). Với người dùng đổi sang xây một kênh mới, việc biết *"Kênh của tôi nên đi qua 3 màn hình nào là ngắn gọn và hiệu quả nhất?"* vẫn phụ thuộc nhiều vào tự tìm hiểu thay vì giao diện tự thu gọn theo `niche` / mẫu kênh (Channel Blueprint).

---

## 7. Gợi Ý Câu Hỏi Để Bạn Gửi Kèm File Này Cho Claude Review

Bạn có thể đính kèm file `.md` này vào Claude kèm lời nhắn ngắn sau (nhớ điền chủ đề kênh mới bạn đang thử vào ngoặc vuông):

> *"Tôi đang dùng phần mềm Video Creator V2 có kiến trúc và luồng tác vụ như trong file đính kèm. Trước đây tôi dùng cho kênh bán nhẫn bạc, hiện tại tôi chuyển sang xây kênh mới về chủ đề **[ĐIỀN CHỦ ĐỀ KÊNH MỚI CỦA BẠN]**. Dựa trên tài liệu kiến trúc và 4 nhóm vấn đề ở Mục 6, hãy giúp tôi review:*
> *1. Với chủ đề kênh mới này, luồng tác vụ (pipeline) tối ưu nhất trên phần mềm nên đi qua những bước nào, bỏ qua những bước nào?*
> *2. Cần thiết kế lại hệ thống Prompt theo `Workspace Profile` (ngành hàng, chân dung khán giả, giọng văn, luật kiểm chứng) như thế nào để thay thế triệt để 20 chỗ đang gắn cứng ngành trang sức bạc ở Mục 6.1?*
> *3. Có điểm nghẽn kiến trúc, rủi ro mất đồng bộ dữ liệu giữa các Workspace, hoặc cải tiến nào giúp tự động hóa khâu tạo hình ảnh/video minh họa khi kênh không có video quay thật không?"*
