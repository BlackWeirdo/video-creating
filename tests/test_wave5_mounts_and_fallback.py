"""Wave 5 verification: isolated mounts, `/ui-unavailable` diagnostic page, and static UI launcher."""
from __future__ import annotations

import socket
from pathlib import Path

import pytest

import videocreator.desktop.window as cli_window
from support.db import make_client, make_paths
from videocreator.app import create_app

pytestmark = pytest.mark.local


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_ui_unavailable_diagnostic_page_renders_vietnamese_guidance(tmp_path: Path) -> None:
    _, tc = make_client(tmp_path / "data")
    with tc as client:
        res = client.get("/ui-unavailable")
        assert res.status_code == 200
        assert "no-store" in res.headers.get("cache-control", "")
        html_text = res.text
        assert "Chưa tìm thấy thư mục giao diện tĩnh Video Creator V2" in html_text
        assert "desktop_boot.log" in html_text
        assert "/api/v1/health" in html_text


def test_desktop_launcher_uses_diagnostic_page_when_static_ui_missing_and_launch_code_when_present(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_paths(tmp_path / "data")
    app = create_app(
        tmp_path / "data",
        start_worker=False,
        bind_host="127.0.0.1",
        api_token="vc-wave5-token",
    )
    opened_urls: list[str] = []
    monkeypatch.setattr(
        cli_window,
        "_show_window_or_browser",
        lambda url, _thread: opened_urls.append(url),
    )

    monkeypatch.setenv("VIDEOCREATOR_UI_DIR", str(tmp_path / "missing_out"))
    port1 = _free_port()
    base1 = f"http://127.0.0.1:{port1}"
    rc1 = cli_window.run_desktop_window(
        app,
        "127.0.0.1",
        port1,
        base1,
        tmp_path / "boot1.log",
    )
    assert rc1 == 0
    assert opened_urls[-1] == f"{base1}/ui-unavailable"
    err1 = capsys.readouterr().err
    assert "/ui-unavailable" in err1

    ui_dir = tmp_path / "static_out"
    ui_dir.mkdir(parents=True, exist_ok=True)
    (ui_dir / "index.html").write_text("<!doctype html><html><body>Studio</body></html>", encoding="utf-8")
    monkeypatch.setenv("VIDEOCREATOR_UI_DIR", str(ui_dir))

    port2 = _free_port()
    base2 = f"http://127.0.0.1:{port2}"
    inst_path = tmp_path / "instance_url.json"
    rc2 = cli_window.run_desktop_window(
        app,
        "127.0.0.1",
        port2,
        base2,
        tmp_path / "boot2.log",
        instance_info_path=inst_path,
    )
    assert rc2 == 0
    assert opened_urls[-1].startswith(f"{base2}/__launch?code=")
    assert not inst_path.exists()
