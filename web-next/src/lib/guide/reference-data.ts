import type {
  AdvancedTopicGuide,
  CpuModelGuide,
  FallbackBadgeGuide,
  GlossaryItem,
  TelegramCommandGuide,
  TroubleshootingItem,
} from "./types.ts";

export const GLOSSARY_ITEMS: GlossaryItem[] = [
  {
    term: "Workspace (Không gian thương hiệu)",
    plainMeaning:
      "Giống như các ngăn hồ sơ tách biệt cho từng kênh hoặc từng shop. Sản phẩm, cảnh quay, nhân vật và lịch đăng của kênh A hoàn toàn không bị lẫn sang kênh B.",
    whereUsed: "Ô chọn góc trên cùng bên trái màn hình",
  },
  {
    term: "Chính sách nội dung (content_policy)",
    plainMeaning:
      "Hàng rào bảo vệ kênh gồm 3 mức: 'Hàng thật (strict_footage)' chỉ cho dùng video tự quay; 'Phối trộn (hybrid_remix)' cho phép Việt hóa/AI nhưng phải chèn ít nhất 1 cảnh thật; 'AI hoàn toàn (full_ai)' mở khóa mọi công cụ AI & Việt hóa 100%.",
    whereUsed: "Cài đặt lúc tạo Workspace hoặc Bước 2 Thiết lập (/welcome)",
  },
  {
    term: "Footage & Shot (Video gốc & Cảnh cắt ngắn)",
    plainMeaning:
      "Footage là tệp video dài bạn quay thô bằng điện thoại (ví dụ dài 1 phút). Khi tải lên, máy tự cắt nhỏ thành nhiều đoạn ngắn 2–5 giây gọi là các 'Shot' để lắp ghép linh hoạt vào từng câu thoại.",
    whereUsed: "Kho Footage & Shot (/footage)",
  },
  {
    term: "Hook (Câu mở đầu 3 giây)",
    plainMeaning:
      "Câu nói hoặc hình ảnh xuất hiện ngay 3 giây đầu tiên quyết định người xem dừng lại coi tiếp hay lướt bỏ qua.",
    whereUsed: "Xu hướng (/trends), Kịch bản (/videos), Hàng loạt A/B (/batch)",
  },
  {
    term: "Ngân sách âm tiết (Syllable budget)",
    plainMeaning:
      "Số tiếng tối đa câu dịch tiếng Việt được phép có để người lồng tiếng đọc vừa khít thời gian câu nói gốc mà không bị tua nhanh méo tiếng.",
    whereUsed: "Studio Việt hóa & Remix (/localize)",
  },
  {
    term: "Dựng phim / Kết xuất (Render)",
    plainMeaning:
      "Công đoạn máy tự động trộn lời đọc, nhạc nền, cảnh quay và đốt chữ phụ đề thành tệp video .MP4 hoàn chỉnh cuối cùng.",
    whereUsed: "Mọi Studio & trang Kịch bản",
  },
  {
    term: "Chuẩn âm lượng -14 LUFS",
    plainMeaning:
      "Mức độ to rõ chuẩn quốc tế của TikTok, YouTube Shorts và Reels. Phần mềm tự cân chỉnh để video của bạn không bị quá nhỏ tiếng hoặc rè vỡ loa.",
    whereUsed: "Tự động áp dụng khi xuất mọi tệp MP4",
  },
  {
    term: "Hàng đợi 2 làn (Tiến trình nền)",
    plainMeaning:
      "Thanh dưới đáy màn hình chia việc làm 2 làn riêng: Làn 'Tải / Đăng' (quét xu hướng, tải video, đăng bài) và Làn 'Xử lý video' (tách cảnh, xuất MP4) giúp máy không bị treo đơ khi bấm nhiều việc cùng lúc.",
    whereUsed: "Thanh Tiến trình nền dưới đáy mọi trang",
  },
  {
    term: "Gói 5 MXH (.zip)",
    plainMeaning:
      "Một tệp nén tải về máy chứa sẵn video MP4 kèm 5 bản nội dung chữ (tiêu đề, mô tả, bộ hashtag riêng) cho TikTok, YouTube Shorts, Reels, Facebook và Threads để bạn sao chép đăng ngay.",
    whereUsed: "Duyệt & Lịch đăng (/approval) và Chi tiết Video",
  },
  {
    term: "Mô hình AI CPU cục bộ",
    plainMeaning:
      "Các bộ não AI nhỏ gọn tải về ổ cứng máy tính của bạn để tách nhạc, chép lời nói, xóa chữ hoặc tách nền ảnh hoàn toàn miễn phí, không cần mạng hay trả tiền API theo lượt.",
    whereUsed: "Cài đặt → Mô hình AI CPU (/settings?tab=models)",
  },
  {
    term: "Nhãn vàng Dự phòng (Simulation / Fallback)",
    plainMeaning:
      "Khi thiếu khóa API hoặc chưa tải mô hình AI CPU, phần mềm không văng lỗi dừng ngang mà dùng thuật toán cơ bản thay thế tạm và gắn nhãn màu vàng báo rõ để bạn biết cách nâng cấp lên AI thật.",
    whereUsed: "Hiển thị cạnh kết quả video/âm thanh khi thiếu model hoặc khóa",
  },
  {
    term: "Tệp ghép nối (Sidecar / Pairing)",
    plainMeaning:
      "Các thông tin đi kèm bên cạnh tệp video như phụ đề rời (.srt), ảnh thu nhỏ (thumbnail) và dữ kiện nguồn giúp đối chiếu truy vết video tạo từ sản phẩm nào.",
    whereUsed: "Gói xuất bản & Quản trị dữ liệu",
  },
];

