"""Standalone subprocess probe reporting headless Chrome WebGL2 renderer info as JSON.

Invoked with `python -I` so it imports only Python standard library and Playwright.
"""
from __future__ import annotations

import json
import os
import sys

_WEBGL2_PROBE_JS = """() => {
  const canvas = document.createElement('canvas');
  const gl = canvas.getContext('webgl2');
  if (!gl) {
    return { webgl2: false, renderer: null };
  }
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const renderer = ext
    ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)
    : gl.getParameter(gl.RENDERER);
  return {
    webgl2: true,
    renderer: renderer ? String(renderer) : null,
  };
}"""


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        print(json.dumps({"error": f"Playwright unavailable: {exc}"}))
        return 2

    args = ["--enable-gpu", "--ignore-gpu-blocklist"]
    if os.name == "nt":
        args.append("--use-angle=d3d11")

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=args)
            try:
                page = browser.new_page()
                page.goto("about:blank")
                result = page.evaluate(_WEBGL2_PROBE_JS)
            finally:
                browser.close()
    except Exception as exc:
        print(json.dumps({"error": str(exc)}))
        return 2

    payload = {
        "webgl2": bool(result.get("webgl2")) if isinstance(result, dict) else False,
        "renderer": result.get("renderer") if isinstance(result, dict) else None,
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
