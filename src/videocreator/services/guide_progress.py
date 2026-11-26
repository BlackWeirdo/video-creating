"""Computes real data-driven onboarding roadmap progress tailored to workspace content_policy."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from videocreator.api.v1.deps import resolve_workspace_id
from videocreator.config import load_settings
from videocreator.db import get_setting, query_one
from videocreator.onboarding import WIZARD_COMPLETED_KEY
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.readiness import check_ai_readiness
from videocreator.workspaces import get_workspace


def _cnt(db_file: Path, sql: str, params: tuple[Any, ...] = ()) -> int:
    row = query_one(db_file, sql, params)
    return int(row["c"]) if row else 0


def get_guide_progress(
    paths: AppPaths,
    *,
    workspace_id: int | None = None,
    secrets_store: SecretsStore | None = None,
) -> dict[str, Any]:
    """Returns policy-adapted 'Lộ trình bắt đầu' checklist steps computed from live SQLite & secrets."""
    db = paths.db_file
    sec = secrets_store or SecretsStore(paths.secrets_file)
    cfg = load_settings(paths.config_file)
    ws_id = resolve_workspace_id(db, workspace_id)
    ws = get_workspace(db, ws_id) or {
        "id": ws_id,
        "name": "Workspace Mặc định",
        "content_policy": "strict_footage",
    }
    policy = str(ws.get("content_policy") or "strict_footage")

    wizard_done = get_setting(db, WIZARD_COMPLETED_KEY, "0") == "1"
    ai_info = check_ai_readiness(paths, sec)
    ai_ready = bool(ai_info["ready"])
    has_trend_key = sec.has("APIFY_API_TOKEN") or sec.has("YOUTUBE_API_KEY") or sec.has("META_AD_LIBRARY_TOKEN")

    models_ready = _cnt(db, "SELECT COUNT(*) AS c FROM local_models WHERE status = 'ready'")
    products_cnt = _cnt(
        db, "SELECT COUNT(*) AS c FROM products WHERE workspace_id = ? AND hidden = 0", (ws_id,)
    )
    footage_total = _cnt(
        db, "SELECT COUNT(*) AS c FROM footage WHERE workspace_id = ?", (ws_id,)
    )
    footage_analysed = _cnt(
        db,
        "SELECT COUNT(*) AS c FROM footage WHERE workspace_id = ? AND status = 'analysed'",
        (ws_id,),
    )
    footage_analysing = _cnt(
        db,
        "SELECT COUNT(*) AS c FROM footage WHERE workspace_id = ? AND status IN ('imported', 'analysing')",
        (ws_id,),
    )
    real_shots = _cnt(
        db,
        """
        SELECT COUNT(*) AS c FROM shots s
        JOIN footage f ON s.footage_id = f.id
        WHERE f.workspace_id = ?
        """,
        (ws_id,),
    )
    total_shots = _cnt(
        db,
        """
        SELECT COUNT(*) AS c FROM shots s
        LEFT JOIN footage f ON s.footage_id = f.id
        LEFT JOIN assets a ON s.asset_id = a.id
        WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
        """,
        (ws_id,),
    )
    characters_cnt = _cnt(
        db, "SELECT COUNT(*) AS c FROM characters WHERE workspace_id = ?", (ws_id,)
    )
    videos_rendered = _cnt(
        db,
        """
        SELECT COUNT(*) AS c FROM videos
        WHERE workspace_id = ?
          AND status IN ('rendered', 'scoring', 'pending_approval', 'approved', 'scheduled', 'posted')
        """,
        (ws_id,),
    )
    videos_pending = _cnt(
        db,
        "SELECT COUNT(*) AS c FROM videos WHERE workspace_id = ? AND status = 'pending_approval'",
        (ws_id,),
    )
    videos_approved = _cnt(
        db,
        """
        SELECT COUNT(*) AS c FROM videos
        WHERE workspace_id = ? AND status IN ('approved', 'scheduled', 'posted')
        """,
        (ws_id,),
    )
    accounts_cnt = _cnt(
        db,
        "SELECT COUNT(*) AS c FROM accounts WHERE workspace_id = ? AND enabled = 1",
        (ws_id,),
    )

    steps: list[dict[str, Any]] = [
        {
            "id": "welcome",
            "title": "Hoàn tất Thiết lập ban đầu & Chọn loại kênh",
            "description": "Kiểm tra công cụ đóng gói trên máy, đặt tên thương hiệu (Workspace), chọn loại kênh và giọng đọc mặc định.",
            "done": wizard_done,
            "detail": (
                f"Đã thiết lập kênh \"{ws.get('name')}\""
                if wizard_done
                else "Chưa bấm Hoàn tất ở Bước 4 trang Thiết lập"
            ),
            "href": "/welcome",
            "cta_label": "Mở Thiết lập",
        },
        {
            "id": "ai_keys",
            "title": "Cài đặt ít nhất 1 khóa AI (Claude / Gemini)",
            "description": "Dùng để viết kịch bản, dịch thuật và phân tích công thức video xu hướng.",
            "done": ai_ready,
            "detail": (
                f"Sẵn sàng: {', '.join(ai_info['providers'])}"
                + (" • Đã có khóa quét xu hướng" if has_trend_key else "")
                if ai_ready
                else "Chưa có khóa AI (vào Kho Khóa API xem hướng dẫn lấy khóa miễn phí)"
            ),
            "href": "/settings?tab=keys",
            "cta_label": "Cài khóa API",
        },
    ]

    if policy in ("strict_footage", "hybrid_remix"):
        steps.append(
            {
                "id": "products",
                "title": "Khai báo ít nhất 1 Sản phẩm & thông số thật",
                "description": "Làm căn cứ dữ kiện chuẩn để AI viết lời thoại đúng chất liệu, giá và cam kết, không tự bịa.",
                "done": products_cnt > 0,
                "detail": (
                    f"Đã có {products_cnt} sản phẩm trong kênh này"
                    if products_cnt > 0
                    else "Chưa có sản phẩm nào"
                ),
                "href": "/products",
                "cta_label": "Thêm sản phẩm",
            }
        )
        footage_detail = "Chưa tải video gốc nào"
        if real_shots > 0 and footage_analysed > 0:
            footage_detail = f"Đã phân tích {footage_analysed} video → {real_shots} cảnh cắt (Shot)"
        elif footage_analysing > 0:
            footage_detail = f"Đang tách cảnh {footage_analysing} video trong hàng đợi nền..."
        elif footage_total > 0:
            footage_detail = f"Đã nạp {footage_total} video nhưng chưa có Shot hoàn tất"

        steps.append(
            {
                "id": "footage",
                "title": "Tải video quay thật vào Kho Footage & chờ tách Shot",
                "description": (
                    "Bắt buộc cho kênh Hàng thật: hệ thống tự cắt thành các cảnh ngắn (Shot) để ghép video."
                    if policy == "strict_footage"
                    else "Cung cấp cảnh sản phẩm thật để chèn vào video Việt hóa / Remix hoặc dựng kịch bản."
                ),
                "done": footage_analysed > 0 and real_shots > 0,
                "detail": footage_detail,
                "href": "/footage",
                "cta_label": "Nạp Footage",
            }
        )
        steps.append(
            {
                "id": "first_video",
                "title": (
                    "Tạo kịch bản & xuất video MP4 đầu tiên"
                    if policy == "strict_footage"
                    else "Xuất video đầu tiên (Việt hóa tráo Shot hoặc Kịch bản)"
                ),
                "description": (
                    "Ghép các cảnh Shot với lời thoại và phụ đề Karaoke chuẩn âm lượng -14 LUFS."
                    if policy == "strict_footage"
                    else "Dùng Việt hóa & Remix (chế độ Hybrid Remix) hoặc Kịch bản & Sản xuất để xuất MP4."
                ),
                "done": videos_rendered > 0,
                "detail": (
                    f"Đã xuất {videos_rendered} video thành phẩm"
                    if videos_rendered > 0
                    else "Chưa có video nào xuất MP4"
                ),
                "href": "/videos" if policy == "strict_footage" else "/localize",
                "cta_label": "Tạo video ngay" if policy == "strict_footage" else "Mở Việt hóa / Tạo video",
            }
        )
    else:
        # full_ai policy
        res_ready = models_ready > 0 or characters_cnt > 0 or bool(cfg.muse_gateway.enabled)
        res_parts: list[str] = []
        if models_ready > 0:
            res_parts.append(f"{models_ready} model CPU")
        if characters_cnt > 0:
            res_parts.append(f"{characters_cnt} nhân vật")
        if cfg.muse_gateway.enabled:
            res_parts.append("Muse Gateway đã bật")
        steps.append(
            {
                "id": "ai_assets",
                "title": "Tải Mô hình AI CPU hoặc tạo Nhân vật MC / bật Muse",
                "description": "Tải model tách nhạc/chép lời cho Việt hóa, hoặc tạo Nhân vật cố định cho Bản tin, Truyện & Muse.",
                "done": res_ready,
                "detail": (
                    "Đã chuẩn bị: " + ", ".join(res_parts)
                    if res_ready
                    else "Khuyên tải model ở Cài đặt → Mô hình AI CPU (hoặc tạo Nhân vật ở /characters)"
                ),
                "href": "/settings?tab=models",
                "cta_label": "Chuẩn bị tài nguyên AI",
            }
        )
        steps.append(
            {
                "id": "first_video",
                "title": "Sản xuất video AI đầu tiên (Việt hóa, Tin tức, Truyện, Podcast, Muse)",
                "description": "Chọn bất kỳ Studio chuyển thể hoặc Muse Studio để dựng video MP4 đầu tiên.",
                "done": videos_rendered > 0,
                "detail": (
                    f"Đã xuất {videos_rendered} video thành phẩm"
                    if videos_rendered > 0
                    else "Chưa có video nào xuất MP4"
                ),
                "href": "/localize",
                "cta_label": "Bắt đầu dựng video",
            }
        )

    steps.append(
        {
            "id": "approval",
            "title": "Kiểm duyệt video & tải Gói đăng bài (hoặc kết nối kênh MXH)",
            "description": "Mọi video xuất xong đều nằm ở Duyệt & Lịch đăng để bạn xem lại, bấm Duyệt đăng hoặc tải Gói 5 MXH (.zip).",
            "done": videos_approved > 0 or accounts_cnt > 0,
            "detail": (
                f"Đã duyệt {videos_approved} video • {accounts_cnt} kênh MXH đã nối"
                if (videos_approved > 0 or accounts_cnt > 0)
                else (
                    f"Đang có {videos_pending} video chờ bạn bấm Duyệt!"
                    if videos_pending > 0
                    else "Sau khi xuất video, vào đây để duyệt hoặc kết nối YouTube / TikTok / FB / IG"
                )
            ),
            "href": "/approval",
            "cta_label": "Mở Duyệt & Lịch đăng",
        }
    )

    completed_count = sum(1 for s in steps if s["done"])
    total_count = len(steps)

    return {
        "workspace_id": ws_id,
        "workspace_name": str(ws.get("name") or "Workspace Mặc định"),
        "content_policy": policy,
        "completed_count": completed_count,
        "total_count": total_count,
        "all_completed": completed_count >= total_count,
        "steps": steps,
        "counts": {
            "products": products_cnt,
            "footage_analysed": footage_analysed,
            "real_shots": real_shots,
            "total_shots": total_shots,
            "characters": characters_cnt,
            "models_ready": models_ready,
            "videos_rendered": videos_rendered,
            "videos_pending": videos_pending,
            "videos_approved": videos_approved,
            "accounts": accounts_cnt,
        },
    }