export const FALLBACK_BADGE_GUIDES: FallbackBadgeGuide[] = [
  {
    flag: "tts_tone_placeholder",
    badgeText: "Âm báo thay giọng đọc (TTS dự phòng)",
    whyItAppears:
      "Máy đang không kết nối được dịch vụ giọng đọc mạng (Edge TTS) và cũng chưa cài giọng đọc tiếng Việt offline.",
    howToUpgradeRealAi:
      "Kiểm tra mạng Internet cho giọng Edge miễn phí, hoặc tải mô hình giọng Việt offline 'vieneu_tts_vi' trong Cài đặt → Mô hình AI CPU.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải giọng Việt CPU",
  },
  {
    flag: "audio_sep_midside_fallback",
    badgeText: "Tách nhạc cơ bản (Mid-Side FFmpeg)",
    whyItAppears:
      "Chưa tải mô hình AI tách lời chuyên sâu nên hệ thống lọc kênh âm thanh giữa bằng FFmpeg (nhạc nền có thể còn lẫn chút tiếng vọng).",
    howToUpgradeRealAi:
      "Vào Cài đặt → Mô hình AI CPU tải mô hình 'uvr_mdx_kim_vocal2' (chỉ 64 MB) để tách sạch giọng gốc và giữ nguyên nhạc nền.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải UVR tách nhạc",
  },
  {
    flag: "asr_silencedetect_placeholder",
    badgeText: "Chia câu theo khoảng lặng (Chưa chép lời AI)",
    whyItAppears:
      "Video ngoại được cắt mốc thời gian dựa trên nhịp nghỉ âm thanh vì máy chưa tải bộ nhận diện giọng nói Whisper.",
    howToUpgradeRealAi:
      "Tải 'faster_whisper_small' (465 MB) hoặc 'faster_whisper_medium' (độ chính xác cao hơn) tại Cài đặt → Mô hình AI CPU.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải Faster-Whisper",
  },
  {
    flag: "translation_pending",
    badgeText: "Chờ dịch thuật (Giữ nguyên câu gốc)",
    whyItAppears:
      "Chưa có khóa AI đám mây (Claude/Gemini) và cũng chưa tải bộ dịch đa ngữ offline nên cột lời Việt chưa tự dịch được.",
    howToUpgradeRealAi:
      "Thêm khóa GEMINI_API_KEY / ANTHROPIC_API_KEY, hoặc tải mô hình dịch offline 'nllb_200_distilled_600m_ct2' (601 MB).",
    upgradeHref: "/settings?tab=keys",
    upgradeLabel: "Cài khóa AI dịch thuật",
  },
  {
    flag: "offline_nllb_translation",
    badgeText: "Dịch máy cục bộ (NLLB Offline)",
    whyItAppears:
      "Bản dịch được thực hiện miễn phí trên CPU bằng mô hình NLLB (không gọi Claude/Gemini). Câu chữ đúng nghĩa nhưng đôi khi chưa mượt bằng biên tập viên.",
    howToUpgradeRealAi:
      "Đọc chuốt nhẹ câu chữ ở bảng song ngữ hoặc thêm khóa Claude / Gemini nếu muốn văn phong bắt tai tự nhiên hơn.",
    upgradeHref: "/settings?tab=keys",
    upgradeLabel: "Mở Kho Khóa API",
  },
  {
    flag: "diarization_single_speaker_fallback",
    badgeText: "Gộp chung 1 người nói",
    whyItAppears:
      "Chưa tải mô hình phân biệt giọng nhiều người nói nên mọi câu thoại trong video ngoại đang gán chung cho Người nói 1.",
    howToUpgradeRealAi:
      "Tải nhẹ mô hình 'speaker_embedding_onnx' (27 MB) tại Cài đặt → Mô hình AI CPU, hoặc tự chọn lại vai nói từng dòng trong bảng Việt hóa.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải model phân vai (27 MB)",
  },
  {
    flag: "ocr_inpaint_delogo_fallback",
    badgeText: "Làm mờ vùng phụ đề cũ (Delogo cơ bản)",
    whyItAppears:
      "Đang dùng bộ làm mờ khung cố định thay vì AI tô xóa chữ thông minh.",
    howToUpgradeRealAi:
      "Tải mô hình 'paddle_lama_inpaint' (199 MB) tại Cài đặt → Mô hình AI CPU để tự phát hiện vị trí chữ ngoại và xóa mịn hơn.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải model xóa phụ đề cũ",
  },
  {
    flag: "ai_image_canvas_placeholder",
    badgeText: "Nền đồ họa chuyển sắc tự động (Canvas)",
    whyItAppears:
      "Kịch bản chưa có cảnh quay Shot cũng chưa cấu hình dịch vụ vẽ ảnh AI nên máy tự dựng phông nền chuyển màu chữ động để xuất thử bố cục.",
    howToUpgradeRealAi:
      "Nạp cảnh quay thật vào Kho Footage (/footage), hoặc thêm khóa FAL_API_KEY / bật Muse Gateway nếu làm kênh AI.",
    upgradeHref: "/footage",
    upgradeLabel: "Nạp Footage / Cấu hình Ảnh AI",
  },
  {
    flag: "cutout_colorkey_fallback",
    badgeText: "Tách phông đơn sắc cơ bản",
    whyItAppears:
      "Ảnh nhân vật được lọc nền bằng màu phông đơn giản do chưa có mô hình tách nền AI.",
    howToUpgradeRealAi:
      "Tải mô hình 'rembg_u2net' (168 MB) ở Cài đặt → Mô hình AI CPU để tách tóc và viền áo mượt sạch.",
    upgradeHref: "/settings?tab=models",
    upgradeLabel: "Tải rembg tách nền",
  },
  {
    flag: "lipsync_waveform_preview",
    badgeText: "Xem trước khung nhịp âm thanh (Chưa gắn GPU Lipsync)",
    whyItAppears:
      "Studio Nhép môi đang chạy chế độ xem trước cục bộ trên CPU không có card rời chuyên dụng.",
    howToUpgradeRealAi:
      "Dùng để kiểm tra lời thoại & khung hình; khi cần nhép khẩu hình thực tế hãy kết nối máy chủ GPU ngoài hoặc dùng Muse Studio.",
    upgradeHref: "/muse",
    upgradeLabel: "Mở Muse Studio",
  },
  {
    flag: "muse_video_partial",
    badgeText: "Muse Storyboard hoàn tất một phần cảnh",
    whyItAppears:
      "Trong chuỗi nhiều phân cảnh của Muse Storyboard có 1–2 cảnh gặp giới hạn hàng đợi nên được thay tạm bằng cảnh dự phòng để không hỏng cả bộ phim.",
    howToUpgradeRealAi:
      "Mở lại dự án trong Muse Studio bấm sinh lại riêng cảnh bị thiếu rồi ghép MP4 một lần nữa.",
    upgradeHref: "/muse",
    upgradeLabel: "Kiểm tra trong Muse Studio",
  },
];

