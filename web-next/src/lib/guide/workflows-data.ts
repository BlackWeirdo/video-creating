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
    id: "faceless_ai_channels",
    title: "Luồng 3: Xây kênh nội dung AI không lộ mặt (Muse Studio & Storyboard)",
    subtitle:
      "Biến ý tưởng câu chuyện hoặc kịch bản nhiều phân cảnh thành chuỗi video định kỳ bằng Muse Studio và nhân vật AI mà không cần tự quay.",
    bestFor: "Kênh hoạt hình / điện ảnh AI, kể chuyện minh họa, nội dung sáng tạo",
    estimatedTime: "5–12 phút mỗi tập",
    allowedPolicies: ["hybrid_remix", "full_ai"],
    blockedReasonByPolicy: {
      strict_footage:
        "Kênh 'Hàng thật (strict_footage)' khóa Muse Storyboard vì không cho phép dùng ảnh/video AI thay cảnh thật. Hãy tạo thêm một Workspace mới đặt chế độ 'AI hoàn toàn (full_ai)' để vận hành các kênh nội dung này tách biệt với kênh bán hàng.",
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
        title: "Phân tích phân cảnh trong Muse Studio",
        route: "/muse",
        routeLabel: "Muse Studio (Storyboard)",
        summary:
          "Nhập ý tưởng câu chuyện tại thẻ Storyboard Nối Cảnh trong Muse Studio (/muse) để chia thành các phân cảnh liên kết đồng nhất.",
        keyAction: "Phân tích Phân cảnh",
      },
      {
        stepNum: 4,
        title: "Sinh các clip cảnh rồi bấm Dựng MP4 Hoàn Chỉnh",
        route: "/muse",
        routeLabel: "Muse Studio",
        summary:
          "Kiểm tra từng câu lệnh cảnh, sinh song song qua dàn tài khoản Muse rồi bấm ghép nối kèm lời đọc và phụ đề thành tệp MP4.",
        keyAction: "Dựng MP4 Hoàn Chỉnh",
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
];
