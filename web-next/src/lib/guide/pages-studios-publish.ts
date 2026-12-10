import type { PageGuide } from "./types.ts";

export const STUDIOS_AND_PUBLISH_GUIDES: PageGuide[] = [
  {
    route: "/localize",
    title: "Studio Việt hóa & Hybrid Remix",
    clusterId: "adapt",
    clusterLabel: "Studio chuyển thể",
    isStudio: true,
    studioOrder: 2,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    policyNote:
      "Kênh 'Hàng thật' chỉ mở chế độ Xuất khẩu đa ngữ từ video gốc của bạn; muốn Việt hóa video ngoại cần kênh 'Phối trộn' (bắt buộc tráo ≥1 Shot thật) hoặc 'AI hoàn toàn'.",
    purpose:
      "Chuyển ngữ video nước ngoài (Douyin, Bilibili, TikTok, YouTube) sang tiếng Việt trọn gói: tách giữ nhạc nền gốc, nhận diện nhiều người nói, dịch khớp độ dài câu, xóa mờ phụ đề cũ, tráo cảnh hàng thật và lồng tiếng Việt mới.",
    doBefore: [
      {
        label: "Mô hình AI CPU (/settings?tab=models)",
        href: "/settings?tab=models",
        reason: "Tải faster_whisper_small (chép lời), uvr_mdx_kim_vocal2 (tách nhạc) và paddle_lama_inpaint (xóa chữ cũ) để đạt chất lượng thật 100%.",
      },
      {
        label: "Kho Footage & Shot (/footage)",
        href: "/footage",
        reason: "Nếu dùng chế độ 'Phối trộn (hybrid_remix)', cần có sẵn ít nhất 1 cảnh Shot thật để tráo vào video.",
      },
    ],
    prerequisites: [
      "Đường link video ngoại hoặc tệp MP4 tải sẵn trong máy + khóa AI (Claude/Gemini, hoặc mô hình dịch offline NLLB).",
    ],
    steps: [
      {
        title: "Dán link / chọn tệp MP4, chọn Chế độ & bấm 'Tạo Dự Án'",
        detail:
          "Chọn đúng 1 trong 3 chế độ: Phối trộn tráo cảnh thật (hybrid_remix), Việt hóa toàn phần (reup_vi - chỉ kênh AI hoàn toàn), hoặc Xuất khẩu quốc tế (intl_export).",
        buttonLabel: "Tạo Dự Án",
      },
      {
        title: "Bấm 'Tách lời & Dịch' và chờ bảng câu thoại hiện ra",
        detail:
          "Hệ thống tách lời nói khỏi nhạc nền, nhận diện câu thoại gốc kèm mốc thời gian và dịch sang tiếng Việt vừa vặn số âm tiết.",
        buttonLabel: "Tách lời & Dịch",
      },
      {
        title: "Kiểm tra bảng song ngữ, phân giọng người nói & chọn Shot tráo cảnh",
        detail:
          "Đọc lại cột lời Việt, gán giọng Nam/Nữ cho từng vai nói, và chọn mã cảnh Shot thật ở dòng muốn chèn hình sản phẩm của shop.",
      },
      {
        title: "Bấm 'Xuất video' để ghép lồng tiếng & phụ đề mới",
        detail:
          "Phần mềm tự động làm mờ dòng chữ ngoại cũ (nếu bật), lồng giọng Việt ăn khớp tốc độ nói, giữ nhạc nền gốc và đốt phụ đề tiếng Việt.",
        buttonLabel: "Xuất video",
      },
    ],
    outputWhere:
      "Xem trước MP4 ngay trong dự án Việt hóa, đồng thời tự động tạo bản ghi chờ duyệt tại Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Bấm Xuất video ở chế độ 'Phối trộn' báo lỗi chưa gắn cảnh thay thế",
        fix: "Chế độ Phối trộn (hybrid_remix) bắt buộc ít nhất 1 câu thoại phải được chọn cảnh quay thật (replace_shot_id) từ Kho Shot của bạn.",
      },
      {
        problem: "Hiện nhãn vàng 'asr_silencedetect_placeholder' hoặc 'audio_sep_midside_fallback'",
        fix: "Máy chưa tải mô hình Whisper / UVR nên đang dùng thuật toán cắt khoảng lặng dự phòng. Hãy vào Cài đặt → Mô hình AI CPU tải 2 mô hình đó rồi chạy lại 'Tách lời & Dịch'.",
      },
    ],
    keywords: "viet hoa localize hybrid remix reup douyin bilibili tach nhac long tieng",
  },
  {
    route: "/studio",
    title: "Studio AI Đồ họa Chuyển động (Remotion)",
    clusterId: "edit",
    clusterLabel: "Dựng & Phong cách",
    isStudio: true,
    studioOrder: 3,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Thiết kế video đồ họa chuyển động (Motion Graphics), infographic số liệu, giới thiệu tính năng sản phẩm hoặc chữ nghệ thuật bằng câu lệnh tiếng Việt qua quy trình 2 bước: Lên bố cục trước → Duyệt bố cục rồi mới Xuất MP4.",
    doBefore: [
      {
        label: "Sản phẩm & Dữ kiện (/products)",
        href: "/products",
        reason: "Chuẩn bị sẵn các điểm nhấn số liệu hoặc thông điệp ngắn cần làm hiệu ứng chuyển động.",
      },
    ],
    prerequisites: [
      "Khóa AI (Claude hoặc Gemini) đã sẵn sàng để sinh bản thiết kế bố cục cảnh chuyển động.",
    ],
    steps: [
      {
        title: "Bước 1 — Mô tả ý tưởng video đồ họa & bấm 'Chạy Phiên Thiết Kế'",
        detail:
          "Ghi rõ màu sắc chủ đạo, các ý chính muốn hiện ra lần lượt và thời lượng mong muốn.",
        buttonLabel: "Chạy Phiên Thiết Kế",
      },
      {
        title: "Bước 2 — Xem bản kế hoạch cảnh (trạng thái 'awaiting_confirm')",
        detail:
          "Đợi vài giây để AI lên danh sách các lớp hiệu ứng (hoặc bấm F5 làm mới). Nếu muốn đổi màu/chữ, nhập yêu cầu vào ô 'Tinh chỉnh' để AI sửa lại bố cục.",
        buttonLabel: "Tinh chỉnh",
      },
      {
        title: "Bước 3 — Bấm 'Xác nhận & Xuất Video' để kết xuất MP4",
        detail:
          "Khi đã ưng ý bản thiết kế, bấm xác nhận để bộ máy Remotion kết xuất từng khung hình mượt mà ra tệp MP4.",
        buttonLabel: "Xác nhận & Xuất Video",
      },
    ],
    outputWhere:
      "Tệp MP4 hiển thị trong phiên thiết kế tại /studio và tự động chuyển về Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Bấm 'Chạy Phiên Thiết Kế' xong chờ mãi chưa thấy tệp MP4",
        fix: "Studio Remotion làm việc theo 2 bước an toàn: sau bước 1 phiên dừng ở trạng thái 'awaiting_confirm' để chờ bạn xem bố cục. Bạn cần bấm 'Xác nhận & Xuất Video' thì máy mới bắt đầu xuất MP4!",
      },
    ],
    keywords: "studio ai remotion do hoa chuyen dong motion graphics awaiting confirm",
  },
  {
    route: "/editor",
    title: "Trình dựng Trực quan (FreeCut & Ghép Nhanh Đa Đoạn)",
    clusterId: "edit",
    clusterLabel: "Dựng & Phong cách",
    isStudio: true,
    studioOrder: 4,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Dành cho lúc bạn muốn tự tay cắt gọt, sắp xếp thứ tự nhiều đoạn clip theo ý mình trên dòng thời gian (Timeline FreeCut) hoặc nối nhanh nhiều đoạn MP4 kèm nhạc nền chỉ trong vài cú nhấp chuột.",
    doBefore: [
      {
        label: "Kho Footage & Shot (/footage)",
        href: "/footage",
        reason: "Có sẵn các tệp video hoặc clip đã xuất trước đó cần cắt ghép lại.",
      },
    ],
    prerequisites: [
      "Các đoạn video MP4 trên máy hoặc mã tài nguyên sẵn có trong kênh.",
    ],
    steps: [
      {
        title: "Chọn 1 trong 2 thẻ làm việc phù hợp nhu cầu",
        detail:
          "Thẻ 'Trình dựng FreeCut (Nhúng)' dùng khi cần cắt tỉa chi tiết trên timeline nhiều lớp; thẻ 'Ghép Nhanh Đa Đoạn' dùng khi muốn nối gọn nhiều clip theo thứ tự.",
      },
      {
        title: "Với Ghép Nhanh Đa Đoạn: Chọn các đoạn clip & đặt điểm cắt đầu-cuối",
        detail:
          "Sắp xếp thứ tự trước-sau, chọn hiệu ứng chuyển cảnh mượt và nhạc nền đi kèm.",
      },
      {
        title: "Bấm 'Xuất Video Đa Đoạn' để đóng gói MP4",
        detail:
          "FFmpeg nối các đoạn theo chuẩn đồng bộ khung hình và âm lượng chuẩn mạng xã hội.",
        buttonLabel: "Xuất Video Đa Đoạn",
      },
    ],
    outputWhere:
      "Video dựng xong lưu vào danh sách video của kênh và chuyển thẳng tới Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Ghép 2 video một dọc (9:16) một ngang (16:9) bị viền đen",
        fix: "Hệ thống tự căn khung an toàn để không méo hình. Nên chọn các clip cùng tỷ lệ khung hình của kênh để hiển thị tràn viền đẹp nhất.",
      },
    ],
    keywords: "trinh dung editor freecut cat ghep timeline ghep nhanh da doan",
  },
  {
    route: "/video-style",
    title: "Phong cách Phụ đề & Thư viện Âm thanh",
    clusterId: "edit",
    clusterLabel: "Dựng & Phong cách",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Thiết kế diện mạo thương hiệu cho video của kênh: cỡ chữ, màu viền phụ đề, hiệu ứng chữ nhảy màu Karaoke theo từng tiếng nói, vị trí đóng dấu (Watermark) và kho nhạc nền không bản quyền.",
    doBefore: [],
    prerequisites: [
      "Các tệp nhạc nền MP3/WAV không dính bản quyền nếu bạn muốn dùng nhạc riêng của shop.",
    ],
    steps: [
      {
        title: "Chỉnh phông chữ, màu sắc & vị trí phụ đề trên khung xem trước",
        detail:
          "Đặt phụ đề cao hơn đáy màn hình khoảng 18–22% để khi đăng lên TikTok/Reels không bị dòng mô tả bài viết che khuất chữ.",
      },
      {
        title: "Bấm 'Lưu Mẫu Phong Cách'",
        detail:
          "Đặt tên dễ nhớ (ví dụ 'Phụ đề Vàng Đen Bán Hàng') và đặt làm mặc định cho kênh nếu muốn mọi video mới tự áp dụng.",
        buttonLabel: "Lưu Mẫu Phong Cách",
      },
      {
        title: "Tải nhạc nền yêu thích lên Thư viện Âm thanh",
        detail:
          "Nhạc nền sẽ được tự động hạ nhỏ âm lượng (auto-ducking) mỗi khi có giọng người đọc lời thoại.",
        buttonLabel: "Tải lên Thư Viện",
      },
    ],
    outputWhere:
      "Mẫu phong cách và nhạc nền lưu vào kênh hiện tại, tự động áp dụng khi xuất video ở /videos và các Studio.",
    doAfter: [{ label: "Kịch bản & Sản xuất", href: "/videos" }],
    commonErrors: [
      {
        problem: "Chữ phụ đề lên điện thoại bị che mất bởi tên kênh TikTok",
        fix: "Tăng thông số lề dưới (Margin Bottom) trong mẫu phong cách rồi bấm 'Lưu Mẫu Phong Cách' để đẩy dòng chữ lên vùng an toàn.",
      },
    ],
    keywords: "phong cach am thanh video style phu de karaoke nhac nen watermark",
  },
  {
    route: "/approval",
    title: "Duyệt Thành phẩm, Kết nối Kênh & Lịch đăng",
    clusterId: "publish",
    clusterLabel: "Phát hành",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Trạm kiểm soát chất lượng cuối cùng của toàn hệ thống! Tất cả video xuất ra từ mọi Studio đều tập kết về đây để bạn xem lại lần cuối, bấm Duyệt, hẹn giờ đăng tự động lên YouTube / TikTok / Facebook / Instagram / Threads hoặc tải Gói 5 MXH (.zip).",
    doBefore: [
      {
        label: "Xuất ít nhất 1 video từ Kịch bản hoặc các Studio",
        href: "/videos",
        reason: "Cần có video đã dựng xong (trạng thái pending_approval) để kiểm duyệt.",
      },
    ],
    prerequisites: [
      "Nếu muốn đăng tự động: cấu hình khóa OAuth trong Cài đặt → Kho Khóa API rồi kết nối kênh ngay trên trang này. Nếu muốn đăng tay bằng điện thoại: không cần kết nối gì cả, chỉ cần tải Gói .zip!",
    ],
    steps: [
      {
        title: "Xem lại video trong danh sách Chờ duyệt",
        detail:
          "Nghe kỹ lời đọc, kiểm tra chính tả phụ đề và điểm chấm chất lượng tự động.",
      },
      {
        title: "Tải 'Gói 5 MXH (.zip)' (nếu đăng thủ công) hoặc Kết nối Kênh MXH",
        detail:
          "Gói .zip đóng gói sẵn tệp MP4 kèm 5 tệp văn bản chứa tiêu đề + mô tả + hashtag viết riêng cho TikTok, Reels, Shorts, Facebook và Threads.",
        buttonLabel: "Gói 5 MXH (.zip)",
      },
      {
        title: "Bấm 'Duyệt đăng' (hoặc 'Duyệt Hàng Loạt') và chọn giờ lên sóng",
        detail:
          "Video không đạt yêu cầu thì bấm 'Từ chối' kèm ghi chú để quay lại sửa kịch bản.",
        buttonLabel: "Duyệt đăng / Duyệt Hàng Loạt",
      },
    ],
    outputWhere:
      "Tệp .zip tải thẳng về máy tính, hoặc bài viết vào lịch hẹn đăng tự động lên các kênh mạng xã hội đã kết nối.",
    doAfter: [{ label: "Chiến dịch & Kanban", href: "/campaigns" }],
    commonErrors: [
      {
        problem: "Xuất video ở Studio Việt hóa / Muse xong không biết tệp nằm đâu",
        fix: "Luôn nằm ngay tại trang Duyệt & Lịch đăng (/approval) này! Hãy chọn đúng Workspace của dự án đó là sẽ thấy video đang chờ duyệt.",
      },
      {
        problem: "Bấm 'Đăng nhập YouTube' hoặc 'Đăng nhập TikTok' báo thiếu Client ID",
        fix: "Vào Cài đặt → Kho Khóa API → mở nhóm 'Đăng bài tự động MXH', làm theo hướng dẫn lấy GOOGLE_CLIENT_ID hoặc TIKTOK_CLIENT_KEY trước, hoặc tải 'Gói 5 MXH (.zip)' để đăng tay ngay không cần chờ duyệt App.",
      },
    ],
    keywords: "duyet bai approval lich dang youtube tiktok facebook threads goi 5 mxh zip",
  },
  {
    route: "/guide",
    title: "Trung tâm Hướng dẫn Sử dụng Toàn diện",
    clusterId: "overview",
    clusterLabel: "Trợ giúp",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Sổ tay cầm tay chỉ việc ngay trong phần mềm cho người mới lẫn người vận hành chuyên sâu: từ Lộ trình bắt đầu tự đánh dấu, các luồng công việc chuẩn, cách dùng Studio đến bảng giải thích nhãn vàng và xử lý sự cố.",
    doBefore: [],
    prerequisites: [
      "Bạn có thể gõ từ khóa bất kỳ vào ô tìm kiếm trên đầu trang để lọc ngay mục đang vướng mắc.",
    ],
    steps: [
      {
        title: "Xem thẻ 'Lộ trình bắt đầu' nếu bạn mới cài phần mềm",
        detail:
          "Làm lần lượt từng bước từ trên xuống dưới; làm xong đâu hệ thống tự đánh dấu ✓ tới đó.",
      },
      {
        title: "Chọn đúng 1 trong '5 Luồng làm việc' theo mục tiêu kênh của bạn",
        detail:
          "Không cần học hết 22 trang cùng lúc! Chỉ cần đi theo đúng 4–5 bước mũi tên của luồng bạn chọn.",
      },
      {
        title: "Mẹo dùng nhanh: Bấm nút '? Hướng dẫn trang này' ở góc trên mọi trang",
        detail:
          "Khi đang thao tác ở bất kỳ Studio nào mà quên bước bấm, mở ngăn trợ giúp bên phải để vừa đọc vừa bấm trực tiếp trên trang mà không bị che màn hình.",
      },
    ],
    outputWhere: "Hiển thị trực tiếp hướng dẫn và các nút nhảy nhanh tới từng trang.",
    doAfter: [{ label: "Quay về Tổng quan", href: "/" }],
    commonErrors: [],
    keywords: "huong dan su dung tro giup guide so tay nguoi moi",
  },
];