export const CPU_MODEL_GUIDES: CpuModelGuide[] = [
  {
    id: "faster_whisper_small",
    name: "Faster-Whisper Small (Nhận diện giọng nói đa ngữ)",
    sizeMb: 465,
    usedFor: "Chép lời tự động video tiếng Trung, Anh, Nhật, Hàn, Việt ra từng câu kèm mốc giây chính xác.",
    neededWhen: "Rất nên tải đầu tiên nếu bạn dùng Studio Việt hóa & Remix (/localize).",
  },
  {
    id: "faster_whisper_medium",
    name: "Faster-Whisper Medium (Chép lời độ chính xác cao)",
    sizeMb: 1460,
    usedFor: "Nhận diện chuẩn hơn các video nói nhanh, nhiều thuật ngữ hoặc lẫn tiếng ồn ngoài trời.",
    neededWhen: "Tải khi máy có RAM ≥ 16 GB và thường xuyên Việt hóa clip nói lướt nhanh.",
  },
  {
    id: "uvr_mdx_kim_vocal2",
    name: "UVR MDX Kim Vocal 2 (Tách giọng & Giữ nhạc nền)",
    sizeMb: 64,
    usedFor: "Tách riêng tiếng người nói gốc bỏ đi nhưng vẫn giữ lại tiếng nhạc nền và tiếng động hiệu ứng của video.",
    neededWhen: "Nhẹ chỉ 64 MB — bắt buộc nên tải khi làm Việt hóa & Remix.",
  },
  {
    id: "speaker_embedding_onnx",
    name: "Speaker Embedding ONNX (Phân biệt người nói)",
    sizeMb: 27,
    usedFor: "Nhận biết video có mấy người đang đối thoại để tự chia Giọng A, Giọng B không bị lẫn.",
    neededWhen: "Nên tải kèm với Faster-Whisper khi Việt hóa clip phỏng vấn / tiểu phẩm nhiều vai.",
  },
  {
    id: "vieneu_tts_vi",
    name: "VieNeu TTS Tiếng Việt (Giọng đọc Offline)",
    sizeMb: 401,
    usedFor: "Đọc lời thoại tiếng Việt ngay trên CPU máy tính kể cả khi mất mạng Internet.",
    neededWhen: "Tải khi muốn chủ động giọng đọc nội bộ không phụ thuộc mạng ngoài.",
  },
  {
    id: "paddle_lama_inpaint",
    name: "Paddle OCR + LaMa Inpaint (Dò & Xóa chữ phụ đề cũ)",
    sizeMb: 199,
    usedFor: "Tự tìm vùng có chữ Trung/Anh cứng trên video gốc và tô xóa nền trước khi đè phụ đề tiếng Việt mới.",
    neededWhen: "Tải khi Việt hóa video Douyin có sẵn dòng chữ cứng giữa màn hình.",
  },
  {
    id: "nllb_200_distilled_600m_ct2",
    name: "Meta NLLB-200 600M (Dịch thuật 200 ngôn ngữ Offline)",
    sizeMb: 601,
    usedFor: "Dịch câu thoại ngoại sang tiếng Việt trực tiếp trên máy khi không muốn tốn hạn mức API Claude/Gemini.",
    neededWhen: "Tải làm phương án dự phòng miễn phí khi hết hạn mức API ngày.",
  },
  {
    id: "rembg_u2net",
    name: "Rembg U2Net (Tách phông nền ảnh chân dung & sản phẩm)",
    sizeMb: 168,
    usedFor: "Xóa phông nền ảnh chụp thành ảnh PNG trong suốt chỉ bằng 1 cú nhấp.",
    neededWhen: "Tải khi tạo MC dẫn bản tin hoặc cắt ảnh sản phẩm tại trang Nhân vật & Ảnh AI (/characters).",
  },
];

