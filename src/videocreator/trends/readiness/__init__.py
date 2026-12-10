"""Trend source readiness snapshot, canonical source metadata, and scan ETA (`evaluate_trends_readiness`)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from videocreator.db import query_all
from videocreator.paths import AppPaths
from videocreator.secrets_store import SecretsStore
from videocreator.trends.apify_client import APIFY_API
from videocreator.trends.timing import estimate_scan_duration
from videocreator.trends.youtube import DAILY_YOUTUBE_QUOTA_LIMIT

CANONICAL_SOURCE_ORDER: tuple[str, ...] = (
    "youtube",
    "tiktok",
    "facebook",
    "ig_discovery",
    "ig_hashtag",
    "ad_library",
)

SOURCE_METADATA: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube Shorts",
        "kinds": ["keyword", "account"],
        "requirement_summary": "Cần khóa YOUTUBE_API_KEY (không dùng chung Apify)",
        "format_hint": "Từ khóa ngắn (VD: nhẫn bạc s925) hoặc ID kênh bắt đầu bằng UC...",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài YOUTUBE_API_KEY",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": f"Giới hạn {DAILY_YOUTUBE_QUOTA_LIMIT:,} units/ngày (~79 lượt tìm/ngày).",
    },
    "tiktok": {
        "label": "TikTok",
        "kinds": ["keyword", "hashtag", "account"],
        "requirement_summary": "Cần khóa APIFY_API_TOKEN",
        "format_hint": "Từ khóa, #hashtag hoặc @username TikTok công khai",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Quét qua Apify, tuân thủ trần chi tiêu tháng trong cấu hình.",
    },
    "facebook": {
        "label": "Facebook Reels Page",
        "kinds": ["page", "account"],
        "requirement_summary": "Cần khóa APIFY_API_TOKEN để quét tự động",
        "format_hint": "Link Fanpage hoặc Profile (VD: https://www.facebook.com/tentrang)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Không có Apify chỉ có thể dán link từng Reel công khai ở cột bên phải.",
    },
    "ig_discovery": {
        "label": "Instagram Khám phá",
        "kinds": ["account"],
        "requirement_summary": "Cần kết nối Instagram Business HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Tên tài khoản Instagram công khai (VD: @pandora)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": "/approval",
        "alt_setup_label": "Kết nối Instagram Business",
        "notes": "Chỉ đọc video/Reels từ tài khoản công khai.",
    },
    "ig_hashtag": {
        "label": "Instagram Hashtag",
        "kinds": ["hashtag"],
        "requirement_summary": "Cần kết nối Instagram Business HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Thẻ hashtag không dấu cách (VD: #nhannu)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài APIFY_API_TOKEN",
        "alt_setup_href": "/approval",
        "alt_setup_label": "Kết nối Instagram Business",
        "notes": "API chính thức Meta giới hạn 30 hashtag khác nhau / 7 ngày.",
    },
    "ad_library": {
        "label": "Thư viện Quảng cáo Meta",
        "kinds": ["keyword", "page"],
        "requirement_summary": "Cần META_AD_LIBRARY_TOKEN HOẶC khóa APIFY_API_TOKEN",
        "format_hint": "Từ khóa sản phẩm hoặc mã Page ID dạng số (VD: 637837956391837)",
        "setup_href": "/settings?tab=keys",
        "setup_label": "Cài khóa Quảng cáo / Apify",
        "alt_setup_href": None,
        "alt_setup_label": None,
        "notes": "Token Meta chính thức chỉ lọc quảng cáo video EU chạy ≥ 30 ngày; Apify quét theo quốc gia cấu hình.",
    },
}

from videocreator.trends.readiness.ai import check_ai_readiness  # noqa: E402
from videocreator.trends.readiness.links import get_pasted_link_readiness  # noqa: E402
from videocreator.trends.readiness.sources import evaluate_source_statuses  # noqa: E402


def evaluate_trends_readiness(
    paths: AppPaths,
    secrets: SecretsStore,
    workspace_id: int,
    *,
    check_apify_live: bool = True,
    apify_usage_override: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    apify_api_base: str = APIFY_API,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Computes full readiness snapshot for `/trends` and `POST /api/v1/trends/scan`."""
    sources = evaluate_source_statuses(
        paths,
        secrets,
        check_apify_live=check_apify_live,
        apify_usage_override=apify_usage_override,
        http_client=http_client,
        apify_api_base=apify_api_base,
        now_dt=now_dt,
    )
    source_by_name = {s["name"]: s for s in sources}
    watchlist = query_all(
        paths.db_file,
        "SELECT * FROM watch_items WHERE workspace_id = ? ORDER BY source, id ASC",
        (int(workspace_id),),
    )

    enabled_items = [w for w in watchlist if int(w.get("enabled") or 0) == 1]
    runnable_items: list[dict[str, Any]] = []
    skipped_items: list[dict[str, Any]] = []

    for w in enabled_items:
        src_name = str(w["source"])
        s_info = source_by_name.get(src_name)
        if s_info and s_info["state"] == "ready":
            runnable_items.append(w)
        else:
            skipped_items.append(
                {
                    "id": int(w["id"]),
                    "source": src_name,
                    "source_label": s_info["label"] if s_info else src_name,
                    "kind": str(w["kind"]),
                    "value": str(w["value"]),
                    "state": s_info["state"] if s_info else "locked",
                    "reason": s_info["reason"] if s_info else f"Nguồn '{src_name}' không tồn tại.",
                }
            )

    ready_sources_count = sum(1 for s in sources if s["state"] == "ready")
    eta = estimate_scan_duration(paths.db_file, runnable_items)

    can_scan = len(runnable_items) > 0
    if can_scan:
        scan_state = "partial" if skipped_items else "ready"
        scan_reason = (
            f"Sẽ quét {len(runnable_items)} mục sẵn sàng và bỏ qua {len(skipped_items)} mục đang bị khóa/tạm khóa."
            if skipped_items
            else f"Sẵn sàng quét {len(runnable_items)} mục ({eta['label']})."
        )
    else:
        scan_state = "blocked"
        if not enabled_items:
            if ready_sources_count == 0:
                scan_reason = (
                    "Chưa thể quét: chưa cài khóa API cho nguồn nào và danh sách theo dõi đang trống. "
                    "Hãy cài ít nhất 1 khóa API bên dưới rồi thêm từ khóa hoặc kênh cần theo dõi."
                )
            else:
                scan_reason = (
                    "Chưa thể quét: danh sách theo dõi của Workspace này đang trống. "
                    "Hãy thêm ít nhất 1 từ khóa, hashtag hoặc kênh thuộc nguồn đang Sẵn sàng."
                )
        else:
            distinct_reasons = list(
                dict.fromkeys(f"{it['source_label']} ({it['reason']})" for it in skipped_items)
            )
            scan_reason = (
                f"Chưa thể quét: cả {len(skipped_items)} mục đang theo dõi đều thuộc nguồn bị khóa/tạm khóa — "
                + "; ".join(distinct_reasons[:2])
            )

    return {
        "watchlist": watchlist,
        "sources": sources,
        "scan_readiness": {
            "can_scan": can_scan,
            "state": scan_state,
            "reason": scan_reason,
            "runnable_count": len(runnable_items),
            "skipped_count": len(skipped_items),
            "skipped_items": skipped_items,
            "ready_sources_count": ready_sources_count,
            "total_sources_count": len(sources),
            "estimated_seconds": eta["estimated_s"],
            "estimated_min_seconds": eta["min_s"],
            "estimated_max_seconds": eta["max_s"],
            "estimated_label": eta["label"],
            "eta_learned": eta["learned"],
            "setup_href": "/settings?tab=keys",
        },
        "ai_readiness": check_ai_readiness(paths, secrets),
        "link_readiness": get_pasted_link_readiness(paths, now_dt=now_dt),
    }


__all__ = [
    "CANONICAL_SOURCE_ORDER",
    "SOURCE_METADATA",
    "evaluate_trends_readiness",
]
