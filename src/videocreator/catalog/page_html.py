"""SSRF-guarded HTML product page fetching and OpenGraph / JSON-LD metadata parsing (WP-1.3)."""
from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from videocreator.catalog.products import MAX_PRODUCT_IMAGES

MAX_OFFER_PAGE_BYTES = 3 * 1024 * 1024  # 3 MB ceiling for HTML product pages
MAX_REDIRECT_HOPS = 3
PAGE_FETCH_TIMEOUT_S = 15.0
MAX_VISIBLE_TEXT_CHARS = 6000
REDIRECT_STATUSES: frozenset[int] = frozenset({301, 302, 303, 307, 308})


class _OfferHTMLParser(HTMLParser):
    """Lightweight stdlib HTML parser extracting `<title>`, `og:*`/`meta`, JSON-LD scripts, and body text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.og_images: list[str] = []
        self.jsonld_blocks: list[str] = []
        self._in_title = False
        self._in_jsonld = False
        self._skip_depth = 0
        self._title_parts: list[str] = []
        self._cur_jsonld: list[str] = []
        self._text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {str(k).lower(): (v or "").strip() for k, v in attrs if k}
        if t == "title":
            self._in_title = True
            return
        if t == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower().strip()
            content = attr_map.get("content") or ""
            if key and content:
                if key in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image"):
                    self.og_images.append(content)
                if key not in self.meta:
                    self.meta[key] = content
            return
        if t == "script":
            stype = (attr_map.get("type") or "").lower()
            if "ld+json" in stype:
                self._in_jsonld = True
                self._cur_jsonld = []
            else:
                self._skip_depth += 1
            return
        if t in ("style", "noscript", "svg", "template"):
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
            return
        if t == "script":
            if self._in_jsonld:
                self._in_jsonld = False
                raw_block = "".join(self._cur_jsonld).strip()
                if raw_block:
                    self.jsonld_blocks.append(raw_block)
                self._cur_jsonld = []
            elif self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if t in ("style", "noscript", "svg", "template") and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_jsonld:
            self._cur_jsonld.append(data)
            return
        if self._in_title:
            self._title_parts.append(data)
            return
        if self._skip_depth == 0:
            cleaned = data.strip()
            if cleaned:
                self._text_parts.append(cleaned)

    @property
    def title_text(self) -> str:
        return " ".join(" ".join(self._title_parts).split()).strip()

    @property
    def visible_text(self) -> str:
        joined = " ".join(self._text_parts)
        collapsed = " ".join(html.unescape(joined).split()).strip()
        return collapsed[:MAX_VISIBLE_TEXT_CHARS]


class PageFetchError(ValueError):
    """Raised when fetching an offer page fails with HTTP >= 400 or an httpx transport error."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def fetch_page(
    url: str,
    *,
    url_check: Callable[[str], bool],
    max_bytes: int = MAX_OFFER_PAGE_BYTES,
    max_redirects: int = MAX_REDIRECT_HOPS,
    timeout_s: float = PAGE_FETCH_TIMEOUT_S,
) -> str:
    """Streams an HTML page up to `max_bytes` (3 MB), validating every redirect hop via `url_check`."""
    current_url = str(url or "").strip()
    if not current_url:
        raise ValueError("URL trang sản phẩm không được để trống.")

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; VideoCreatorOfferIntake/2.4)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    with httpx.Client(
        follow_redirects=False,
        timeout=timeout_s,
        headers=headers,
    ) as client:
        for hop in range(max_redirects + 1):
            if not url_check(current_url):
                raise ValueError(
                    f"URL không hợp lệ hoặc bị chặn vì lý do an toàn mạng: {current_url}"
                )
            try:
                with client.stream("GET", current_url) as resp:
                    if resp.status_code in REDIRECT_STATUSES:
                        if hop >= max_redirects:
                            raise ValueError(
                                f"Trang sản phẩm chuyển hướng quá {max_redirects} lần."
                            )
                        location = (resp.headers.get("location") or "").strip()
                        if not location:
                            raise ValueError("Phản hồi chuyển hướng thiếu địa chỉ đích (Location).")
                        current_url = urljoin(current_url, location)
                        continue

                    if resp.status_code >= 400:
                        raise PageFetchError(
                            f"Không tải được trang sản phẩm (HTTP {resp.status_code}).",
                            status_code=int(resp.status_code),
                        )

                    buf = bytearray()
                    for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            limit_mb = max(1, max_bytes // (1024 * 1024))
                            raise ValueError(
                                f"Nội dung trang vượt quá giới hạn {limit_mb} MB."
                            )

                    encoding = resp.encoding or "utf-8"
                    try:
                        return bytes(buf).decode(encoding, errors="replace")
                    except LookupError:
                        return bytes(buf).decode("utf-8", errors="replace")
            except httpx.HTTPError as exc:
                raise PageFetchError(
                    f"Lỗi kết nối khi tải trang sản phẩm: {exc}",
                    status_code=None,
                ) from exc

    raise ValueError("Không thể tải trang sản phẩm.")


def _iter_jsonld_objects(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        found.append(node)
        graph = node.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found.extend(_iter_jsonld_objects(item))
    elif isinstance(node, list):
        for item in node:
            found.extend(_iter_jsonld_objects(item))
    return found


def _is_product_type(raw_type: Any) -> bool:
    types = raw_type if isinstance(raw_type, list) else [raw_type]
    for item in types:
        s = str(item or "").strip().lower()
        if s == "product" or s.endswith("/product"):
            return True
    return False


def _parse_float_price(raw: Any) -> float | None:
    if raw is None or raw == "" or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if float(raw) >= 0 else None
    txt = str(raw).strip()
    if not txt:
        return None
    cleaned = re.sub(r"[^\d.,]", "", txt)
    if not cleaned:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    elif cleaned.count(",") > 1:
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) == 3:
            cleaned = "".join(parts)
        else:
            cleaned = cleaned.replace(",", ".")
    try:
        val = float(cleaned)
        return val if val >= 0 else None
    except ValueError:
        return None


def _extract_images_from_jsonld(raw_image: Any) -> list[str]:
    urls: list[str] = []
    if isinstance(raw_image, str):
        if raw_image.strip():
            urls.append(raw_image.strip())
    elif isinstance(raw_image, dict):
        u = str(raw_image.get("url") or raw_image.get("contentUrl") or "").strip()
        if u:
            urls.append(u)
    elif isinstance(raw_image, list):
        for item in raw_image:
            urls.extend(_extract_images_from_jsonld(item))
    return urls


def _find_first_product_jsonld(jsonld_blocks: list[str]) -> dict[str, Any] | None:
    for raw_script in jsonld_blocks:
        try:
            data = json.loads(raw_script)
        except json.JSONDecodeError:
            continue
        for obj in _iter_jsonld_objects(data):
            if _is_product_type(obj.get("@type")):
                return obj
    return None


def _parse_product_jsonld_metadata(product_ld: dict[str, Any] | None) -> dict[str, Any]:
    if product_ld is None:
        return {
            "name": "",
            "description": "",
            "material": "",
            "brand": "",
            "price": None,
            "currency": "",
            "availability": "",
            "rating": "",
            "images": [],
        }

    brand_raw = product_ld.get("brand")
    if isinstance(brand_raw, dict):
        ld_brand = str(brand_raw.get("name") or "").strip()
    elif isinstance(brand_raw, str):
        ld_brand = brand_raw.strip()
    else:
        ld_brand = ""

    offers_raw = product_ld.get("offers")
    offer_objs: list[dict[str, Any]] = []
    if isinstance(offers_raw, dict):
        offer_objs.append(offers_raw)
    elif isinstance(offers_raw, list):
        offer_objs.extend(x for x in offers_raw if isinstance(x, dict))

    ld_availability = str(offer_objs[0].get("availability") or "").strip() if offer_objs else ""
    ld_price: float | None = None
    ld_currency = ""
    for off in offer_objs:
        p = _parse_float_price(off.get("price"))
        if p is None:
            p = _parse_float_price(off.get("lowPrice"))
        if p is not None and ld_price is None:
            ld_price = p
        cur = str(off.get("priceCurrency") or "").strip().upper()
        if cur and not ld_currency:
            ld_currency = cur

    ld_rating = ""
    agg = product_ld.get("aggregateRating")
    if isinstance(agg, dict):
        rv = str(agg.get("ratingValue") or "").strip()
        rc = str(agg.get("reviewCount") or agg.get("ratingCount") or "").strip()
        if rv and rc:
            ld_rating = f"Đánh giá {rv}/5 ({rc} lượt)"
        elif rv:
            ld_rating = f"Đánh giá {rv}/5"

    return {
        "name": str(product_ld.get("name") or "").strip(),
        "description": str(product_ld.get("description") or "").strip(),
        "material": str(product_ld.get("material") or "").strip(),
        "brand": ld_brand,
        "price": ld_price,
        "currency": ld_currency,
        "availability": ld_availability,
        "rating": ld_rating,
        "images": _extract_images_from_jsonld(product_ld.get("image")),
    }


def parse_offer_page_html(html_text: str, *, base_url: str = "") -> dict[str, Any]:
    """Parses OpenGraph tags, JSON-LD `Product` metadata, images, and visible text from HTML."""
    parser = _OfferHTMLParser()
    parser.feed(html_text or "")
    parser.close()

    product_ld = _find_first_product_jsonld(parser.jsonld_blocks)
    ld = _parse_product_jsonld_metadata(product_ld)

    og_title = (parser.meta.get("og:title") or parser.meta.get("twitter:title") or "").strip()
    og_desc = (
        parser.meta.get("og:description")
        or parser.meta.get("description")
        or parser.meta.get("twitter:description")
        or ""
    ).strip()
    og_price = _parse_float_price(
        parser.meta.get("product:price:amount") or parser.meta.get("og:price:amount")
    )
    og_currency = (
        parser.meta.get("product:price:currency") or parser.meta.get("og:price:currency") or ""
    ).strip().upper()
    og_availability = (
        parser.meta.get("product:availability") or parser.meta.get("og:availability") or ""
    ).strip()

    dedup_images: list[str] = []
    seen_imgs: set[str] = set()
    for raw_img in [*ld["images"], *parser.og_images]:
        resolved = urljoin(base_url, raw_img) if base_url else raw_img
        if urlsplit(resolved).scheme.lower() not in ("http", "https"):
            continue
        if resolved not in seen_imgs:
            seen_imgs.add(resolved)
            dedup_images.append(resolved)
        if len(dedup_images) >= MAX_PRODUCT_IMAGES:
            break

    return {
        "has_jsonld_product": product_ld is not None,
        "name": ld["name"] or og_title or parser.title_text,
        "description": ld["description"] or og_desc,
        "material": ld["material"],
        "brand": ld["brand"],
        "price": ld["price"] if ld["price"] is not None else og_price,
        "currency": ld["currency"] or og_currency or "VND",
        "availability": ld["availability"] or og_availability,
        "aggregate_rating": ld["rating"],
        "images": dedup_images,
        "og_title": og_title,
        "og_description": og_desc,
        "title": parser.title_text,
        "visible_text": parser.visible_text,
    }


__all__ = [
    "MAX_OFFER_PAGE_BYTES",
    "MAX_REDIRECT_HOPS",
    "MAX_VISIBLE_TEXT_CHARS",
    "PAGE_FETCH_TIMEOUT_S",
    "PageFetchError",
    "REDIRECT_STATUSES",
    "fetch_page",
    "parse_offer_page_html",
]