export const TROUBLESHOOTING_ITEMS: TroubleshootingItem[] = [
  {
    symptom: "Quét xu hướng báo khóa đỏ hoặc hiện 0 kết quả trả về",
    cause:
      "Tài khoản Apify hết tiền ($0.00), chưa nhập khóa API nguồn tương ứng, hoặc từ khóa quá hẹp.",
    solution:
      "Mở trang Xu hướng (/trends) nhìn bảng đèn Xanh/Vàng/Đỏ để biết chính xác nguồn nào đang thiếu điều kiện. Bạn luôn có thể dùng Google Trends miễn phí hoặc dán link lẻ không cần Apify.",
    actionHref: "/trends",
    actionLabel: "Mở Xu hướng kiểm tra",
  },
  {
    symptom: "Tải video lên Kho Footage báo lỗi bắt chọn sản phẩm ('no_product')",
    cause:
      "Bạn đã gạt tắt dòng 'Cảnh hậu trường / quy trình' nhưng quên chưa tích chọn mặt hàng nào ở danh sách sản phẩm.",
    solution:
      "Tích chọn ít nhất 1 sản phẩm mà video đó quay, hoặc bật xanh lại nút gạt 'Cảnh hậu trường / quy trình (không gắn sản phẩm cố định)'.",
    actionHref: "/footage",
    actionLabel: "Mở Kho Footage",
  },
  {
    symptom: "Đã bấm Xuất video ở Studio xong xuôi nhưng tìm không thấy tệp MP4 ở đâu",
    cause:
      "Theo quy trình kiểm soát an toàn, mọi Studio đều gom thành phẩm về một trạm duyệt chung thay vì để rải rác.",
    solution:
      "Vào menu Phát hành → 'Duyệt & Lịch đăng' (/approval) (nhớ chọn đúng Workspace ở góc trái trên) sẽ thấy ngay video nằm chờ bạn xem lại và tải Gói .zip.",
    actionHref: "/approval",
    actionLabel: "Mở Duyệt & Lịch đăng",
  },
  {
    symptom: "Nhập khóa Anthropic Claude qua bên thứ 3 nhưng gọi AI vẫn báo lỗi xác thực (401/403)",
    cause:
      "Công tắc chế độ Claude đang để ở 'Anthropic chính hãng' nên phần mềm gửi khóa của bạn tới máy chủ gốc của Anthropic thay vì máy chủ đại lý.",
    solution:
      "Vào Cài đặt → Kho Khóa API, gạt chọn 'Dùng qua bên thứ 3 (Proxy)', điền đúng Base URL nhà cung cấp, dán khóa vào ô Bên thứ 3, bấm Lưu rồi bấm 'Kiểm tra kết nối Claude'.",
    actionHref: "/settings?tab=keys",
    actionLabel: "Chỉnh nguồn Claude",
  },
  {
    symptom: "Xuất tệp sao lưu .vcx báo lỗi thất bại ngay khi bấm tải",
    cause:
      "Mật khẩu đặt cho tệp sao lưu ngắn dưới 8 ký tự (chuẩn mã hóa yêu cầu tối thiểu 8 ký tự).",
    solution:
      "Nhập mật khẩu dài từ 8 ký tự trở lên tại thẻ Sao lưu & Khôi phục (.vcx) rồi bấm tải lại.",
    actionHref: "/settings?tab=backup",
    actionLabel: "Mở Sao lưu .vcx",
  },
  {
    symptom: "Video xuất ra phát tiếng bíp thay vì tiếng người đọc lời thoại",
    cause:
      "Máy mất kết nối tới dịch vụ giọng đọc mạng lúc đang dựng và chưa có mô hình giọng offline dự phòng (hiện nhãn vàng tts_tone_placeholder).",
    solution:
      "Kiểm tra kết nối mạng rồi bấm Dựng lại, hoặc vào Cài đặt → Mô hình AI CPU tải sẵn 'vieneu_tts_vi' để đọc tiếng Việt offline mọi lúc.",
    actionHref: "/settings?tab=models",
    actionLabel: "Tải giọng Việt Offline",
  },
  {
    symptom: "Tác vụ nằm mãi ở trạng thái 'Đang chờ (queued)' không chịu chạy",
    cause:
      "Hàng đợi tiến trình nền đang ở chế độ Tạm dừng hoặc có một video dài phía trước đang xử lý.",
    solution:
      "Nhìn xuống thanh Tiến trình nền sát đáy màn hình: nếu nút đang hiện chữ 'Tiếp tục' (màu vàng), hãy bấm vào đó để mở khóa cho hàng đợi chạy tiếp.",
  },
  {
    symptom: "Vào Studio Việt hóa / Truyện / Nhép môi thấy khóa không cho bấm tạo dự án",
    cause:
      "Workspace hiện tại đang đặt chính sách 'Hàng thật (strict_footage)' nên tự động khóa các công cụ dùng video ngoại hoặc ảnh AI giả lập.",
    solution:
      "Bấm vào tên Workspace góc trên bên trái → Tạo Workspace mới chọn chính sách 'Phối trộn (hybrid_remix)' hoặc 'AI hoàn toàn (full_ai)' cho kênh nội dung đó.",
  },
  {
    symptom: "Studio AI Remotion chạy xong bước đầu nhưng dừng ở 'awaiting_confirm'",
    cause:
      "Đây là bước dừng chủ động để bạn duyệt bản phác thảo bố cục trước khi tốn tài nguyên kết xuất video đồ họa.",
    solution:
      "Mở phiên thiết kế trong /studio (bấm F5 nếu cần), xem danh sách cảnh rồi bấm nút 'Xác nhận & Xuất Video'.",
    actionHref: "/studio",
    actionLabel: "Mở Studio Remotion",
  },
  {
    symptom: "Dán link Douyin Trung Quốc vào Việt hóa báo không tải được tệp nguồn",
    cause:
      "Một số link Douyin yêu cầu xác thực trình duyệt hoặc link rút gọn chứa chữ quảng cáo thừa ở đầu/cuối.",
    solution:
      "Chỉ giữ lại đúng đường dẫn https://... hoặc tải tệp MP4 về máy trước rồi chọn tải tệp trực tiếp từ máy tính trong trang Việt hóa (/localize) là chắc chắn 100% thành công.",
    actionHref: "/localize",
    actionLabel: "Mở Việt hóa & Remix",
  },
];

