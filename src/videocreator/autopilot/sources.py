"""RSS 2.0 / Atom XML feed and HTML text helpers for Channel Autopilot & News Studio."""
from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

_TAG_RE = re.compile(r"<[^>]+>")
MAX_RSS_BYTES = 5 * 1024 * 1024  # 5 MB ceiling for RSS/Atom feeds
ALLOWED_LOCAL_RSS_SUFFIXES = frozenset({".xml", ".rss", ".atom"})


def _is_safe_rss_url(raw_url: str) -> bool:
    parsed = urlsplit(raw_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.strip().lower().strip("[]")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            return False
    except ValueError:
        pass
    return True


def strip_html(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = _TAG_RE.sub(" ", txt)
    return " ".join(txt.split()).strip()


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if tag else ""


def parse_rss_or_atom_items(feed_url_or_path: str) -> list[dict[str, str]]:
    """Parse RSS 2.0 or Atom XML from HTTP URL, `file://` URI, or local XML file path."""
    raw_src = (feed_url_or_path or "").strip()
    if not raw_src:
        return []

    xml_bytes: bytes
    if raw_src.lower().startswith("file://"):
        raise ValueError("file:// URI không được phép cho nguồn RSS; hãy dùng http(s):// hoặc file .xml/.rss/.atom")
    elif raw_src.lower().startswith(("http://", "https://")):
        if not _is_safe_rss_url(raw_src):
            raise ValueError(f"URL nguồn RSS không hợp lệ hoặc bị chặn: {raw_src}")
        req = urllib.request.Request(raw_src, headers={"User-Agent": "VideoCreator/2.0"})
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            xml_bytes = resp.read(MAX_RSS_BYTES + 1)
        if len(xml_bytes) > MAX_RSS_BYTES:
            raise ValueError(f"Nguồn RSS vượt quá giới hạn {MAX_RSS_BYTES // (1024 * 1024)} MB")
    else:
        local_path = Path(raw_src)
        if local_path.suffix.lower() not in ALLOWED_LOCAL_RSS_SUFFIXES or not local_path.is_file():
            raise ValueError(f"Nguồn RSS phải là URL http(s):// hoặc tệp .xml/.rss/.atom hợp lệ: {raw_src}")
        if local_path.stat().st_size > MAX_RSS_BYTES:
            raise ValueError(f"Tệp RSS vượt quá giới hạn {MAX_RSS_BYTES // (1024 * 1024)} MB")
        xml_bytes = local_path.read_bytes()

    root = ET.fromstring(xml_bytes)
    items: list[dict[str, str]] = []
    for elem in root.iter():
        ltag = _local_tag(elem.tag)
        if ltag not in ("item", "entry"):
            continue
        title = ""
        summary = ""
        link = ""
        guid = ""
        for child in elem:
            ctag = _local_tag(child.tag)
            ctext = (child.text or "").strip()
            if ctag == "title" and not title:
                title = strip_html(ctext)
            elif ctag in ("description", "summary", "content") and not summary:
                summary = strip_html(ctext)
            elif ctag == "guid" and not guid:
                guid = ctext
            elif ctag == "id" and not guid:
                guid = ctext
            elif ctag == "link" and not link:
                href = str(child.attrib.get("href") or "").strip()
                link = href or ctext

        ident = guid or link or title
        if not ident:
            continue
        key_hash = hashlib.sha1(ident.encode("utf-8")).hexdigest()[:12]
        items.append(
            {
                "source_key": f"rss:{key_hash}",
                "title": title or link or ident,
                "summary": summary,
                "link": link,
            }
        )
    return items
