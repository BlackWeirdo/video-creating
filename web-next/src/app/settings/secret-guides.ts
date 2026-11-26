export type SecretGroupId =
  | "trends"
  | "ai"
  | "muse"
  | "publishing"
  | "ops";

export type SecretCostTone = "emerald" | "amber" | "sky" | "neutral";

export interface SecretGuideMeta {
  group: SecretGroupId;
  title: string;
  purpose: string;
  costLabel: string;
  costTone: SecretCostTone;
  portalUrl?: string;
  portalLabel?: string;
  formatExample?: string;
  steps: string[];
}

export interface SecretGroupDef {
  id: SecretGroupId;
  title: string;
  subtitle: string;
  badgeText: string;
  badgeTone: "cluster" | "emerald" | "amber" | "sky" | "neutral";
}

export const SECRET_GROUPS: SecretGroupDef[] = [
  {
    id: "trends",
    title: "1. Quét xu hướng mạng xã hội",
    subtitle:
      "Cần ít nhất 1 khóa bên dưới nếu bạn muốn dùng tính năng tự động quét xu hướng ở trang Xu hướng.",
    badgeText: "Quét xu hướng",
    badgeTone: "cluster",
  },
  {
    id: "ai",
    title: "2. Trí tuệ nhân tạo, Sinh video & Giọng đọc",
    subtitle:
      "Các khóa AI bổ sung (ngoài Anthropic Claude ở thẻ phía trên). Mặc định app đã có Edge TTS miễn phí.",
    badgeText: "AI & Giọng đọc",
    badgeTone: "sky",
  },
  {
    id: "publishing",
    title: "3. Đăng bài tự động & Lưu trữ video (MXH + R2)",
    subtitle:
      "Chỉ cần cấu hình nếu bạn muốn kết nối tài khoản để tự động đăng video lên YouTube, TikTok, Threads hoặc Facebook/IG.",
    badgeText: "Tùy chọn đăng bài",
    badgeTone: "neutral",
  },
  {
    id: "muse",
    title: "4. Muse Gateway (Chạy đa luồng nội bộ)",
    subtitle:
      "Ứng dụng tự sinh sẵn khi chạy chế độ Local Sidecar — thông thường bạn không cần tự nhập.",
    badgeText: "Tự sinh sẵn",
    badgeTone: "emerald",
  },
  {
    id: "ops",
    title: "5. Thông báo Telegram & Bảo mật truy cập từ xa",
    subtitle:
      "Hoàn toàn tùy chọn — có thể bỏ trống nếu bạn chỉ dùng ứng dụng trực tiếp trên máy tính này.",
    badgeText: "Tùy chọn",
    badgeTone: "neutral",
  },
];

