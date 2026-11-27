"""SSRF-safe public HTTP(S) URL verification resolving DNS and blocking non-public IP ranges (WP-1.3 / D8)."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit


def _is_disallowed_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_private_hosts: bool = False,
) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_multicast or ip.is_unspecified:
        return True
    if allow_private_hosts:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or not ip.is_global
    )


def is_public_http_url(url: str, *, allow_private_hosts: bool = False) -> bool:
    """Returns True only if `url` is `http(s)://` and every resolved IP is globally routable.

    `allow_private_hosts=True` permits loopback/private addresses strictly for local test servers.
    """
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return False

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False
    if parsed.username or parsed.password:
        return False
    if not parsed.hostname:
        return False

    host = parsed.hostname.strip().lower().strip("[]")
    if not host:
        return False

    if not allow_private_hosts and (host == "localhost" or host.endswith(".localhost")):
        return False

    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError:
        return False

    # Fast literal-IP path (works completely offline without any DNS query)
    try:
        literal_ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        return not _is_disallowed_ip(literal_ip, allow_private_hosts=allow_private_hosts)

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError, ValueError):
        return False

    if not infos:
        return False

    checked = 0
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            return False
        addr_raw = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(addr_raw)
        except ValueError:
            return False
        if _is_disallowed_ip(ip, allow_private_hosts=allow_private_hosts):
            return False
        checked += 1

    return checked > 0
