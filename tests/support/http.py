"""Real ThreadingHTTPServer loopback test server context manager with request counting."""
from __future__ import annotations

import json
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse


@dataclass(frozen=True)
class LoopbackRequest:
    method: str
    path: str
    raw_path: str
    query: str
    headers: dict[str, str]
    body: bytes
    base_url: str


RouteResult = (
    dict[str, Any]
    | tuple[int, dict[str, Any] | list[Any]]
    | tuple[int, bytes | str, dict[str, str]]
)
RouteHandler = Callable[[LoopbackRequest], RouteResult]


def _match_handler(
    routes: dict[tuple[str, str], RouteHandler],
    method: str,
    path: str,
) -> RouteHandler | None:
    exact = routes.get((method, path)) or routes.get(("*", path))
    if exact is not None:
        return exact
    for (r_method, r_pat), fn in routes.items():
        if r_method not in (method, "*"):
            continue
        if r_pat.endswith("*") and path.startswith(r_pat[:-1]):
            return fn
    return None


@contextmanager
def loopback_server(
    routes: dict[tuple[str, str], RouteHandler],
) -> Iterator[tuple[str, Counter[tuple[str, str]]]]:
    """Spins up a real `ThreadingHTTPServer` on `127.0.0.1:0` and yields `(base_url, counts)`."""
    counts: Counter[tuple[str, str]] = Counter()
    lock = threading.Lock()

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:  # noqa: ARG002
            return

        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length > 0 else b""
            parsed = urlparse(self.path)
            with lock:
                counts[(method, parsed.path)] += 1
            fn = _match_handler(routes, method, parsed.path)
            if fn is None:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            port = self.server.server_address[1]
            req = LoopbackRequest(
                method=method,
                path=parsed.path,
                raw_path=self.path,
                query=parsed.query,
                headers={k: v for k, v in self.headers.items()},
                body=body,
                base_url=f"http://127.0.0.1:{port}",
            )
            res = fn(req)
            if isinstance(res, dict):
                status, payload, extra_headers = 200, json.dumps(res).encode("utf-8"), {
                    "Content-Type": "application/json"
                }
            elif len(res) == 2:
                status, obj = res
                payload = json.dumps(obj).encode("utf-8")
                extra_headers = {"Content-Type": "application/json"}
            else:
                status, raw_body, extra_headers = res
                payload = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body

            self.send_response(int(status))
            for hk, hv in extra_headers.items():
                self.send_header(hk, hv)
            if "Content-Length" not in extra_headers:
                self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if method != "HEAD" and payload:
                self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._dispatch("PUT")

        def do_DELETE(self) -> None:  # noqa: N802
            self._dispatch("DELETE")

        def do_HEAD(self) -> None:  # noqa: N802
            self._dispatch("HEAD")

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", counts
    finally:
        server.shutdown()
        server.server_close()
