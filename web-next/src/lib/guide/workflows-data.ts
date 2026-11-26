import type { WorkflowGuide } from "./types.ts";

export const WORKFLOW_GUIDES: WorkflowGuide[] = [
  {
    id: "product_real_footage",
    title: "Luồng 1: Làm video bán hàng từ cảnh quay sản phẩm thật",
    subtitle:
      "Dành cho shop thương mại điện tử, thương hiệu riêng có sẵn video quay bằng điện thoại muốn AI viết lời thoại chuẩn thông số và tự cắt ghép.",
    bestFor: "Shop bán hàng thật, xây kênh chính chủ uy tín",
    estimatedTime: "10–15 phút cho video đầu tiên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    steps: [
      {
        stepNum: 1,
        title: "Thiết lập kênh & khóa AI",
        route: "/welcome",
        routeLabel: "Hướng dẫn thiết lập",
        summary:
          "Đặt tên thương hiệu (Workspace), chọn loại kênh 'Hàng thật (strict_footage)', dán ít nhất 1 khóa Gemini hoặc Claude và chọn giọng đọc tiếng Việt.",
        keyAction: "Lưu khóa API ngay → Hoàn tất thiết lập",
        tip: "Gemini API có gói miễn phí rất dễ lấy tại Google AI Studio cho người mới bắt đầu.",
      },
      {
        stepNum: 2,
        title: "Khai báo thông tin sản phẩm thật",
        route: "/products",
        routeLabel: "Sản phẩm & Dữ kiện",
        summary:
          "Nhập tên mặt hàng, giá bán, chất liệu, công dụng nổi bật và các cam kết thật để AI chỉ viết trong phạm vi sự thật, không tự bịa công dụng.",
        keyAction: "Thêm Sản phẩm",
      },
      {
        stepNum: 3,
        title: "Nạp video quay thô & đợi tách cảnh (Shot)",
        route: "/footage",
        routeLabel: "Kho Footage & Shot",
        summary:
          "Tải các đoạn video quay sản phẩm bằng điện thoại lên. Hệ thống tự cắt video dài thành nhiều cảnh ngắn (Shot) từ 2–5 giây để dễ ghép.",
        keyAction: "Tải Video Gốc Lên",
        tip: "Nếu chưa gắn sản phẩm cụ thể, hãy giữ BẬT nút gạt 'Cảnh hậu trường / quy trình' để không bị báo lỗi thiếu sản phẩm.",
      },
      {
        stepNum: 4,
        title: "Sinh kịch bản & bấm Dựng Video",
        route: "/videos",
        routeLabel: "Kịch bản & Sản xuất",
        summary:
          "Chọn sản phẩm vừa tạo để AI viết kịch bản gồm câu mở đầu thu hút (Hook) + thân bài + kêu gọi mua hàng, tự khớp với các cảnh Shot rồi xuất MP4.",
        keyAction: "Tạo Kịch bản → Dựng Video",
      },
      {
        stepNum: 5,
        title: "Xem lại, duyệt đăng hoặc tải Gói 5 MXH (.zip)",
        route: "/approval",
        routeLabel: "Duyệt & Lịch đăng",
        summary:
          "Mọi video dựng xong đều chuyển về đây. Bạn xem lại hình tiếng, bấm Duyệt để hẹn giờ đăng tự động hoặc tải file .zip về đăng tay.",
        keyAction: "Duyệt đăng / Gói 5 MXH (.zip)",
      },
    ],
  },
  {
    id: "trend_to_script",
    title: "Luồng 2: Quét xu hướng đang thịnh hành → Học công thức làm kịch bản",
    subtitle:
      "Tìm xem đối thủ hoặc thị trường đang làm kiểu mở đầu nào hút người xem, bóc tách công thức giữ chân rồi áp vào sản phẩm của bạn.",
    bestFor: "Người bí ý tưởng kịch bản, cần học cấu trúc video triệu lượt xem",
    estimatedTime: "5–10 phút",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    steps: [
      {
        stepNum: 1,
        title: "Cấu hình khóa AI & nguồn quét (nếu quét tự động)",
        route: "/settings?tab=keys",
        routeLabel: "Cài đặt → Kho Khóa API",
        summary:
          "Đảm bảo có khóa Gemini/Claude để phân tích. Nếu muốn quét hàng loạt TikTok/IG/FB hãy thêm APIFY_API_TOKEN hoặc YOUTUBE_API_KEY.",
        keyAction: "Lưu cấu hình & Mã hóa Khóa",
        tip: "Chưa có Apify vẫn dùng được bình thường bằng cách dán từng link video lẻ hoặc dùng Google Trends miễn phí!",
      },
      {
        stepNum: 2,
        title: "Quét xu hướng hoặc dán link video mẫu",
        route: "/trends",
        routeLabel: "Xu hướng & Công thức",
        summary:
          "Nhìn bảng trạng thái Xanh/Vàng/Đỏ để biết nguồn nào sẵn sàng, bấm quét tự động hoặc dán trực tiếp 1 link TikTok/Reels/Shorts cần mổ xẻ.",
        keyAction: "Quét Xu hướng Ngay / Phân tích Liên kết",
      },
      {
        stepNum: 3,
        title: "Đọc công thức giữ chân & chọn đề xuất hay",
        route: "/trends",
        routeLabel: "Đề xuất Kịch bản",
        summary:
          "Xem AI giải thích vì sao 3 giây đầu của video mẫu giữ chân được khán giả, nhịp cắt cảnh nhanh hay chậm và chọn ý tưởng phù hợp nhất.",
        keyAction: "Chuyển đề xuất thành Kịch bản",
      },
      {
        stepNum: 4,
        title: "Ghép vào sản phẩm & cảnh quay của bạn",
        route: "/videos",
        routeLabel: "Kịch bản & Sản xuất",
        summary:
          "Áp công thức vừa học vào sản phẩm thật và kho cảnh Shot của kênh bạn, nghe thử giọng đọc rồi xuất thành video mới hoàn toàn.",
        keyAction: "Lưu Kịch bản → Dựng Video",
      },
      {
        stepNum: 5,
        title: "Kiểm duyệt trước khi lên sóng",
        route: "/approval",
        routeLabel: "Duyệt & Lịch đăng",
        summary:
          "Kiểm tra video thành phẩm tại hàng chờ duyệt và tải gói đăng bài gồm sẵn tiêu đề, mô tả và thẻ hashtag cho 5 mạng xã hội.",
        keyAction: "Duyệt đăng",
      },
    ],
  },
  {
    id: "localize_hybrid_remix",
    title: "Luồng 3: Việt hóa video nước ngoài & Tráo cảnh sản phẩm thật (Hybrid Remix)",
    subtitle:
      "Lấy video giới thiệu hay từ Douyin / Bilibili / TikTok ngoại, tự động tách nhạc nền, dịch sang tiếng Việt vừa khít thời lượng và chèn cảnh hàng thật của bạn vào.",
    bestFor: "Shop nhập hàng, affiliate, kênh review muốn tận dụng ý tưởng ngoại",
    estimatedTime: "8–15 phút",
    allowedPolicies: ["hybrid_remix", "full_ai"],
    blockedReasonByPolicy: {
      strict_footage:
        "Workspace hiện tại đang đặt chế độ 'Hàng thật (strict_footage)' nên hệ thống khóa Việt hóa video ngoại để đảm bảo 100% cảnh quay tự sản xuất (chỉ mở chế độ Xuất khẩu quốc tế từ video của bạn). Muốn Việt hóa kèm tráo cảnh thật, hãy tạo hoặc đổi Workspace sang 'Phối trộn (hybrid_remix)'.",
    },
    steps: [
      {
        stepNum: 1,
        title: "Tải mô hình AI tách nhạc & chép lời trên máy",
        route: "/settings?tab=models",
        routeLabel: "Cài đặt → Mô hình AI CPU",
        summary:
          "Tải mô hình faster_whisper_small (nhận diện lời nói) và uvr_mdx_kim_vocal2 (giữ nhạc nền, tách giọng gốc) để bản lồng tiếng trong trẻo nhất.",
        keyAction: "Tải về mô hình",
        tip: "Chỉ cần tải 1 lần duy nhất về ổ cứng, các lần sau chạy hoàn toàn không tốn phí API.",
      },
      {
        stepNum: 2,
        title: "Chuẩn bị ít nhất 1 cảnh sản phẩm thật (nếu dùng Phối trộn)",
        route: "/footage",
        routeLabel: "Kho Footage & Shot",
        summary:
          "Ở chế độ 'Phối trộn (hybrid_remix)', hệ thống yêu cầu chèn ít nhất 1 cảnh Shot quay thật của bạn để tăng độ tin cậy và tránh trùng lặp bản quyền.",
        keyAction: "Tải Video Gốc Lên",
      },
      {
        stepNum: 3,
        title: "Tạo dự án Việt hóa & bấm Tách lời & Dịch",
        route: "/localize",
        routeLabel: "Việt hóa & Remix",
        summary:
          "Dán link Douyin/TikTok/YouTube hoặc chọn tệp MP4 trong máy, chọn chế độ 'Phối trộn (hybrid_remix)' (hoặc 'Việt hóa 100%' nếu kênh AI hoàn toàn).",
        keyAction: "Tạo Dự Án → Tách lời & Dịch",
      },
      {
        stepNum: 4,
        title: "Chỉnh câu dịch song ngữ, chọn giọng & tráo Shot",
        route: "/localize",
        routeLabel: "Bảng câu thoại Việt hóa",
        summary:
          "Kiểm tra từng dòng dịch sao cho số âm tiết vừa khít thời gian câu gốc, gán giọng đọc cho từng người nói và chọn cảnh Shot thật muốn chèn đè.",
        keyAction: "Xuất video",
      },
      {
        stepNum: 5,
        title: "Duyệt bản Việt hóa hoàn chỉnh",
        route: "/approval",
        routeLabel: "Duyệt & Lịch đăng",
        summary:
          "Xem lại video đã lồng tiếng Việt khớp nhịp + phụ đề mới tại trang Duyệt trước khi đăng lên kênh.",
        keyAction: "Duyệt đăng / Gói 5 MXH (.zip)",
      },
    ],
  },
  {
    id: "faceless_ai_channels",
    title: "Luồng 4: Xây kênh nội dung AI không lộ mặt (Tin tức, Truyện, Podcast, Muse)",
    subtitle:
      "Biến bài báo mới, chương tiểu thuyết dài, kịch bản đối thoại 2 người hoặc câu lệnh mô tả cảnh thành chuỗi video định kỳ mà không cần tự quay.",
    bestFor: "Kênh điểm tin, review truyện, radio tâm sự, hoạt hình / điện ảnh AI",
    estimatedTime: "5–12 phút mỗi tập",
    allowedPolicies: ["hybrid_remix", "full_ai"],
    blockedReasonByPolicy: {
      strict_footage:
        "Kênh 'Hàng thật (strict_footage)' khóa Truyện AI và Muse Storyboard vì không cho phép dùng ảnh AI thay cảnh thật. Hãy tạo thêm một Workspace mới đặt chế độ 'AI hoàn toàn (full_ai)' để vận hành các kênh nội dung này tách biệt với kênh bán hàng.",
    },
    steps: [
      {
        stepNum: 1,
        title: "Tạo MC / Nhân vật đại diện cố định cho kênh",
        route: "/characters",
        routeLabel: "Nhân vật & Ảnh AI",
        summary:
          "Tạo nhân vật mang tên riêng, tải ảnh chân dung tách nền trong suốt và gán giọng đọc cố định để khán giả nhớ mặt - nhớ giọng qua nhiều tập.",
        keyAction: "Tạo Nhân vật mới",
      },
      {
        stepNum: 2,
        title: "Thiết lập mẫu chữ phụ đề & nhạc nền kênh",
        route: "/video-style",
        routeLabel: "Phong cách & Âm thanh",
        summary:
          "Chọn phông chữ dễ đọc trên điện thoại, hiệu ứng chữ chạy Karaoke theo từng từ và âm lượng nhạc nền vừa phải để dùng thống nhất.",
        keyAction: "Lưu Mẫu Phong Cách",
      },
      {
        stepNum: 3,
        title: "Mở đúng Studio theo định dạng nội dung muốn làm",
        route: "/news",
        routeLabel: "Tin tức / Truyện / Podcast / Muse",
        summary:
          "Dán bài báo vào 'Tin tức → Video' (/news), dán tiểu thuyết nhiều chương vào 'Truyện → Video' (/novel), tạo cuộc trò chuyện ở 'Podcast' (/podcast), hoặc nối cảnh AI ở 'Muse Studio' (/muse).",
        keyAction: "Tạo Dự Án trong Studio",
      },
      {
        stepNum: 4,
        title: "Kiểm tra bản tóm tắt / phân cảnh rồi bấm Xuất MP4",
        route: "/novel",
        routeLabel: "Xuất video hàng loạt",
        summary:
          "Đọc lướt nội dung AI đã biên tập (đặc biệt kiểm tra số liệu nếu làm bản tin), sau đó bấm xuất 1 tập hoặc xuất nối tiếp nhiều chương.",
        keyAction: "Xuất MP4",
      },
      {
        stepNum: 5,
        title: "Lên lịch phát sóng đều đặn mỗi ngày",
        route: "/approval",
        routeLabel: "Duyệt & Lịch đăng",
        summary:
          "Duyệt các tập đã xuất và rải lịch đăng vào các khung giờ cố định để nuôi thuật toán đề xuất của nền tảng.",
        keyAction: "Duyệt Hàng Loạt & Hẹn lịch",
      },
    ],
  },
  {
    id: "batch_ab_autopilot",
    title: "Luồng 5: Sản xuất hàng loạt thử nghiệm A/B & Bật Kênh tự động (Autopilot)",
    subtitle:
      "Cùng 1 sản phẩm nhưng sinh ra 3–5 cách mở đầu khác nhau để thử xem câu nào ra đơn tốt nhất, sau đó giao cho máy tự chạy định kỳ.",
    bestFor: "Đội ngũ chạy quảng cáo chuyển đổi, hệ thống nhiều kênh vệ tinh",
    estimatedTime: "15 phút thiết lập, sau đó tự vận hành",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    steps: [
      {
        stepNum: 1,
        title: "Chuẩn bị kho dữ kiện sản phẩm & nhiều góc quay Shot",
        route: "/footage",
        routeLabel: "Sản phẩm & Kho Footage",
        summary:
          "Nạp tối thiểu 8–15 cảnh quay khác nhau (cận cảnh chất liệu, cảnh sử dụng, đóng gói...) để các biến thể A/B có hình ảnh đa dạng.",
        keyAction: "Nạp thêm Footage",
      },
      {
        stepNum: 2,
        title: "Sinh lô biến thể A/B nhiều câu mở đầu (Hook)",
        route: "/batch",
        routeLabel: "Sản xuất hàng loạt (A/B)",
        summary:
          "Chọn sản phẩm mục tiêu, chọn số biến thể muốn sinh cùng lúc để hệ thống tự viết nhiều góc tiếp cận (nỗi đau, so sánh, mở hộp...) và dựng song song.",
        keyAction: "Chạy Lô & Sinh Biến Thể",
      },
      {
        stepNum: 3,
        title: "Kết nối kênh mạng xã hội & duyệt hàng loạt",
        route: "/approval",
        routeLabel: "Duyệt & Lịch đăng",
        summary:
          "Đăng nhập tài khoản YouTube / TikTok (hoặc nhập mã kênh Facebook / Instagram), chọn các video đạt điểm cao để duyệt một lượt.",
        keyAction: "Duyệt Hàng Loạt",
      },
      {
        stepNum: 4,
        title: "Bật quy tắc Kênh tự động (Autopilot) khi đã quen tay",
        route: "/autopilot",
        routeLabel: "Kênh tự động (Autopilot)",
        summary:
          "Đặt chu kỳ chạy tự động, hạn mức số video tối đa mỗi ngày và giữ chế độ qua bước kiểm duyệt để bạn chỉ cần vào bấm Duyệt mỗi sáng.",
        keyAction: "Lưu Quy Tắc / Chạy ngay",
        tip: "Người mới nên tự làm tay 3–5 video đầu tiên cho ưng ý phong cách trước khi bật Autopilot.",
      },
    ],
  },
];
