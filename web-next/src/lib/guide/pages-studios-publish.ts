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
    route: "/news",
    title: "Studio Tin tức → Video Điểm tin",
    clusterId: "adapt",
    clusterLabel: "Studio chuyển thể",
    isStudio: true,
    studioOrder: 3,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Biến một bài báo hoặc bản tin văn bản thành video điểm tin ngắn có khung dẫn chương trình chuyên nghiệp, tự động giữ nguyên con số/ngày tháng chính xác để không sai lệch thông tin.",
    doBefore: [
      {
        label: "Nhân vật & Ảnh AI (/characters)",
        href: "/characters",
        reason: "Tạo sẵn MC dẫn bản tin cố định (tùy chọn nhưng giúp kênh chuyên nghiệp hơn hẳn).",
      },
    ],
    prerequisites: [
      "Nội dung văn bản bài tin hoặc đường link nguồn tin + ảnh minh họa sự kiện (hoặc cảnh Shot liên quan).",
    ],
    steps: [
      {
        title: "Nhập tiêu đề, dán nội dung bài báo & chọn MC dẫn tin",
        detail:
          "Điền rõ tên nguồn tin (ví dụ VnExpress, CafeF...) để hiển thị trích dẫn minh bạch trên khung hình.",
        buttonLabel: "Tạo Bản Tin",
      },
      {
        title: "Bấm 'Tóm tắt & Giữ số liệu' để kiểm chứng con số",
        detail:
          "Hệ thống rút gọn thành lời đọc súc tích 30–60 giây và đối chiếu từng con số %, giá tiền, ngày tháng với bài gốc để cảnh báo nếu thiếu/lệch.",
        buttonLabel: "Tóm tắt & Giữ số liệu",
      },
      {
        title: "Bấm 'Xuất MP4 + Gói .zip'",
        detail:
          "Ghép giao diện bản tin, thanh chữ chạy, giọng đọc MC và phụ đề thành video hoàn chỉnh.",
        buttonLabel: "Xuất MP4 + Gói .zip",
      },
    ],
    outputWhere:
      "Tải trực tiếp MP4 / gói .zip ngay tại dự án bản tin và tự động gửi sang Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Cảnh báo lệch số liệu sau khi bấm Tóm tắt",
        fix: "Đọc dòng cảnh báo màu vàng, sửa lại lời đọc sao cho các con số khớp chính xác với bài gốc trước khi bấm xuất MP4.",
      },
    ],
    keywords: "tin tuc news bao chi diem tin giu so lieu mc",
  },
  {
    route: "/novel",
    title: "Studio Truyện & Tiểu thuyết → Chuỗi Video nhiều tập",
    clusterId: "adapt",
    clusterLabel: "Studio chuyển thể",
    isStudio: true,
    studioOrder: 4,
    studioBadge: "Chính thức",
    allowedPolicies: ["hybrid_remix", "full_ai"],
    policyNote:
      "Bị khóa ở kênh 'Hàng thật (strict_footage)'. Cần chọn Workspace có chính sách 'Phối trộn' hoặc 'AI hoàn toàn'.",
    purpose:
      "Nạp văn bản truyện dài hoặc tiểu thuyết nhiều chương, tự động tách chương thông minh, phân giọng người dẫn truyện và nhân vật, ghép nền minh họa để xuất lần lượt từng tập phim nghe truyện.",
    doBefore: [
      {
        label: "Nhân vật & Ảnh AI (/characters)",
        href: "/characters",
        reason: "Tạo bộ ảnh bối cảnh hoặc nhân vật chính để dùng xuyên suốt bộ truyện.",
      },
    ],
    prerequisites: [
      "Workspace đang đặt chế độ 'Phối trộn' hoặc 'AI hoàn toàn' + nội dung văn bản truyện (có thể chia theo 'Chương 1', 'Chương 2'...).",
    ],
    steps: [
      {
        title: "Đặt tên bộ truyện, dán nội dung văn bản & bấm 'Tạo Dự Án Truyện'",
        detail:
          "Hệ thống tự động cắt văn bản dài thành danh sách các chương/tập có độ dài vừa phải để người nghe không bị ngợp.",
        buttonLabel: "Tạo Dự Án Truyện",
      },
      {
        title: "Kiểm tra danh sách chương & chọn giọng kể chuyện",
        detail:
          "Xem độ dài từng chương, chỉnh tiêu đề tập (Tập 1, Tập 2...) và chọn giọng đọc trầm ấm phù hợp thể loại truyện.",
      },
      {
        title: "Bấm 'Xuất tiếp chương còn thiếu' (hoặc xuất từng chương)",
        detail:
          "Nút thông minh này chỉ dựng những chương chưa có MP4 nên hôm sau bạn dán thêm chương mới vào cũng không bị dựng trùng lại tập cũ.",
        buttonLabel: "Xuất tiếp chương còn thiếu",
      },
    ],
    outputWhere:
      "Mỗi chương hoàn tất tạo thành 1 tập video riêng trong dự án truyện và tự động xếp vào Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Trang hiện thông báo bị chặn bởi chính sách 'strict_footage'",
        fix: "Bấm ô chọn Workspace góc trên bên trái, chuyển sang kênh có chính sách 'AI hoàn toàn' hoặc tạo một Workspace mới riêng cho kênh kể truyện.",
      },
    ],
    keywords: "truyen novel tieu thuyet ke chuyen nhieu tap chuong",
  },
  {
    route: "/podcast",
    title: "Studio Podcast & Đối thoại Sóng nhạc",
    clusterId: "adapt",
    clusterLabel: "Studio chuyển thể",
    isStudio: true,
    studioOrder: 5,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Tạo video đối thoại 2 người dẫn (Host & Khách mời) hoặc độc thoại radio tâm sự/kiến thức với hiệu ứng sóng âm thanh (Waveform) chuyển động nhịp nhàng theo giọng nói của từng người.",
    doBefore: [
      {
        label: "Nhân vật & Ảnh AI (/characters)",
        href: "/characters",
        reason: "Tạo ảnh đại diện tròn cho 2 người dẫn (MC A và MC B) để hiển thị sáng đèn khi tới lượt ai nói.",
      },
    ],
    prerequisites: [
      "Chủ đề cuộc trò chuyện hoặc kịch bản các lượt lời qua lại giữa 2 người (ví dụ Người A hỏi, Người B giải đáp).",
    ],
    steps: [
      {
        title: "Đặt tiêu đề tập Podcast, chọn 2 giọng đọc đối đáp (ví dụ 1 Nam - 1 Nữ)",
        detail:
          "Nhập các lượt thoại hoặc nhờ AI triển khai cuộc trò chuyện tự nhiên xoay quanh chủ đề bạn đưa ra.",
        buttonLabel: "Tạo Tập Podcast",
      },
      {
        title: "Kiểm tra kịch bản lượt lời & kiểu sóng nhạc",
        detail:
          "Chỉnh lại câu chữ cho đời thường, ngắn gọn như đang trò chuyện thật.",
      },
      {
        title: "Bấm 'Xuất MP4' để tổng hợp giọng đôi & sóng âm",
        detail:
          "Hệ thống thu âm từng lượt lời, nối nhịp nghỉ tự nhiên, vẽ sóng nhạc trực quan và chuẩn hóa âm lượng -14 LUFS.",
        buttonLabel: "Xuất MP4",
      },
    ],
    outputWhere:
      "Phát thử ngay trong trang Podcast và tự động đưa sang Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Hai nhân vật nói cùng một giọng giống hệt nhau",
        fix: "Hãy chọn 2 mã giọng khác nhau rõ rệt cho Người dẫn 1 và Người dẫn 2 (ví dụ Hoài My Nữ và Nam Minh Nam) trước khi bấm Xuất MP4.",
      },
    ],
    keywords: "podcast song nhac waveform doi thoai 2 mc radio",
  },
  {
    route: "/studio",
    title: "Studio AI Đồ họa Chuyển động (Remotion)",
    clusterId: "edit",
    clusterLabel: "Dựng & Phong cách",
    isStudio: true,
    studioOrder: 6,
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
    studioOrder: 8,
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
    route: "/lipsync",
    title: "Studio Nhép môi Chân dung (Thử nghiệm)",
    clusterId: "adapt",
    clusterLabel: "Studio chuyển thể",
    isStudio: true,
    studioOrder: 9,
    studioBadge: "Thử nghiệm",
    allowedPolicies: ["hybrid_remix", "full_ai"],
    policyNote:
      "Tính năng thử nghiệm (truy cập qua thanh tìm kiếm Ctrl+K hoặc đường dẫn /lipsync). Bị khóa ở kênh 'Hàng thật (strict_footage)'.",
    purpose:
      "Tạo video nhân vật chân dung đọc lời thoại kèm chuyển động nhịp miệng (hiện chạy ở chế độ xem trước nhịp âm thanh cục bộ hoặc nối qua backend nhép môi chuyên dụng).",
    doBefore: [
      {
        label: "Nhân vật & Ảnh AI (/characters)",
        href: "/characters",
        reason: "Chuẩn bị ảnh chân dung nhìn thẳng rõ khuôn mặt.",
      },
    ],
    prerequisites: [
      "Workspace ở chế độ 'Phối trộn' hoặc 'AI hoàn toàn' + ảnh chân dung + đoạn lời thoại ngắn.",
    ],
    steps: [
      {
        title: "Chọn nhân vật / ảnh chân dung & nhập lời thoại",
        detail:
          "Giữ câu thoại súc tích dưới 30 giây để tốc độ xử lý nhanh và tự nhiên nhất.",
      },
      {
        title: "Chọn giọng đọc & bấm tạo video nhép môi",
        detail:
          "Nếu chưa gắn GPU backend ngoài, bản xuất sẽ gắn nhãn vàng 'lipsync_waveform_preview' để bạn kiểm tra bố cục và giọng đọc trước.",
      },
    ],
    outputWhere:
      "Lưu kết quả tại trang /lipsync và hàng chờ Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Không thấy mục Nhép môi trên thanh menu trái",
        fix: "Đây là Studio thử nghiệm nên được ẩn gọn khỏi menu chính; bạn mở nhanh bằng phím tắt Ctrl+K gõ 'lipsync' hoặc bấm nút Mở trang ngay từ Hướng dẫn này.",
      },
    ],
    keywords: "nhep moi lipsync chan dung avatar thu nghiem",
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
      "Mẫu phong cách và nhạc nền lưu vào kênh hiện tại, tự động áp dụng khi xuất video ở /videos, /batch và các Studio.",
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
    doAfter: [{ label: "Kênh tự động (Autopilot)", href: "/autopilot" }],
    commonErrors: [
      {
        problem: "Xuất video ở Studio Tin tức / Việt hóa / Truyện xong không biết tệp nằm đâu",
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
    route: "/autopilot",
    title: "Kênh Tự động (Autopilot)",
    clusterId: "publish",
    clusterLabel: "Phát hành",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    policyNote:
      "Các nguồn tự động 'Việt hóa xu hướng' và 'Muse Video' tự khóa nếu kênh đang đặt chính sách 'Hàng thật (strict_footage)'.",
    purpose:
      "Cài đặt lịch trình để phần mềm tự động lặp lại chu trình tìm ý tưởng → sinh kịch bản → dựng video theo số lượng giới hạn mỗi ngày và đẩy sẵn vào hàng chờ duyệt cho bạn.",
    doBefore: [
      {
        label: "Tự sản xuất & duyệt tay 3–5 video mẫu trước",
        href: "/approval",
        reason: "Đảm bảo giọng đọc, mẫu phụ đề và kho cảnh của kênh đã hoàn chỉnh trước khi cho chạy tự động.",
      },
    ],
    prerequisites: [
      "Khóa AI ổn định, hạn mức ngân sách ngày phù hợp và kho dữ kiện/cảnh quay đủ dùng.",
    ],
    steps: [
      {
        title: "Chọn nguồn nội dung tự động & tần suất chạy",
        detail:
          "Chọn số video tối đa sinh ra mỗi ngày và khung giờ chạy để không vượt chi phí mong muốn.",
      },
      {
        title: "Bấm 'Lưu Quy Tắc' để kích hoạt lịch trình",
        detail:
          "Có thể bấm 'Chạy ngay' một chu kỳ thử nghiệm để xem hệ thống tạo video đầu tiên thế nào.",
        buttonLabel: "Lưu Quy Tắc / Chạy ngay",
      },
    ],
    outputWhere:
      "Các video do Autopilot tạo ra đều đi vào Duyệt & Lịch đăng (/approval) để bạn kiểm soát an toàn trước khi đăng.",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Autopilot đến giờ nhưng không sinh video mới",
        fix: "Kiểm tra xem hàng đợi nền ở thanh đáy màn hình có đang bị bấm 'Tạm dừng' hay hạn mức chi tiêu ngày đã đầy hay không.",
      },
    ],
    keywords: "kenh tu dong autopilot quy tac chay dinh ky hen gio",
  },
  {
    route: "/guide",
    title: "Trung tâm Hướng dẫn Sử dụng Toàn diện",
    clusterId: "overview",
    clusterLabel: "Trợ giúp",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Sổ tay cầm tay chỉ việc ngay trong phần mềm cho người mới lẫn người vận hành chuyên sâu: từ Lộ trình bắt đầu tự đánh dấu, 5 luồng công việc chuẩn, cách dùng 9 Studio đến bảng giải thích nhãn vàng và xử lý sự cố.",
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