export const TELEGRAM_COMMANDS: TelegramCommandGuide[] = [
  {
    command: "/menu",
    role: "viewer",
    description: "Mở bảng nút bấm điều khiển nhanh ngay trong khung chat Telegram.",
  },
  {
    command: "/help",
    role: "viewer",
    description: "Xem danh sách toàn bộ câu lệnh Bot hỗ trợ.",
  },
  {
    command: "/status",
    role: "viewer",
    description: "Xem trạng thái máy chủ, số tác vụ đang chạy, hàng chờ duyệt và chi tiêu AI hôm nay.",
  },
  {
    command: "/schedule",
    role: "viewer",
    description: "Xem danh sách các bài viết đã lên lịch sắp đăng lên mạng xã hội.",
  },
  {
    command: "/report [week]",
    role: "viewer",
    description: "Xem báo cáo tổng hợp sản lượng sản xuất trong ngày (hoặc gõ '/report week' để xem cả tuần).",
  },
  {
    command: "/pending",
    role: "approver",
    description: "Liệt kê các video đang chờ duyệt kèm nút bấm Duyệt / Từ chối từ xa trên điện thoại.",
  },
  {
    command: "/trends",
    role: "approver",
    description: "Xem nhanh các xu hướng mới nhất vừa quét được.",
  },
  {
    command: "/scan",
    role: "approver",
    description: "Ra lệnh cho máy tính ở nhà/văn phòng bắt đầu quét xu hướng mới ngay lập tức.",
  },
  {
    command: "/link <url>",
    role: "approver",
    description: "Gửi 1 đường link TikTok/Reels bất kỳ để máy phân tích công thức giữ chân từ xa.",
  },
  {
    command: "/create",
    role: "approver",
    description: "Khởi tạo nhanh tác vụ sinh kịch bản & sản xuất video mới.",
  },
  {
    command: "/pause",
    role: "approver",
    description: "Tạm dừng hàng đợi xử lý nền từ xa (khi muốn giữ máy rảnh).",
  },
  {
    command: "/resume",
    role: "approver",
    description: "Cho hàng đợi xử lý nền tiếp tục chạy lại.",
  },
  {
    command: "/vid [8s] [9:16] <mô tả>",
    role: "approver",
    description: "Gửi lệnh sinh nhanh clip AI qua Muse Gateway ngay từ điện thoại.",
  },
  {
    command: "/img <mô tả>",
    role: "approver",
    description: "Gửi lệnh vẽ ảnh AI từ câu mô tả gửi về khung chat.",
  },
  {
    command: "/voice <văn bản>",
    role: "approver",
    description: "Chuyển đoạn chữ thành tệp âm thanh giọng đọc gửi trả lại qua Telegram.",
  },
  {
    command: "/setup",
    role: "approver",
    description: "Xem tóm tắt kiểm tra cấu hình kênh & kết nối hiện tại.",
  },
];

