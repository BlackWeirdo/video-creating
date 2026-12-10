"""Tests for Stage R2: Verified AI Models Catalog, Range/Mirror Downloader & Real CPU Smoke Tests."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from support.db import make_client, make_paths
from support.http import LoopbackRequest, loopback_server
from support.media import minimal_identity_onnx
from videocreator.db import get_conn
from videocreator.models_manager import get_local_model, install_local_model, list_local_models

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@pytest.mark.local
def test_r2_catalog_entries_have_verified_hashes_licenses_and_installed_pkgs(tmp_path: Path) -> None:
    paths = make_paths(tmp_path / "data")
    models = list_local_models(paths)
    by_id = {m["model_id"]: m for m in models}

    expected_ids = {
        "faster_whisper_small",
        "faster_whisper_medium",
        "speaker_embedding_onnx",
        "uvr_mdx_kim_vocal2",
        "vieneu_tts_vi",
        "paddle_lama_inpaint",
        "nllb_200_distilled_600m_ct2",
        "rembg_u2net",
    }
    assert set(by_id.keys()) == expected_ids

    for mid, entry in by_id.items():
        assert entry["license"], f"{mid} missing license"
        assert entry["requires_python_pkgs"], f"{mid} missing requires_python_pkgs"
        assert entry["missing_python_pkgs"] == [], (
            f"{mid} has missing Python packages in .venv: {entry['missing_python_pkgs']}"
        )
        files = entry["files"]
        assert len(files) >= 1, f"{mid} has empty files_json"
        for fspec in files:
            assert str(fspec["url"]).startswith("https://"), f"{mid} non-HTTPS url: {fspec['url']}"
            assert _SHA256_RE.match(str(fspec["sha256"])), f"{mid} invalid sha256: {fspec['sha256']}"
            assert int(fspec["size_bytes"]) > 100, f"{mid} invalid size_bytes: {fspec['size_bytes']}"

    assert by_id["nllb_200_distilled_600m_ct2"]["license"] == "CC-BY-NC-4.0"


@pytest.mark.local
def test_r2_downloader_rejects_html_bad_onnx_and_supports_http_range_and_mirror(tmp_path: Path) -> None:
    onnx_blob = minimal_identity_onnx("x", "y", (1, 64, 80))
    onnx_sha = hashlib.sha256(onnx_blob).hexdigest()
    corrupt_blob = b"NOT_AN_ONNX_BINARY_PAYLOAD" * 8
    corrupt_sha = hashlib.sha256(corrupt_blob).hexdigest()
    range_requests: list[str] = []

    def _serve_mirror(req: LoopbackRequest) -> tuple[int, bytes, dict[str, str]]:
        rng = req.headers.get("Range")
        if rng and rng.startswith("bytes="):
            range_requests.append(rng)
            start = int(rng.split("=", 1)[1].split("-", 1)[0])
            chunk = onnx_blob[start:]
            return (
                206,
                chunk,
                {
                    "Content-Type": "application/octet-stream",
                    "Content-Range": f"bytes {start}-{len(onnx_blob)-1}/{len(onnx_blob)}",
                },
            )
        return (200, onnx_blob, {"Content-Type": "application/octet-stream"})

    routes = {
        ("GET", "/html/*"): lambda _req: (
            200,
            b"<!DOCTYPE html><html><body>Login required</body></html>",
            {"Content-Type": "text/html; charset=utf-8"},
        ),
        ("GET", "/corrupt/*"): lambda _req: (
            200,
            corrupt_blob,
            {"Content-Type": "application/octet-stream"},
        ),
        ("GET", "/mirror/speaker_embedding_onnx/*"): _serve_mirror,
    }

    with loopback_server(routes) as (base_url, _counts):
        app, client = make_client(tmp_path / "data")
        paths = app.state.paths
        with client:
            fname = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"

            # 1. Reject HTML responses cleanly
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE local_models SET files_json = ? WHERE model_id = 'speaker_embedding_onnx'",
                    (
                        json.dumps(
                            [
                                {
                                    "filename": fname,
                                    "url": f"{base_url}/html/{fname}",
                                    "sha256": onnx_sha,
                                    "size_bytes": len(onnx_blob),
                                }
                            ]
                        ),
                    ),
                )
            r_html = client.post("/api/v1/models/speaker_embedding_onnx/install", json={"sync": True})
            assert r_html.status_code == 400
            assert "HTML" in r_html.json()["detail"]
            m_after_html = get_local_model(paths, "speaker_embedding_onnx")
            assert m_after_html is not None and m_after_html["status"] == "failed"
            assert not (paths.models_dir / "speaker_embedding_onnx" / f"{fname}.part").exists()

            # 2. Download without smoke test -> 'downloaded', then /verify catches corrupt ONNX -> 'failed'
            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE local_models SET files_json = ? WHERE model_id = 'speaker_embedding_onnx'",
                    (
                        json.dumps(
                            [
                                {
                                    "filename": fname,
                                    "url": f"{base_url}/corrupt/{fname}",
                                    "sha256": corrupt_sha,
                                    "size_bytes": len(corrupt_blob),
                                }
                            ]
                        ),
                    ),
                )
            r_dl = client.post(
                "/api/v1/models/speaker_embedding_onnx/install",
                json={"sync": True, "verify_smoke": False},
            )
            assert r_dl.status_code == 200
            assert r_dl.json()["model"]["status"] == "downloaded"
            assert r_dl.json()["model"]["smoke_tested"] is False

            r_ver = client.post("/api/v1/models/speaker_embedding_onnx/verify")
            assert r_ver.status_code == 400
            m_failed = get_local_model(paths, "speaker_embedding_onnx")
            assert m_failed is not None and m_failed["status"] == "failed"

            # 3. Clean up, configure mirror_base_url, seed .part prefix, point primary URL to dead port -> Range 206 + mirror + ONNX smoke test -> 'ready'
            client.delete("/api/v1/models/speaker_embedding_onnx")
            r_cfg = client.put(
                "/api/v1/settings",
                json={"models": {"mirror_base_url": f"{base_url}/mirror"}},
            )
            assert r_cfg.status_code == 200

            with get_conn(paths.db_file) as conn:
                conn.execute(
                    "UPDATE local_models SET files_json = ? WHERE model_id = 'speaker_embedding_onnx'",
                    (
                        json.dumps(
                            [
                                {
                                    "filename": fname,
                                    "url": "http://127.0.0.1:9/unreachable/primary.onnx",
                                    "sha256": onnx_sha,
                                    "size_bytes": len(onnx_blob),
                                }
                            ]
                        ),
                    ),
                )
            part_dir = paths.models_dir / "speaker_embedding_onnx"
            part_dir.mkdir(parents=True, exist_ok=True)
            half = len(onnx_blob) // 2
            (part_dir / f"{fname}.part").write_bytes(onnx_blob[:half])

            r_ok = client.post("/api/v1/models/speaker_embedding_onnx/install", json={"sync": True})
            assert r_ok.status_code == 200, r_ok.text
            ready_model = r_ok.json()["model"]
            assert ready_model["status"] == "ready"
            assert ready_model["smoke_tested"] is True
            assert ready_model["sha256"] == onnx_sha
            assert range_requests == [f"bytes={half}-"]


@pytest.mark.models
def test_r2_live_download_and_cpu_smoke_test_verified_models(tmp_path: Path) -> None:
    """Downloads real models from Hugging Face (or verified cache), verifies SHA-256 & runs CPU ONNX inference."""
    paths = make_paths(tmp_path / "data")

    # 1. Live download from Hugging Face + SHA-256 + ONNX CPU inference smoke test
    spk = install_local_model(paths, "speaker_embedding_onnx", verify_smoke=True)
    assert spk["status"] == "ready"
    assert spk["smoke_tested"] is True
    assert Path(spk["local_path"]).is_file()

    # 2. Live download UVR MDX-Net Kim_Vocal_2.onnx (64 MB) + SHA-256 + ONNX CPU inference smoke test
    mdx = install_local_model(paths, "uvr_mdx_kim_vocal2", verify_smoke=True)
    assert mdx["status"] == "ready"
    assert mdx["smoke_tested"] is True
    assert Path(mdx["local_path"]).is_file()
