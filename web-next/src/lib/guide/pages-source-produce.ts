import type { PageGuide } from "./types.ts";

export const SOURCE_AND_PRODUCE_GUIDES: PageGuide[] = [
  {
    route: "/",
    title: "Tổng quan Studio",
    clusterId: "overview",
    clusterLabel: "Tổng quan",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Bảng điều khiển trung tâm giúp bạn nhìn ngay tiến độ Lộ trình bắt đầu, số lượng sản phẩm, cảnh quay, số video đang chờ duyệt, chi phí AI hôm nay và các tác vụ đang chạy ngầm.",
    doBefore: [
      {
        label: "Hướng dẫn thiết lập (/welcome)",
        href: "/welcome",
        reason: "Nếu lần đầu mở phần mềm và chưa đặt tên kênh hoặc khóa AI.",
      },
    ],
    prerequisites: [
      "Chọn đúng thương hiệu (Workspace) ở góc trên thanh menu trái trước khi kiểm tra số liệu.",
    ],
    steps: [
      {
        title: "Làm theo thẻ 'Lộ trình bắt đầu' ở đầu trang",
        detail:
          "Hệ thống tự kiểm tra dữ liệu thật của kênh bạn và đánh dấu ✓ các bước đã xong. Bước nào chưa xong chỉ cần bấm 'Làm ngay →'.",
        buttonLabel: "Làm ngay →",
      },
      {
        title: "Kiểm tra 4 ô thống kê nhanh",
        detail:
          "Bấm trực tiếp vào ô Sản phẩm, Kho Footage, Video Chờ Duyệt hoặc Chi tiêu AI để nhảy thẳng tới trang quản lý tương ứng.",
      },
      {
        title: "Theo dõi tiến trình nền ở dưới trang và thanh đáy",
        detail:
          "Khi quét xu hướng hoặc xuất video, mục 'Tác vụ xử lý gần đây' và thanh Tiến trình nền dưới đáy màn hình sẽ báo đang làm tới bước nào.",
      },
    ],
    outputWhere:
      "Không sinh tệp mới; đây là bàn làm việc dẫn lối sang 5 cụm chức năng chính.",
    doAfter: [
      { label: "Sản phẩm & Dữ kiện", href: "/products" },
      { label: "Việt hóa & Remix", href: "/localize" },
      { label: "Kịch bản & Sản xuất", href: "/videos" },
    ],
    commonErrors: [
      {
        problem: "Số sản phẩm hoặc video hiện bằng 0 dù trước đó đã tạo",
        fix: "Kiểm tra ô chọn Workspace ở góc trên bên trái xem bạn có đang đứng nhầm sang Workspace khác hay không.",
      },
    ],
    keywords: "tong quan dashboard trang chu lo trinh bat dau chi tieu ai",
  },
  {
    route: "/network",
    title: "Mạng lưới Kênh & Sức khỏe Tài sản",
    clusterId: "produce",
    clusterLabel: "Chiến dịch",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Theo dõi sức khỏe toàn bộ mạng lưới kênh: follower và biến động 28 ngày, lượt xem trung vị mốc 72h, giai đoạn kênh cùng tỷ lệ Tăng trưởng / Quảng bá và các cảnh báo giảm tiếp cận.",
    doBefore: [
      {
        label: "Cài đặt & Kết nối tài khoản (/settings)",
        href: "/settings",
        reason: "Cần ít nhất một tài khoản đăng bài đã bật để thu thập số liệu.",
      },
    ],
    prerequisites: [
      "Mạng lưới chỉ hiển thị các kênh chưa lưu trữ; số follower đọc được qua API YouTube, Facebook Page và Instagram.",
    ],
    steps: [
      {
        title: "Xem thẻ sức khỏe từng kênh và cảnh báo tụt view / follower",
        detail:
          "Mỗi kênh hiện giai đoạn, tỷ lệ Growth/Promo và danh sách tài khoản kèm đường xu hướng 28 ngày và trung vị lượt xem mốc 72h.",
      },
      {
        title: "Bấm 'Cập nhật ngay' để lấy số liệu hôm nay",
        detail:
          "Hệ thống đọc lại số follower hiện có và tính lại số liệu trong ngày cho toàn bộ tài khoản đang bật.",
        buttonLabel: "Cập nhật ngay",
      },
    ],
    outputWhere:
      "Ghi trực tiếp vào bảng channel_stats và hiển thị ngay trên trang /network; cảnh báo tự động gửi Telegram tối đa 1 lần mỗi 7 ngày.",
    doAfter: [{ label: "Chiến dịch & Kanban", href: "/campaigns" }],
    commonErrors: [
      {
        problem: "Số follower hiển thị dấu '—' trên tài khoản TikTok hoặc Threads",
        fix: "TikTok và Threads hiện chưa đọc follower từ token đăng bài mặc định nên hệ thống ghi NULL an toàn để không gián đoạn quá trình thu thập.",
      },
    ],
    keywords: "mang luoi network suc khoe kenh follower giam tiep can da kenh",
  },
  {
    route: "/welcome",
    title: "Hướng dẫn thiết lập ban đầu (4 bước)",
    clusterId: "setup",
    clusterLabel: "Thiết lập ban đầu",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Giúp người mới cấu hình trọn gói phần mềm chỉ trong 3 phút: tự kiểm tra công cụ dựng phim trên máy, đặt tên kênh & chính sách nội dung, lưu khóa AI mã hóa và chọn giọng đọc tiếng Việt.",
    doBefore: [],
    prerequisites: [
      "Chuẩn bị sẵn ít nhất 1 khóa Gemini API (miễn phí tại Google AI Studio) hoặc khóa Anthropic Claude (chính hãng hoặc bên thứ 3).",
    ],
    steps: [
      {
        title: "Bước 1 — Kiểm tra công cụ trên máy",
        detail:
          "Xem bảng kiểm tra FFmpeg, Node.js và yt-dlp (đã đóng gói sẵn theo bộ cài). Khi các mục chính báo sẵn sàng, bấm chuyển sang Bước 2.",
        buttonLabel: "Tiếp tục: Thương hiệu →",
      },
      {
        title: "Bước 2 — Đặt tên Workspace & chọn Chính sách nội dung",
        detail:
          "Chọn 'Hàng thật (strict_footage)' nếu bán sản phẩm tự quay; 'Phối trộn (hybrid_remix)' nếu Việt hóa video ngoại có chèn cảnh thật; hoặc 'AI hoàn toàn (full_ai)' nếu xây kênh 100% AI.",
        buttonLabel: "Tiếp tục: Khóa AI →",
      },
      {
        title: "Bước 3 — Chọn nguồn Claude/Gemini & Lưu khóa API",
        detail:
          "Nếu dùng Claude, chọn rõ 'Anthropic chính hãng' hoặc 'Qua bên thứ 3 (Proxy)' rồi dán khóa tương ứng. Bấm 'Lưu khóa API ngay' để thấy nhãn xanh ✓ Đã lưu.",
        buttonLabel: "Lưu khóa API ngay",
      },
      {
        title: "Bước 4 — Chọn giọng đọc tiếng Việt & Hoàn tất",
        detail:
          "Giọng Edge Neural (Hoài My / Nam Minh) dùng ngay miễn phí không cần khóa. Bấm nút Hoàn tất để chuyển thẳng về Tổng quan bắt đầu làm việc.",
        buttonLabel: "Hoàn tất thiết lập",
      },
    ],
    outputWhere:
      "Lưu cấu hình kênh vào cơ sở dữ liệu, mã hóa khóa API an toàn trên Windows (DPAPI) và tự động đưa bạn về trang Tổng quan (/).",
    doAfter: [
      { label: "Tổng quan (xem Lộ trình bắt đầu)", href: "/" },
      { label: "Cài đặt chi tiết 21 khóa API", href: "/settings?tab=keys" },
    ],
    commonErrors: [
      {
        problem: "Dán khóa Claude bên thứ 3 nhưng báo lỗi không hợp lệ",
        fix: "Ở Bước 3, hãy chuyển công tắc nguồn Claude sang 'Dùng qua bên thứ 3 (Proxy)', điền đúng địa chỉ máy chủ (Base URL) của nhà cung cấp và dán vào ô khóa bên thứ 3.",
      },
    ],
    keywords: "welcome thiet lap ban dau wizard buoc 1 2 3 4 chon giong khoa ai",
  },
  {
    route: "/settings",
    title: "Cài đặt & Mô hình AI (5 thẻ cấu hình)",
    clusterId: "setup",
    clusterLabel: "Hệ thống",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Quản lý toàn bộ thông số nền tảng gồm 5 thẻ: (1) Giao diện & Hệ thống + Telegram, (2) Kho 21 Khóa API kèm hướng dẫn lấy từng mã, (3) Tải 8 Mô hình AI chạy CPU, (4) Muse Gateway, và (5) Sao lưu/Khôi phục gói .vcx.",
    doBefore: [
      {
        label: "Hướng dẫn thiết lập (/welcome)",
        href: "/welcome",
        reason: "Nên chạy thiết lập nhanh 4 bước trước rồi mới vào đây tinh chỉnh sâu.",
      },
    ],
    prerequisites: [
      "Nếu xuất tệp sao lưu .vcx, hãy chuẩn bị mật khẩu bảo vệ dài từ 8 ký tự trở lên.",
    ],
    steps: [
      {
        title: "Thẻ 'Kho Khóa API': Mở hướng dẫn cách lấy từng mã",
        detail:
          "Khóa được chia thành 5 nhóm theo mục đích. Bấm dòng 'Cách lấy mã này ▾' ngay dưới mỗi ô để đọc từng bước đăng ký và mở trang lấy khóa.",
        buttonLabel: "Lưu cấu hình & Mã hóa Khóa",
      },
      {
        title: "Kiểm tra kết nối Claude trực tiếp",
        detail:
          "Sau khi lưu khóa Anthropic (chính hãng hoặc bên thứ 3), bấm nút 'Kiểm tra kết nối Claude' để xác nhận khóa sống và đọc được model thực tế.",
        buttonLabel: "Kiểm tra kết nối Claude",
      },
      {
        title: "Thẻ 'Mô hình AI CPU': Tải mô hình chạy miễn phí trên máy",
        detail:
          "Bấm tải các mô hình cần dùng như faster_whisper_small (chép lời), uvr_mdx_kim_vocal2 (tách nhạc giữ nền), vieneu_tts_vi (giọng Việt offline) hoặc rembg_u2net (tách nền ảnh).",
      },
      {
        title: "Thẻ 'Sao lưu & Khôi phục (.vcx)': Cất giữ toàn bộ dữ liệu & khóa",
        detail:
          "Nhập mật khẩu tối thiểu 8 ký tự rồi bấm 'Tải tệp sao lưu .vcx' khi muốn chuyển máy hoặc lưu dự phòng an toàn.",
        buttonLabel: "Tải tệp sao lưu .vcx",
      },
    ],
    outputWhere:
      "Cập nhật tệp cấu hình hệ thống, kho khóa mã hóa DPAPI, thư mục models cục bộ và tệp sao lưu .vcx tải về máy.",
    doAfter: [
      { label: "Xu hướng & Công thức", href: "/trends" },
      { label: "Việt hóa & Remix", href: "/localize" },
    ],
    commonErrors: [
      {
        problem: "Xuất gói sao lưu .vcx báo lỗi mật khẩu quá ngắn",
        fix: "Hệ thống mã hóa bảo mật yêu cầu mật khẩu bảo vệ tệp .vcx phải có ít nhất 8 ký tự trở lên.",
      },
      {
        problem: "Ô nhập khóa API hiện trống sau khi bấm Lưu",
        fix: "Đó là cơ chế bảo mật bình thường: khóa đã lưu thành công khi nhãn góc phải hiện màu xanh '✓ Đã cấu hình'. Để trống ô đó nếu không muốn ghi đè khóa mới.",
      },
    ],
    keywords: "cai dat settings kho khoa api mo hinh cpu muse gateway sao luu vcx telegram",
  },
  {
    route: "/trends",
    title: "Xu hướng & Phân tích Công thức Giữ Chân",
    clusterId: "source",
    clusterLabel: "Nguồn & Tài nguyên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Quét các chủ đề và video đang lên xu hướng từ 5 nguồn (Google Trends, YouTube, TikTok, Instagram, Thư viện Quảng cáo) hoặc mổ xẻ 1 đường link bất kỳ để rút ra công thức mở đầu (Hook) và đề xuất kịch bản.",
    doBefore: [
      {
        label: "Kho Khóa API (/settings?tab=keys)",
        href: "/settings?tab=keys",
        reason: "Cần khóa AI để sinh đề xuất, và khóa Apify/YouTube/Meta nếu muốn quét tự động các mạng xã hội tương ứng.",
      },
    ],
    prerequisites: [
      "Xem bảng 'Điều kiện Sẵn sàng Nguồn quét' ngay trên đầu trang: nguồn đèn Xanh chạy ngay, đèn Vàng chạy chế độ hạn chế, đèn Đỏ đang thiếu điều kiện sẽ khóa cứng để bạn không bấm chạy tốn công.",
    ],
    steps: [
      {
        title: "Kiểm tra đèn Xanh / Vàng / Đỏ và bấm Kiểm tra kết nối",
        detail:
          "Nếu mới nạp tiền Apify hoặc thay khóa YouTube/Meta, bấm nút làm mới/kiểm tra trên thẻ nguồn để xác nhận tài khoản hoạt động.",
      },
      {
        title: "Chạy quét tự động hoặc Dán link video lẻ",
        detail:
          "Bấm 'Quét Xu hướng Ngay' (chỉ quét các nguồn đủ điều kiện), hoặc dán thẳng 1 link TikTok/Reels/Shorts đối thủ vào ô phân tích lẻ.",
        buttonLabel: "Quét Xu hướng Ngay",
      },
      {
        title: "Theo dõi thanh tiến trình trực tiếp ngay trên trang",
        detail:
          "Thanh tiến trình cho biết đang quét nguồn nào, mất bao nhiêu giây, dự kiến bao lâu xong và báo rõ số kết quả thu được khi hoàn tất.",
      },
      {
        title: "Chọn Đề xuất Kịch bản để đưa sang sản xuất",
        detail:
          "Mở thẻ các đề xuất do AI rút trích và chuyển ý tưởng ưng ý nhất sang trang Kịch bản & Sản xuất.",
      },
    ],
    outputWhere:
      "Danh sách xu hướng và thẻ Đề xuất Kịch bản hiển thị ngay bên dưới trang /trends, sẵn sàng chuyển sang /videos.",
    doAfter: [{ label: "Kịch bản & Sản xuất", href: "/videos" }],
    commonErrors: [
      {
        problem: "Nút 'Quét Xu hướng Ngay' bị khóa đỏ không bấm được",
        fix: "Tất cả nguồn quét đang ở trạng thái Đỏ (ví dụ Apify hết hạn mức $0 hoặc tắt hết nguồn). Hãy đọc lý do đỏ trên thẻ nguồn hoặc dùng ô 'Phân tích Liên kết' dán link lẻ không cần Apify.",
      },
    ],
    keywords: "xu huong trend quet tiktok youtube google trends apify cong thuc hook",
  },
  {
    route: "/campaigns",
    title: "Chiến dịch & Điều phối Sản xuất Tự động",
    clusterId: "produce",
    clusterLabel: "Chiến dịch",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Trung tâm điều hành chiến dịch theo kênh: chỉ cần chọn Kênh, gắn Offer (hoặc chế độ Chỉ kéo traffic) và đặt sản lượng mục tiêu mỗi ngày; Campaign Conductor sẽ tự động vận hành dây chuyền từ ý tưởng tới video chờ duyệt.",
    doBefore: [
      {
        label: "Hồ sơ kênh (/settings?tab=channel)",
        href: "/settings?tab=channel",
        reason: "Thiết lập persona và tỷ lệ Tăng trưởng / Quảng bá theo giai đoạn kênh.",
      },
      {
        label: "Offer & Liên kết bán (/offers)",
        href: "/offers",
        reason: "Nếu muốn chạy chiến dịch bán hàng hoặc tiếp thị liên kết.",
      },
    ],
    prerequisites: [
      "Kênh đã có ít nhất 1 nguồn xu hướng hoạt động hoặc video xu hướng đã phân tích để Conductor lấy làm nguyên liệu ý tưởng.",
    ],
    steps: [
      {
        title: "Bấm 'Tạo Chiến dịch Mới' và làm theo Wizard 4 bước",
        detail:
          "Chọn kênh, chọn 'Chỉ kéo traffic' hoặc gắn Offer đang hoạt động, chọn sản lượng 1–6 video/ngày và xác nhận Mức tự động 1 (chờ duyệt).",
        buttonLabel: "Tạo Chiến dịch Mới",
      },
      {
        title: "Bấm 'Chạy ngay' hoặc để lịch tự động 10 phút/lần vận hành",
        detail:
          "Hệ thống tự bổ sung ý tưởng còn thiếu trong ngày, kiểm ngân sách Muse/dựng và đẩy từng mục sang sinh cảnh, viết kịch bản, dựng MP4.",
        buttonLabel: "Chạy ngay",
      },
      {
        title: "Bấm 'Mở Bảng Kanban' để theo dõi chi tiết từng mục nội dung",
        detail:
          "Xem ngay số mục ở từng cột từ Ý tưởng tới Sẵn sàng duyệt, hoặc tạm dừng/kết thúc chiến dịch bất kỳ lúc nào.",
        buttonLabel: "Mở Bảng Kanban",
      },
    ],
    outputWhere:
      "Mỗi mục nội dung hoàn tất dựng & kiểm định sẽ vào cột Sẵn sàng trên Kanban, hiển thị tại Duyệt & Lịch đăng (/approval) và được tổng hợp vào tin Telegram lúc 20:00.",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Bấm 'Chạy ngay' báo thiếu xu hướng (no_candidates)",
        fix: "Mỗi video xu hướng đã phân tích chỉ dùng cho 1 đề xuất. Hãy vào trang Xu hướng & Công thức (/trends) quét thêm hoặc dán thêm liên kết mới.",
      },
    ],
    keywords: "chien dich campaign dieu phoi conductor traffic offer kanban",
  },
  {
    route: "/campaigns/[id]",
    title: "Bảng Kanban Tiến trình Chiến dịch",
    clusterId: "produce",
    clusterLabel: "Chiến dịch",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Theo dõi trực quan 8 cột trạng thái của một chiến dịch (Ý tưởng → Sinh cảnh → Kịch bản → Dựng → Kiểm định → Sẵn sàng → Đã lên lịch → Đã đăng), tiến độ sinh cảnh AI và khu vực Lỗi / Bỏ.",
    doBefore: [
      {
        label: "Danh sách Chiến dịch (/campaigns)",
        href: "/campaigns",
        reason: "Khởi tạo hoặc chọn chiến dịch cần theo dõi.",
      },
    ],
    prerequisites: [
      "Bảng Kanban tự động làm mới mỗi 3,5 giây khi tab đang mở và chiến dịch có mục đang xử lý.",
    ],
    steps: [
      {
        title: "Theo dõi tiến độ sinh cảnh AI ở các thẻ chưa có video",
        detail:
          "Thẻ ở giai đoạn Sinh cảnh hiển thị số cảnh sẵn sàng/tổng số cảnh; bấm 'Cảnh AI' trên thẻ để xem trạng thái từng nhịp.",
        buttonLabel: "Cảnh AI",
      },
      {
        title: "Bấm vào tiêu đề thẻ hoặc mã 'Video #' để mở chi tiết video",
        detail:
          "Khi mục nội dung đã sinh kịch bản và video, bấm trực tiếp vào thẻ để sang trang /videos/[id] xem trước MP4, phụ đề và điểm kiểm định.",
      },
      {
        title: "Mở mục 'Lỗi / Bỏ' ở cuối bảng nếu cần kiểm tra sự cố",
        detail:
          "Các mục dựng lỗi quá 3 lần thử lại hoặc bị từ chối được gom gọn kèm nguyên nhân cụ thể.",
      },
    ],
    outputWhere:
      "Các thẻ ở cột 'Sẵn sàng' sẵn sàng để duyệt đăng tại /approval hoặc qua nút duyệt nhanh trên Telegram.",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Thẻ dừng ở cột 'Ý tưởng' dù đã qua lượt điều phối",
        fix: "Kiểm tra xem chiến dịch đã chạm giới hạn cảnh Muse/ngày hoặc lượt dựng/ngày trong cấu hình ngân sách hay chưa.",
      },
    ],
    keywords: "kanban chien dich chi tiet tien trinh sinh canh san sang loi bo",
  },
  {
    route: "/offers",
    title: "Offer & Liên kết Khai thác Doanh thu",
    clusterId: "source",
    clusterLabel: "Nguồn & Tài nguyên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Quản lý tập trung các Offer bán hàng tự kinh doanh (Own) hoặc tiếp thị liên kết (Affiliate), gắn liền một-một với hồ sơ Sản phẩm & ảnh tham chiếu để AI viết kịch bản đúng thông số thật.",
    doBefore: [
      {
        label: "Hồ sơ kênh (/settings?tab=channel)",
        href: "/settings?tab=channel",
        reason: "Thiết lập giai đoạn kênh và tỷ lệ Growth/Promo trước khi chạy chiến dịch gắn Offer.",
      },
    ],
    prerequisites: [
      "Nếu tạo Offer Affiliate, cần chuẩn bị sẵn đường dẫn tiếp thị hợp lệ bắt đầu bằng http:// hoặc https://.",
    ],
    steps: [
      {
        title: "Chọn loại Offer (Sản phẩm của tôi hoặc Affiliate) và điền thông tin",
        detail:
          "Nhập tên Offer, giá bán, tỷ lệ hoa hồng dự kiến, điểm mạnh nổi bật (USP), nỗi đau khách hàng và lời kêu gọi hành động (CTA).",
        buttonLabel: "Tạo Offer",
      },
      {
        title: "Tải lên tối đa 8 ảnh sản phẩm tham chiếu",
        detail:
          "Kéo thả ảnh thật của mặt hàng ngay lúc tạo hoặc bổ sung trực tiếp trên thẻ Offer để đồng bộ sang hồ sơ Sản phẩm gốc.",
        buttonLabel: "Tải ảnh lên",
      },
    ],
    outputWhere:
      "Lưu Offer vào danh sách của Workspace hiện tại và tự động tạo/đồng bộ hồ sơ tại trang Sản phẩm & Dữ kiện (/products).",
    doAfter: [
      { label: "Sản phẩm & Dữ kiện", href: "/products" },
      { label: "Xu hướng & Công thức", href: "/trends" },
    ],
    commonErrors: [
      {
        problem: "Không lưu được Offer Affiliate do lỗi đường dẫn",
        fix: "Offer loại Affiliate bắt buộc phải điền Link Affiliate đầy đủ bắt đầu bằng http:// hoặc https://.",
      },
    ],
    keywords: "offer affiliate tiep thi lien ket hoa hong shopee tiktok shop usp san pham",
  },
  {
    route: "/products",
    title: "Sản phẩm & Dữ kiện Chuẩn xác",
    clusterId: "source",
    clusterLabel: "Nguồn & Tài nguyên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Lưu trữ hồ sơ thông tin thật của từng mặt hàng (tên, giá, điểm mạnh nổi bật, thông số kỹ thuật, chính sách bảo hành) làm căn cứ chuẩn để AI viết kịch bản đúng sự thật 100%.",
    doBefore: [
      {
        label: "Hướng dẫn thiết lập (/welcome)",
        href: "/welcome",
        reason: "Đảm bảo bạn đang đứng đúng Workspace thương hiệu của dòng sản phẩm đó.",
      },
    ],
    prerequisites: [
      "Thông tin thật về sản phẩm: giá bán, 3–5 ưu điểm khác biệt (USP), đối tượng khách hàng và lời kêu gọi mua hàng.",
    ],
    steps: [
      {
        title: "Điền biểu mẫu tạo sản phẩm mới",
        detail:
          "Nhập tên sản phẩm ngắn gọn, danh mục, mức giá và liệt kê rõ từng dữ kiện thật (chất liệu, kích thước, xuất xứ, cam kết).",
        buttonLabel: "Thêm Sản phẩm",
      },
      {
        title: "Bổ sung ảnh sản phẩm thật (nếu có)",
        detail:
          "Tải ảnh chụp thật của sản phẩm để dùng làm ảnh bìa hoặc chèn minh họa khi dựng video.",
      },
      {
        title: "Cập nhật khi đổi giá hoặc chương trình khuyến mãi",
        detail:
          "Mỗi khi thay đổi ưu đãi, sửa lại dữ kiện tại đây để mọi kịch bản mới sinh ra đều đọc đúng giá mới.",
      },
    ],
    outputWhere:
      "Sản phẩm xuất hiện trong danh sách kênh hiện tại và hiển thị trong ô chọn của Kho Footage (/footage), Kịch bản (/videos) và Hàng loạt A/B (/batch).",
    doAfter: [
      { label: "Kho Footage & Shot (tải video quay sản phẩm)", href: "/footage" },
      { label: "Kịch bản & Sản xuất", href: "/videos" },
    ],
    commonErrors: [
      {
        problem: "Không bấm tạo ảnh sản phẩm bằng AI được",
        fix: "Kênh 'Hàng thật (strict_footage)' chặn sinh ảnh sản phẩm giả bằng AI để tránh quảng cáo sai hình ảnh thực tế. Hãy tải ảnh chụp thật của shop.",
      },
    ],
    keywords: "san pham product du kien gia ban usp thong so hang that",
  },
  {
    route: "/footage",
    title: "Kho Footage & Tách Cảnh (Shot)",
    clusterId: "source",
    clusterLabel: "Nguồn & Tài nguyên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Nơi tải các đoạn video quay thô bằng điện thoại hoặc máy ảnh lên hệ thống. Phần mềm tự động phát hiện chuyển cảnh, cắt nhỏ thành các cảnh ngắn (Shot) và gắn nhãn góc quay để ghép vào kịch bản.",
    doBefore: [
      {
        label: "Sản phẩm & Dữ kiện (/products)",
        href: "/products",
        reason: "Tạo sản phẩm trước nếu muốn gắn đoạn video quay này thuộc về mặt hàng cụ thể.",
      },
    ],
    prerequisites: [
      "Tệp video MP4/MOV quay dọc (9:16) hoặc ngang (16:9) rõ nét, không dính logo nền tảng khác.",
    ],
    steps: [
      {
        title: "Chọn tệp video gốc cần nạp",
        detail:
          "Kéo thả hoặc bấm chọn 1 hay nhiều tệp video quay thô từ máy tính.",
      },
      {
        title: "Chọn sản phẩm gắn kèm hoặc giữ nút gạt Hậu trường",
        detail:
          "Gắn video vào sản phẩm tương ứng; nếu là cảnh đóng hàng / xưởng chung cho cả shop, hãy giữ BẬT thanh gạt 'Cảnh hậu trường / quy trình (không gắn sản phẩm cố định)'.",
        buttonLabel: "Tải Video Gốc Lên",
      },
      {
        title: "Đợi hàng đợi nền tách thành các cảnh Shot",
        detail:
          "Sau khi tải lên, tác vụ tách cảnh chạy ngầm ở thanh đáy màn hình. Khi hoàn tất (hoặc bấm tải lại trang F5), trạng thái chuyển sang 'analysed' kèm danh sách các cảnh Shot đã cắt.",
      },
    ],
    outputWhere:
      "Sinh ra các cảnh cắt ngắn (Shot) trong Kho Shot của kênh, sẵn sàng cho Kịch bản (/videos), Hàng loạt A/B (/batch) và tráo cảnh Việt hóa (/localize).",
    doAfter: [
      { label: "Kịch bản & Sản xuất", href: "/videos" },
      { label: "Việt hóa & Remix (tráo cảnh thật)", href: "/localize" },
    ],
    commonErrors: [
      {
        problem: "Báo lỗi phải chọn ít nhất 1 sản phẩm khi bấm tải lên",
        fix: "Bạn đã tắt nút gạt 'Cảnh hậu trường / quy trình' nhưng lại chưa tích chọn sản phẩm nào. Hãy tích chọn ít nhất 1 sản phẩm hoặc bật lại nút gạt đó.",
      },
      {
        problem: "Vừa tải lên thấy trạng thái 'imported' hoặc 'analysing' chưa có Shot",
        fix: "Hệ thống đang cắt cảnh trong nền (mất khoảng 10–40 giây tùy độ dài video). Xem thanh Tiến trình nền dưới đáy báo xong rồi bấm làm mới (F5) sẽ thấy đủ Shot.",
      },
    ],
    keywords: "kho footage shot canh quay tach canh video goc hau truong",
  },
  {
    route: "/characters",
    title: "Nhân vật & Thư viện Ảnh AI",
    clusterId: "source",
    clusterLabel: "Nguồn & Tài nguyên",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Tạo các nhân vật đại diện / MC cố định (có ảnh chân dung tách nền trong suốt + giọng đọc mặc định riêng) và quản lý kho ảnh minh họa dùng cho Bản tin, Truyện, Podcast hoặc Muse Studio.",
    doBefore: [
      {
        label: "Mô hình AI CPU (/settings?tab=models)",
        href: "/settings?tab=models",
        reason: "Khuyên tải mô hình 'rembg_u2net' (168 MB) để tách phông nền nhân vật mịn đẹp hoàn toàn miễn phí.",
      },
    ],
    prerequisites: [
      "Ảnh chân dung rõ mặt (hoặc câu mô tả nhân vật nếu dùng khóa FAL_API_KEY / Muse để vẽ ảnh AI).",
    ],
    steps: [
      {
        title: "Đặt tên nhân vật & chọn giọng đọc gắn liền",
        detail:
          "Ví dụ đặt 'MC Minh Anh' gắn với giọng nữ miền Bắc/Nam cố định để mỗi lần chọn nhân vật này không phải chỉnh lại giọng.",
      },
      {
        title: "Tải ảnh đại diện & bấm Tách nền trong suốt",
        detail:
          "Hệ thống tách sạch phông nền thành tệp PNG trong suốt để khi ghép lên góc bản tin (/news) hoặc bìa truyện không bị viền trắng.",
        buttonLabel: "Tạo Nhân vật",
      },
    ],
    outputWhere:
      "Nhân vật lưu trong kênh hiện tại, chọn được ngay trong Tin tức (/news), Truyện (/novel), Podcast (/podcast), Muse (/muse) và Nhép môi (/lipsync).",
    doAfter: [
      { label: "Tin tức → Video", href: "/news" },
      { label: "Truyện → Video", href: "/novel" },
      { label: "Podcast Sóng nhạc", href: "/podcast" },
    ],
    commonErrors: [
      {
        problem: "Ảnh tách nền hiện nhãn vàng 'cutout_colorkey_fallback' viền hơi thô",
        fix: "Do máy chưa tải mô hình tách nền chuyên sâu. Hãy vào Cài đặt → Mô hình AI CPU tải 'rembg_u2net' rồi tách nền lại sẽ mượt sắc nét.",
      },
    ],
    keywords: "nhan vat character mc anh ai avatar tach nen rembg",
  },
  {
    route: "/muse",
    title: "Muse Studio (Đa luồng & Storyboard Nối Cảnh)",
    clusterId: "produce",
    clusterLabel: "Sản xuất video",
    isStudio: true,
    studioOrder: 1,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    policyNote:
      "Thẻ 'Storyboard Nối Cảnh' yêu cầu kênh ở chế độ 'Phối trộn' hoặc 'AI hoàn toàn' (bị khóa ở kênh Hàng thật strict_footage).",
    purpose:
      "Studio sinh video, hình ảnh và giọng đọc tốc độ cao qua cụm Muse Gateway đa tài khoản; đặc biệt có chế độ 'Storyboard Nối Cảnh' biến 1 ý tưởng thành phim ngắn nhiều cảnh nối tiếp có lồng tiếng Việt & phụ đề.",
    doBefore: [
      {
        label: "Cài đặt → Muse Gateway (/settings?tab=muse)",
        href: "/settings?tab=muse",
        reason: "Bật kết nối Muse Gateway và kiểm tra trạng thái tài khoản Ready trước khi bấm render.",
      },
    ],
    prerequisites: [
      "Muse Gateway đang báo 'Online' (kiểm tra ở Tổng quan hoặc Cài đặt → Muse Gateway).",
    ],
    steps: [
      {
        title: "Chọn đúng 1 trong 4 thẻ công năng của Muse Studio",
        detail:
          "(1) Video & Đa biến thể: sinh clip lẻ hoặc nhiều biến thể song song; (2) Storyboard Nối Cảnh: chia kịch bản nhiều phân cảnh nối thành 1 phim; (3) Ảnh & Giọng Muse; (4) Hàng Đợi & Thư Viện.",
      },
      {
        title: "Với Storyboard Nối Cảnh: Bấm 'Phân tích Phân cảnh' trước",
        detail:
          "Nhập ý tưởng câu chuyện, chọn số cảnh và tỷ lệ khung hình rồi bấm phân tích để kiểm tra câu lệnh từng cảnh trước khi render.",
        buttonLabel: "Phân tích Phân cảnh",
      },
      {
        title: "Sinh các clip cảnh & bấm 'Dựng MP4 Hoàn Chỉnh'",
        detail:
          "Sau khi các cảnh video sinh xong, bấm ghép nối kèm lời đọc và phụ đề để xuất ra video hoàn chỉnh.",
        buttonLabel: "Dựng MP4 Hoàn Chỉnh",
      },
    ],
    outputWhere:
      "Từng clip/ảnh lẻ lưu tại thẻ 'Hàng Đợi & Thư Viện' ngay trong /muse; phim hoàn chỉnh từ Storyboard tự động chuyển sang Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Báo Muse Gateway Offline hoặc tất cả tài khoản đang Cooldown",
        fix: "Mở Cài đặt → Muse Gateway kiểm tra địa chỉ máy chủ, khóa MUSE_GATEWAY_API_KEY và hạn mức nghỉ (cooldown) của dàn tài khoản.",
      },
    ],
    keywords: "muse studio da luong storyboard noi canh sinh video ai bien the",
  },
  {
    route: "/videos",
    title: "Kịch bản & Sản xuất Video",
    clusterId: "produce",
    clusterLabel: "Sản xuất video",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Trung tâm viết kịch bản bán hàng/chia sẻ theo cấu trúc chuẩn giữ chân khán giả, tự động gắp các cảnh Shot phù hợp và quản lý toàn bộ danh sách video đã/đang sản xuất của kênh.",
    doBefore: [
      {
        label: "Sản phẩm & Dữ kiện (/products)",
        href: "/products",
        reason: "Chọn sản phẩm để AI đọc đúng thông tin thật.",
      },
      {
        label: "Kho Footage & Shot (/footage)",
        href: "/footage",
        reason: "Bắt buộc phải có cảnh Shot đã tách nếu kênh của bạn dùng chính sách 'Hàng thật (strict_footage)'.",
      },
    ],
    prerequisites: [
      "Đã có khóa AI (Claude hoặc Gemini) để tự động viết kịch bản, hoặc bạn có thể tự nhập kịch bản thủ công.",
    ],
    steps: [
      {
        title: "Chọn sản phẩm, thời lượng mục tiêu & góc tiếp cận",
        detail:
          "Chọn sản phẩm muốn làm video, kiểu mở đầu (giải quyết nỗi đau, đập hộp, so sánh...) rồi bấm sinh kịch bản.",
        buttonLabel: "Tạo Kịch bản",
      },
      {
        title: "Bấm vào dòng video vừa tạo để mở trang Chi tiết Kịch bản",
        detail:
          "Tại danh sách video, bấm vào tên kịch bản để vào màn hình chỉnh sửa từng câu thoại, nghe thử giọng đọc và đổi mẫu phụ đề trước khi dựng.",
      },
      {
        title: "Bấm 'Dựng Video' để ghép hình, tiếng, phụ đề & nhạc nền",
        detail:
          "Hệ thống đưa vào hàng đợi xử lý video chuẩn âm lượng -14 LUFS cho TikTok/Reels/Shorts.",
        buttonLabel: "Dựng Video",
      },
    ],
    outputWhere:
      "Video sau khi dựng xong tự động chuyển sang trạng thái 'Chờ duyệt' tại trang Duyệt & Lịch đăng (/approval) và xem lại được ngay trong trang chi tiết video.",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Bấm Dựng Video ở kênh 'Hàng thật' báo thiếu cảnh quay (Shot)",
        fix: "Kênh Hàng thật không dùng phông nền AI giả lập. Hãy vào Kho Footage (/footage) tải lên ít nhất 1 video quay sản phẩm và đợi tách Shot xong.",
      },
    ],
    keywords: "kich ban san xuat video tao moi render danh sach video",
  },
  {
    route: "/videos/[id]",
    title: "Chi tiết Kịch bản & Dựng Video",
    clusterId: "produce",
    clusterLabel: "Sản xuất video",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Màn hình biên tập chi tiết của 1 video cụ thể: sửa lời mở đầu (Hook) và từng phân đoạn lời thoại, nghe thử giọng đọc, đổi mẫu chữ phụ đề, bấm Dựng Video MP4 và tải Gói 5 MXH (.zip).",
    doBefore: [
      {
        label: "Danh sách Kịch bản & Sản xuất (/videos)",
        href: "/videos",
        reason: "Tạo hoặc chọn một kịch bản từ danh sách để mở màn hình biên tập này.",
      },
    ],
    prerequisites: [
      "Kiểm tra câu mở đầu 3 giây đầu tiên thật ngắn gọn, đánh trúng vấn đề người xem quan tâm.",
    ],
    steps: [
      {
        title: "Đọc & chỉnh sửa lời thoại, bấm 'Lưu Kịch bản'",
        detail:
          "Sửa lại từ ngữ cho tự nhiên đúng văn phong shop bạn rồi lưu lại trước khi dựng.",
        buttonLabel: "Lưu Kịch bản",
      },
      {
        title: "Nghe thử giọng & 'Đổi Phong cách' phụ đề nếu cần",
        detail:
          "Bấm 'Nghe thử' để kiểm tra tốc độ đọc tiếng Việt và chọn mẫu chữ Karaoke đã lưu từ trang Phong cách & Âm thanh.",
        buttonLabel: "Nghe thử / Đổi Phong cách",
      },
      {
        title: "Bấm 'Dựng Video' và chờ hoàn tất",
        detail:
          "Quá trình ghép cảnh, trộn nhạc và đốt phụ đề mất khoảng 20–90 giây. Xong sẽ hiện khung phát MP4 ngay trên trang.",
        buttonLabel: "Dựng Video",
      },
    ],
    outputWhere:
      "Tệp MP4 hiển thị trực tiếp trên trang chi tiết này, đồng thời đẩy sang Duyệt & Lịch đăng (/approval) và cho phép tải ngay 'Gói 5 MXH (.zip)'.",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Sửa lời thoại xong bấm Dựng Video ngay nhưng video vẫn đọc lời cũ",
        fix: "Hãy bấm nút 'Lưu Kịch bản' trước để cập nhật lời mới vào cơ sở dữ liệu rồi mới bấm 'Dựng Video'.",
      },
    ],
    keywords: "chi tiet video luu kich ban dung video nghe thu goi 5 mxh zip",
  },
  {
    route: "/batch",
    title: "Sản xuất Hàng loạt & Thử nghiệm A/B",
    clusterId: "produce",
    clusterLabel: "Sản xuất video",
    isStudio: true,
    studioOrder: 7,
    studioBadge: "Chính thức",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Studio nhân bản tốc độ cao: từ 1 sản phẩm hoặc chủ đề, tự động sinh cùng lúc nhiều biến thể video với các câu mở đầu (Hook) và cách sắp xếp cảnh quay khác nhau để tìm ra phiên bản hiệu quả nhất.",
    doBefore: [
      {
        label: "Sản phẩm & Dữ kiện (/products)",
        href: "/products",
        reason: "Cần ít nhất 1 sản phẩm có đầy đủ thông tin gốc.",
      },
      {
        label: "Kho Footage & Shot (/footage)",
        href: "/footage",
        reason: "Nên có từ 8–15 cảnh Shot để các biến thể đảo cảnh đa dạng.",
      },
    ],
    prerequisites: [
      "Khóa AI đã cấu hình và hạn mức chi tiêu ngày (Daily USD) đủ cho số lượng biến thể muốn chạy.",
    ],
    steps: [
      {
        title: "Chọn sản phẩm, mẫu phong cách & số lượng biến thể (ví dụ 3–5 bản)",
        detail:
          "Không nên chạy quá nhiều ngay lần đầu; 3 biến thể A/B là con số vàng để so sánh câu mở đầu.",
      },
      {
        title: "Bấm 'Chạy Lô & Sinh Biến Thể'",
        detail:
          "Hệ thống tự tạo lô (Batch), viết kịch bản khác góc nhìn cho từng bản và xếp hàng dựng MP4 lần lượt.",
        buttonLabel: "Chạy Lô & Sinh Biến Thể",
      },
      {
        title: "So sánh điểm chất lượng & chuyển sang Duyệt",
        detail:
          "Theo dõi bảng tiến độ từng biến thể ngay bên dưới để giữ lại những bản ưng ý nhất.",
      },
    ],
    outputWhere:
      "Mỗi biến thể hoàn chỉnh là 1 video độc lập nằm trong /videos và tự động xếp hàng tại Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng (Duyệt Hàng Loạt)", href: "/approval" }],
    commonErrors: [
      {
        problem: "Các biến thể trong lô bị dừng ở trạng thái 'Chờ hạn mức (waiting_quota)'",
        fix: "Chi tiêu AI trong ngày đã chạm ngưỡng giới hạn bạn đặt. Vào Cài đặt → Giao diện & Hệ thống tăng 'Hạn mức chi phí API / ngày (USD)' nếu muốn chạy tiếp.",
      },
    ],
    keywords: "san xuat hang loat batch ab test bien the hook nhan ban",
  },
  {
    route: "/workflows",
    title: "Quy trình Tự động Đa bước (Visual Workflow DAG)",
    clusterId: "produce",
    clusterLabel: "Sản xuất video",
    allowedPolicies: ["strict_footage", "hybrid_remix", "full_ai"],
    purpose:
      "Công cụ nâng cao cho phép lắp ghép sơ đồ dây chuyền tùy biến bằng cách nối các khối (Quét xu hướng → Viết kịch bản → Lồng tiếng → Ghép video → Chờ duyệt) và lưu lại thành mẫu chạy 1 chạm.",
    doBefore: [
      {
        label: "Làm thủ công ít nhất 1–2 video trước",
        href: "/videos",
        reason: "Hiểu rõ từng công đoạn lẻ trước khi ghép sơ đồ tự động hóa.",
      },
    ],
    prerequisites: [
      "Sơ đồ hợp lệ không được tạo vòng lặp khép kín (chu trình ngược).",
    ],
    steps: [
      {
        title: "Chọn mẫu quy trình có sẵn hoặc thêm khối (Node) lên bảng vẽ",
        detail:
          "Kéo dây nối đầu ra của bước trước vào đầu vào của bước tiếp theo theo đúng thứ tự xử lý.",
      },
      {
        title: "Bấm 'Lưu Đồ Thị' trước khi chạy thử",
        detail:
          "Hệ thống tự kiểm tra tính hợp lệ của các đường nối và lưu sơ đồ vào kênh hiện tại.",
        buttonLabel: "Lưu Đồ Thị",
      },
      {
        title: "Bấm 'Chạy Quy Trình' và theo dõi trạng thái từng bước",
        detail:
          "Toàn bộ sơ đồ được thực thi tuần tự trong hàng đợi nền, có thể xuất ra tệp JSON để chia sẻ cho máy khác.",
        buttonLabel: "Chạy Quy Trình",
      },
    ],
    outputWhere:
      "Kết quả cuối của sơ đồ sinh ra video nằm trong /videos và hàng chờ Duyệt & Lịch đăng (/approval).",
    doAfter: [{ label: "Duyệt & Lịch đăng", href: "/approval" }],
    commonErrors: [
      {
        problem: "Không lưu được sơ đồ do báo lỗi chu trình (DAG cycle)",
        fix: "Có một đường dây nối ngược từ bước sau quay lại bước trước. Hãy xóa dây nối ngược đó để luồng đi một chiều từ trái sang phải.",
      },
    ],
    keywords: "quy trinh tu dong workflow so do keo tha node dag",
  },
];