export const ADVANCED_TOPIC_GUIDES: AdvancedTopicGuide[] = [
  {
    id: "telegram_remote",
    title: "Điều khiển & Duyệt video từ xa qua Telegram Bot (16 câu lệnh)",
    summary:
      "Đi ra ngoài chỉ cần cầm điện thoại vẫn xem được tiến độ máy tính ở nhà, gửi link TikTok về cho máy phân tích và bấm Duyệt đăng video ngay trong khung chat.",
    href: "/settings",
    hrefLabel: "Cấu hình Telegram trong Cài đặt",
    whenToUse:
      "Khi chủ shop hoặc quản lý muốn duyệt bài nhanh trên điện thoại mà không cần ngồi trước máy tính.",
    steps: [
      "Mở Telegram nhắn tin cho @BotFather → gõ /newbot → nhận mã TELEGRAM_BOT_TOKEN rồi lưu vào Cài đặt → Kho Khóa API.",
      "Nhắn cho @userinfobot để lấy dãy số ID cá nhân của bạn.",
      "Vào Cài đặt → Giao diện & Hệ thống: bật Telegram Bot, điền ID nhóm/cá nhân vào 'Allowed Chat IDs' (quyền xem) và điền ID người quản lý vào 'Approver User IDs' (quyền bấm duyệt & ra lệnh).",
      "Mở đoạn chat với Bot gõ /menu hoặc /pending để trải nghiệm nút duyệt trực tiếp.",
    ],
    notes: [
      "Hệ thống bảo mật 2 lớp: ai không nằm trong danh sách ID cho phép sẽ bị Bot từ chối hoàn toàn.",
      "5 lệnh xem báo cáo dành cho mọi thành viên nhóm; 11 lệnh điều khiển & duyệt chỉ người có ID trong Approver mới bấm được.",
    ],
  },
  {
    id: "autopilot_ops",
    title: "Vận hành Kênh Tự động (Autopilot) an toàn không sợ lố ngân sách",
    summary:
      "Thiết lập dây chuyền tự sản xuất video mới mỗi ngày nhưng vẫn giữ chốt chặn kiểm duyệt của con người và trần chi tiêu USD cứng.",
    href: "/autopilot",
    hrefLabel: "Mở Kênh tự động (/autopilot)",
    whenToUse:
      "Chỉ bật sau khi bạn đã tự làm tay ít nhất 3–5 video ưng ý về giọng đọc, mẫu chữ và kho cảnh.",
    steps: [
      "Đặt trần 'Hạn mức chi phí API / ngày (USD)' tại Cài đặt (ví dụ $2–$5/ngày) để máy tự dừng nếu chạm trần.",
      "Mở /autopilot, chọn nguồn đầu vào phù hợp với chính sách của kênh (kênh Hàng thật chỉ dùng sản phẩm & cảnh thật).",
      "Giới hạn số lượng nhỏ (1–3 video/ngày) trong tuần đầu rồi mới tăng dần.",
      "Mỗi sáng vào /approval (hoặc gõ /pending trên Telegram) xem lướt và bấm Duyệt đăng.",
    ],
    notes: [
      "Autopilot luôn đẩy video về trạng thái Chờ duyệt chứ không tự ý đăng thẳng nếu kênh bật chế độ kiểm duyệt.",
    ],
  },
  {
    id: "workflow_dag",
    title: "Thiết kế Sơ đồ Quy trình Tùy biến (Workflow DAG)",
    summary:
      "Dành cho người vận hành nâng cao muốn ghép nối chuỗi bước xử lý riêng biệt thành một kịch bản tự động có thể xuất/nhập tệp JSON.",
    href: "/workflows",
    hrefLabel: "Mở Quy trình Workflow (/workflows)",
    whenToUse:
      "Khi đội nhóm có công thức sản xuất cố định nhiều công đoạn lặp đi lặp lại cho hàng chục sản phẩm.",
    steps: [
      "Mở /workflows, chọn các khối chức năng theo thứ tự một chiều từ đầu vào tới đầu ra.",
      "Bấm 'Lưu Đồ Thị' để hệ thống xác thực không có vòng lặp lỗi.",
      "Bấm 'Chạy Quy Trình' hoặc bấm 'Xuất JSON' để gửi công thức chuẩn đó cho nhân sự máy khác nhập vào dùng ngay.",
    ],
    notes: [
      "Mỗi Workspace lưu danh sách sơ đồ riêng nên không ảnh hưởng sang kênh khác.",
    ],
  },
  {
    id: "key_pool_and_muse",
    title: "Xoay vòng nhiều Khóa API & Quản trị Dàn tài khoản Muse Gateway",
    summary:
      "Tránh bị nghẽn giới hạn lượt gọi (Rate Limit 429) khi sản xuất số lượng lớn bằng cách xoay vòng khóa và theo dõi sức khỏe tài khoản Muse.",
    href: "/settings?tab=muse",
    hrefLabel: "Mở Quản trị Muse & Khóa API",
    whenToUse:
      "Khi xưởng nội dung chạy hàng chục video mỗi ngày hoặc chạy Muse Storyboard liên tục.",
    steps: [
      "Ở Cài đặt → Kho Khóa API: cấu hình cả khóa chính (ví dụ Claude) lẫn khóa dự phòng (GEMINI_API_KEY) để khi một bên bận hệ thống vẫn có đường dự phòng.",
      "Ở Cài đặt → Muse Gateway: kiểm tra số lượng tài khoản Ready / Busy / Cooldown trước khi bắn lô lớn trong /muse.",
    ],
    notes: [
      "Khi tài khoản Muse báo Cooldown, hệ thống tự chờ hết thời gian nghỉ rồi đưa vào dùng lại mà không làm mất tác vụ đang xếp hàng.",
    ],
  },
  {
    id: "vcx_backup_restore",
    title: "Chuyển máy hoặc Sao lưu Toàn bộ Hệ thống bằng tệp mã hóa .vcx",
    summary:
      "Đóng gói toàn bộ Workspaces, sản phẩm, kịch bản, quy trình và cả 21 khóa API vào 1 tệp .vcx duy nhất được mã hóa mật khẩu.",
    href: "/settings?tab=backup",
    hrefLabel: "Mở Sao lưu & Khôi phục (.vcx)",
    whenToUse:
      "Định kỳ cuối mỗi tuần, trước khi cài lại Windows, hoặc khi bàn giao cấu hình chuẩn sang máy tính mới cho nhân viên.",
    steps: [
      "Vào Cài đặt → Sao lưu & Khôi phục (.vcx).",
      "Đặt mật khẩu bảo vệ dài tối thiểu 8 ký tự (nhớ ghi lại mật khẩu này!) rồi bấm 'Tải tệp sao lưu .vcx'.",
      "Trên máy mới: cài Video Creator V2 → vào đúng thẻ này → chọn tệp .vcx + nhập mật khẩu → bấm 'Khôi phục gói .vcx'.",
    ],
    notes: [
      "Trước khi ghi đè khôi phục, phần mềm luôn tự động lưu lại một bản dự phòng (pre-restore-*.vcx) của máy hiện tại nên cực kỳ an toàn.",
    ],
  },
];