export const SECRET_GUIDES: Record<string, SecretGuideMeta> = {
  YOUTUBE_API_KEY: {
    group: "trends",
    title: "YouTube Data API v3",
    purpose: "Quét video YouTube Shorts nổi bật theo từ khóa hoặc ID kênh.",
    costLabel: "Miễn phí (10.000 units/ngày)",
    costTone: "emerald",
    portalUrl: "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
    portalLabel: "Mở Google Cloud Console",
    formatExample: "AIzaSy...",
    steps: [
      "Đăng nhập Google Cloud Console → chọn hoặc tạo 1 Project mới (góc trên bên trái).",
      "Tại trang YouTube Data API v3, bắt buộc bấm nút Enable (Bật API) cho Project đó.",
      "Vào menu APIs & Services → Credentials → bấm + Create Credentials → chọn API key.",
      "Sao chép chuỗi bắt đầu bằng AIzaSy... dán vào ô bên trên rồi bấm Lưu (LƯU Ý: không dùng mã bắt đầu bằng 'AQ....' của Gemini Express hay mã 'GOCSPX-...' của OAuth vì YouTube sẽ báo lỗi 401).",
    ],
  },
  APIFY_API_TOKEN: {
    group: "trends",
    title: "Apify API Token",
    purpose:
      "1 khóa duy nhất mở khóa quét tự động cả 5 nguồn: TikTok, Facebook Reels, Instagram Khám phá, IG Hashtag và Thư viện Quảng cáo Meta.",
    costLabel: "Miễn phí $5/tháng",
    costTone: "emerald",
    portalUrl: "https://console.apify.com/settings/integrations",
    portalLabel: "Mở Apify Integrations",
    formatExample: "apify_api_...",
    steps: [
      "Đăng ký hoặc đăng nhập tài khoản miễn phí tại apify.com (có sẵn hạn mức $5/tháng).",
      "Vào menu Settings → API & Integrations.",
      "Tại mục Personal API tokens, bấm nút Copy để chép token (dạng apify_api_...).",
      "Dán vào ô này, bấm Lưu rồi sang trang Xu hướng bấm 'Kiểm tra kết nối' để xác nhận.",
    ],
  },
  META_AD_LIBRARY_TOKEN: {
    group: "trends",
    title: "Meta Ad Library Access Token",
    purpose:
      "Quét quảng cáo video EU chạy ≥ 30 ngày qua API chính thức Meta (không cần nếu bạn đã dùng APIFY_API_TOKEN).",
    costLabel: "Miễn phí (cần xác minh)",
    costTone: "amber",
    portalUrl: "https://www.facebook.com/ads/library/api/",
    portalLabel: "Mở Meta Ad Library API",
    formatExample: "EAA...",
    steps: [
      "Truy cập Meta Ad Library API và hoàn tất xác minh danh tính tài khoản Facebook của bạn.",
      "Vào developers.facebook.com → tạo 1 App → mở Tools → Graph API Explorer.",
      "Chọn App vừa tạo, bấm Generate Access Token rồi sao chép chuỗi token dán vào đây.",
    ],
  },
  GEMINI_API_KEY: {
    group: "ai",
    title: "Google Gemini API Key",
    purpose:
      "AI viết kịch bản, phân tích cảnh quay/xu hướng và giọng đọc dự phòng khi không dùng Claude.",
    costLabel: "Có gói miễn phí",
    costTone: "emerald",
    portalUrl: "https://aistudio.google.com/apikey",
    portalLabel: "Mở Google AI Studio",
    formatExample: "AQ.... hoặc AIzaSy...",
    steps: [
      "Mở Google AI Studio (aistudio.google.com/apikey) và đăng nhập bằng tài khoản Google.",
      "Bấm nút Create API key → chọn project và bấm tạo khóa.",
      "Sao chép mã bắt đầu bằng 'AQ....' (chuẩn Auth Key đời mới của Google AI Studio) hoặc 'AIzaSy...' dán vào ô GEMINI_API_KEY này.",
      "Lưu ý phân biệt: Mã 'AQ....' dùng riêng cho GEMINI_API_KEY; còn ô YOUTUBE_API_KEY ở trên phải dùng mã 'AIzaSy...' tạo từ Google Cloud Console.",
    ],
  },
  FAL_API_KEY: {
    group: "ai",
    title: "fal.ai API Key",
    purpose: "Sinh ảnh nhân vật & video AI (Kling, Seedance) trong các luồng tạo video AI.",
    costLabel: "Trả phí theo lượt",
    costTone: "amber",
    portalUrl: "https://fal.ai/dashboard/keys",
    portalLabel: "Mở fal.ai Keys",
    formatExample: "key_id:key_secret",
    steps: [
      "Đăng nhập fal.ai (bằng GitHub hoặc Google) và nạp số dư nhỏ tại mục Billing.",
      "Vào Dashboard → API Keys → bấm + Add key, đặt tên gợi nhớ.",
      "Sao chép toàn bộ chuỗi key_id:key_secret (chỉ hiện 1 lần) dán vào ô trên.",
    ],
  },
  OPENAI_API_KEY: {
    group: "ai",
    title: "OpenAI API Key (TTS dự phòng)",
    purpose:
      "Giọng đọc TTS dự phòng của OpenAI (tùy chọn — mặc định app đã có giọng Edge TTS tiếng Việt miễn phí).",
    costLabel: "Trả phí theo dùng",
    costTone: "amber",
    portalUrl: "https://platform.openai.com/api-keys",
    portalLabel: "Mở OpenAI API Keys",
    formatExample: "sk-proj-...",
    steps: [
      "Đăng nhập platform.openai.com → vào mục API Keys (và nạp credit ở Billing nếu chưa có).",
      "Bấm + Create new secret key, đặt tên rồi bấm Create.",
      "Sao chép ngay chuỗi sk-... (chỉ hiển thị 1 lần) và dán vào đây.",
    ],
  },
  ELEVENLABS_API_KEY: {
    group: "ai",
    title: "ElevenLabs API Key",
    purpose:
      "Giọng đọc AI truyền cảm cao cấp (tùy chọn — có thể bỏ trống để dùng Edge TTS miễn phí).",
    costLabel: "Có gói miễn phí",
    costTone: "emerald",
    portalUrl: "https://elevenlabs.io/app/settings/api-keys",
    portalLabel: "Mở ElevenLabs Keys",
    formatExample: "sk_...",
    steps: [
      "Đăng nhập elevenlabs.io → bấm biểu tượng tài khoản góc dưới trái → chọn API Keys.",
      "Bấm Create API Key → đặt tên và xác nhận.",
      "Sao chép chuỗi khóa hiển thị và dán vào ô trên.",
    ],
  },
  MUSE_API_KEY: {
    group: "ai",
    title: "Meta Model API Key (Muse Spark)",
    purpose:
      "Gọi trực tiếp API Muse Spark (chỉ cần nếu bạn mua khóa trực tiếp; dùng Muse Gateway nội bộ thì không cần).",
    costLabel: "Tùy chọn nâng cao",
    costTone: "neutral",
    portalUrl: "https://developers.facebook.com/",
    portalLabel: "Mở Meta Developers",
    steps: [
      "Chỉ dùng khi bạn được cấp quyền gọi trực tiếp API Muse Spark của Meta.",
      "Lấy API Key từ bảng điều khiển nhà cung cấp dịch vụ Muse Spark và dán vào ô này.",
    ],
  },
  MUSE_GATEWAY_API_KEY: {
    group: "muse",
    title: "Muse Gateway API Key",
    purpose:
      "Khóa bảo mật nội bộ giữa Video Creator V2 và dịch vụ Muse Gateway (đã tự tạo khi dùng Local Sidecar).",
    costLabel: "Tự sinh sẵn",
    costTone: "emerald",
    steps: [
      "Nếu dùng chế độ Local Sidecar (mặc định): app tự sinh sẵn và hiện '✓ Đã cấu hình' — bạn không cần nhập tay.",
      "Nếu kết nối máy chủ Muse Gateway từ xa (Remote): chép đúng giá trị API_KEY từ cấu hình máy chủ đó dán vào đây.",
    ],
  },
  MUSE_GATEWAY_WEBHOOK_SECRET: {
    group: "muse",
    title: "Muse Gateway Webhook Secret",
    purpose:
      "Chữ ký HMAC xác thực thông báo tiến độ render trả về từ Muse Gateway.",
    costLabel: "Tự sinh sẵn",
    costTone: "emerald",
    steps: [
      "Chế độ Local Sidecar tự sinh sẵn — bạn không cần tự tạo hay chỉnh sửa.",
      "Chỉ cần nhập trùng với WEBHOOK_SECRET của máy chủ từ xa khi bật chế độ Remote ở tab Muse Gateway.",
    ],
  },
  GOOGLE_CLIENT_ID: {
    group: "publishing",
    title: "Google OAuth Client ID (Đăng YouTube)",
    purpose:
      "Dùng cùng GOOGLE_CLIENT_SECRET để kết nối kênh và tự động đăng video lên YouTube.",
    costLabel: "Miễn phí",
    costTone: "emerald",
    portalUrl: "https://console.cloud.google.com/apis/credentials",
    portalLabel: "Mở Google Credentials",
    formatExample: "123456...apps.googleusercontent.com",
    steps: [
      "Vào Google Cloud Console → bật YouTube Data API v3 ở mục Library.",
      "Vào OAuth consent screen → chọn External → điền tên app & thêm Gmail của bạn vào Test users.",
      "Vào Credentials → + Create Credentials → OAuth client ID → chọn loại Web application.",
      "Thêm Authorized redirect URI (xem ở trang Duyệt & Lịch đăng khi bấm Kết nối YouTube) → chép Client ID dán vào đây.",
    ],
  },
  GOOGLE_CLIENT_SECRET: {
    group: "publishing",
    title: "Google OAuth Client Secret (Đăng YouTube)",
    purpose:
      "Khóa bí mật đi cặp với GOOGLE_CLIENT_ID ở cùng màn hình tạo OAuth Client trên Google Cloud.",
    costLabel: "Miễn phí",
    costTone: "emerald",
    portalUrl: "https://console.cloud.google.com/apis/credentials",
    portalLabel: "Mở Google Credentials",
    formatExample: "GOCSPX-...",
    steps: [
      "Mở lại OAuth 2.0 Client ID bạn vừa tạo ở bước GOOGLE_CLIENT_ID.",
      "Sao chép mục Client secret (dạng GOCSPX-...) và dán vào ô này cùng lúc với Client ID.",
    ],
  },
  THREADS_APP_ID: {
    group: "publishing",
    title: "Threads App ID (Đăng Threads)",
    purpose:
      "Dùng cùng THREADS_APP_SECRET để kết nối và tự động đăng video/bài viết lên Threads.",
    costLabel: "Miễn phí",
    costTone: "emerald",
    portalUrl: "https://developers.facebook.com/apps/",
    portalLabel: "Mở Meta for Developers",
    steps: [
      "Đăng nhập developers.facebook.com → My Apps → Create App → chọn use case 'Access the Threads API'.",
      "Trong mục Use cases → Customize, bật quyền threads_basic và threads_content_publish, thêm Redirect Callback URL.",
      "Vào Threads API Settings → chép Threads App ID dán vào đây.",
    ],
  },
  THREADS_APP_SECRET: {
    group: "publishing",
    title: "Threads App Secret (Đăng Threads)",
    purpose: "Khóa bí mật đi cặp với THREADS_APP_ID trong ứng dụng Meta Developers.",
    costLabel: "Miễn phí",
    costTone: "emerald",
    portalUrl: "https://developers.facebook.com/apps/",
    portalLabel: "Mở Meta for Developers",
    steps: [
      "Trong cùng trang Use cases → Threads API Settings trên Meta for Developers.",
      "Bấm Show ở mục Threads App Secret (nhập lại mật khẩu Facebook nếu được hỏi) → sao chép dán vào đây.",
    ],
  },
  TIKTOK_CLIENT_KEY: {
    group: "publishing",
    title: "TikTok Client Key (Đăng TikTok)",
    purpose:
      "Dùng cùng TIKTOK_CLIENT_SECRET để kết nối tài khoản và tự động đăng video lên TikTok.",
    costLabel: "Miễn phí (cần duyệt app)",
    costTone: "amber",
    portalUrl: "https://developers.tiktok.com/apps/",
    portalLabel: "Mở TikTok Developers",
    steps: [
      "Đăng nhập developers.tiktok.com → Manage apps → Create app.",
      "Thêm 2 sản phẩm: Login Kit và Content Posting API; bật scope user.info.basic, video.upload, video.publish.",
      "Khai báo Redirect URI trong Login Kit → sao chép Client Key ở trang chi tiết App dán vào đây.",
    ],
  },
  TIKTOK_CLIENT_SECRET: {
    group: "publishing",
    title: "TikTok Client Secret (Đăng TikTok)",
    purpose: "Khóa bí mật đi cặp với TIKTOK_CLIENT_KEY trên TikTok for Developers.",
    costLabel: "Miễn phí (cần duyệt app)",
    costTone: "amber",
    portalUrl: "https://developers.tiktok.com/apps/",
    portalLabel: "Mở TikTok Developers",
    steps: [
      "Ở cùng trang chi tiết ứng dụng trên TikTok for Developers.",
      "Sao chép mục Client Secret ngay bên dưới Client Key và dán vào ô này.",
    ],
  },
  R2_ACCOUNT_ID: {
    group: "publishing",
    title: "Cloudflare R2 Account ID",
    purpose:
      "Lưu tạm file video ra link công khai để gửi sang Meta API khi đăng Facebook Reels / Instagram / Threads.",
    costLabel: "Miễn phí 10 GB/tháng",
    costTone: "emerald",
    portalUrl: "https://dash.cloudflare.com/",
    portalLabel: "Mở Cloudflare Dashboard",
    steps: [
      "Đăng nhập dash.cloudflare.com → chọn mục R2 Object Storage ở cột menu bên trái.",
      "Tạo 1 Bucket mới và bật Public Development URL (hoặc gắn tên miền riêng).",
      "Nhìn cột bên phải trang tổng quan R2 → sao chép chuỗi Account ID dán vào đây.",
    ],
  },
  R2_ACCESS_KEY_ID: {
    group: "publishing",
    title: "Cloudflare R2 Access Key ID",
    purpose: "Mã định danh khóa ghi file lên Bucket R2 (đi kèm R2_SECRET_ACCESS_KEY).",
    costLabel: "Miễn phí 10 GB/tháng",
    costTone: "emerald",
    portalUrl: "https://dash.cloudflare.com/",
    portalLabel: "Mở Cloudflare R2",
    steps: [
      "Trong Cloudflare → R2 Object Storage → bấm Manage R2 API Tokens → Create API token.",
      "Chọn quyền Object Read & Write cho Bucket bạn vừa tạo → bấm Create API Token.",
      "Sao chép mục Access Key ID dán vào ô này.",
    ],
  },
  R2_SECRET_ACCESS_KEY: {
    group: "publishing",
    title: "Cloudflare R2 Secret Access Key",
    purpose: "Khóa bí mật đi cặp với R2_ACCESS_KEY_ID (Cloudflare chỉ hiển thị 1 lần duy nhất).",
    costLabel: "Miễn phí 10 GB/tháng",
    costTone: "emerald",
    portalUrl: "https://dash.cloudflare.com/",
    portalLabel: "Mở Cloudflare R2",
    steps: [
      "Ngay tại màn hình kết quả sau khi tạo R2 API Token ở bước trên.",
      "Sao chép ngay mục Secret Access Key (không xem lại được sau khi đóng trang) và dán vào đây.",
    ],
  },
  TELEGRAM_BOT_TOKEN: {
    group: "ops",
    title: "Telegram Bot Token",
    purpose:
      "Gửi thông báo duyệt video, báo cáo doanh thu/hiệu suất hàng ngày và cho phép dán link xu hướng qua Telegram.",
    costLabel: "Miễn phí",
    costTone: "emerald",
    portalUrl: "https://t.me/BotFather",
    portalLabel: "Mở @BotFather trên Telegram",
    formatExample: "123456789:ABCdefGHI...",
    steps: [
      "Mở Telegram, tìm đúng bot chính chủ @BotFather (có dấu tick xanh).",
      "Gửi lệnh /newbot → nhập tên hiển thị của bot → nhập username kết thúc bằng 'bot' (VD: video_creator_mybot).",
      "BotFather sẽ gửi lại chuỗi token dạng 123456789:ABC... — sao chép dán vào ô trên.",
    ],
  },
  UI_PASSWORD: {
    group: "ops",
    title: "Mật khẩu giao diện từ xa",
    purpose:
      "Chỉ bắt buộc khi bạn mở giao diện web ra mạng LAN / Internet. Nếu chỉ chạy trên máy cá nhân (127.0.0.1) hãy để trống.",
    costLabel: "Tự đặt",
    costTone: "neutral",
    steps: [
      "Không cần đăng ký ở trang web nào — bạn chỉ cần tự nghĩ một mật khẩu mạnh (từ 10 ký tự trở lên).",
      "Nếu chỉ sử dụng Video Creator V2 ngay trên máy tính này thì bỏ trống hoàn toàn.",
    ],
  },
};

export function getSecretGuide(keyName: string, fallbackLabel: string): SecretGuideMeta {
  return (
    SECRET_GUIDES[keyName] || {
      group: "ops",
      title: fallbackLabel || keyName,
      purpose: fallbackLabel || "Khóa API tùy chỉnh được mã hóa cục bộ trên máy.",
      costLabel: "Tùy chỉnh",
      costTone: "neutral",
      steps: [
        "Lấy khóa từ nhà cung cấp dịch vụ tương ứng và dán vào ô trên rồi bấm Lưu.",
      ],
    }
  );
}
