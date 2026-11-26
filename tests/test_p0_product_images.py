"""Real SQLite + FastAPI multipart upload tests for WP-0.3 product reference images (no mocks)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from videocreator.app import create_app
from videocreator.db import get_conn, query_all
from videocreator.paths import AppPaths
from videocreator.products import delete_product_image
from videocreator.safe_paths import is_strictly_within

pytestmark = pytest.mark.local

# Minimal valid 1x1 PNG bytes
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_upload_serve_cap_at_8_and_delete_product_images(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    with TestClient(app) as client:
        create_res = client.post(
            "/api/v1/products",
            json={
                "workspace_id": 1,
                "name": "Nhẫn Bạc Hồ Điệp",
                "material": "Bạc S925",
                "facts": {"price": "350.000đ"},
            },
        )
        assert create_res.status_code == 201
        product = create_res.json()["product"]
        pid = int(product["id"])
        assert product["images"] == []
        assert product["image_urls"] == []

        # Upload all 4 allowed extensions (.png, .jpg, .jpeg, .webp) + 4 more up to the 8-image cap
        exts = [".png", ".jpg", ".jpeg", ".webp", ".PNG", ".JPG", ".WEBP", ".png"]
        for i, ext in enumerate(exts):
            payload = PNG_1X1 + f"img-{i}".encode("ascii")
            up = client.post(
                f"/api/v1/products/{pid}/images",
                files={"file": (f"angle_{i}{ext}", payload, "image/png")},
            )
            assert up.status_code == 201, up.text
            cur_prd = up.json()["product"]
            assert len(cur_prd["images"]) == i + 1
            rel = cur_prd["images"][-1]
            assert rel.startswith(f"products/{pid}/")
            assert rel.endswith(ext.lower())
            saved_path = paths.media_dir / rel
            assert saved_path.is_file()
            assert is_strictly_within(paths.media_dir, saved_path)

            # Static `/files/...` serves exact uploaded bytes
            served = client.get(cur_prd["image_urls"][-1])
            assert served.status_code == 200
            assert served.content == payload

        # Temp upload folder has zero leftover staging files
        uploads_tmp = paths.work_dir / "uploads"
        if uploads_tmp.exists():
            assert list(uploads_tmp.iterdir()) == []

        # 9th image must be rejected with HTTP 400
        over_cap = client.post(
            f"/api/v1/products/{pid}/images",
            files={"file": ("extra_9.png", PNG_1X1, "image/png")},
        )
        assert over_cap.status_code == 400
        assert "8" in over_cap.json()["detail"]

        listed = client.get("/api/v1/products?workspace_id=1").json()["products"]
        assert len(listed) == 1
        images_before_del = list(listed[0]["images"])
        assert len(images_before_del) == 8

        # Delete image at index 2 -> unlinks file on disk and shifts list to 7 items
        removed_rel = images_before_del[2]
        del_res = client.delete(f"/api/v1/products/{pid}/images/2")
        assert del_res.status_code == 200
        after_del = del_res.json()["product"]["images"]
        assert len(after_del) == 7
        assert removed_rel not in after_del
        assert not (paths.media_dir / removed_rel).exists()
        for rel in after_del:
            assert (paths.media_dir / rel).is_file()

        # Out-of-bounds index & missing product return 404
        assert client.delete(f"/api/v1/products/{pid}/images/99").status_code == 404
        assert client.delete(f"/api/v1/products/{pid}/images/-1").status_code == 404
        assert client.delete("/api/v1/products/99999/images/0").status_code == 404
        assert (
            client.post(
                "/api/v1/products/99999/images",
                files={"file": ("ok.png", PNG_1X1, "image/png")},
            ).status_code
            == 404
        )

    actions = [
        r["action"]
        for r in query_all(
            paths.db_file,
            "SELECT action FROM audit_log WHERE object_type = 'product' AND object_id = ? ORDER BY id ASC",
            (pid,),
        )
    ]
    assert actions.count("product.image_added") == 8
    assert actions.count("product.image_deleted") == 1


def test_rejects_weird_extensions_empty_upload_and_blocks_path_escape(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path, start_worker=False)
    paths: AppPaths = app.state.paths

    with TestClient(app) as client:
        pid = int(
            client.post(
                "/api/v1/products",
                json={"workspace_id": 1, "name": " Áo Thun ", "material": "Cotton"},
            ).json()["product"]["id"]
        )

        # Disallowed extensions must all fail with 400 and write nothing into media/products/
        for bad_name in ("malware.exe", "vector.svg", "anim.gif", "clip.mp4", "noext", "script.html"):
            res = client.post(
                f"/api/v1/products/{pid}/images",
                files={"file": (bad_name, b"fake-bytes", "application/octet-stream")},
            )
            assert res.status_code == 400, f"Expected 400 for {bad_name}, got {res.status_code}"

        # Empty 0-byte upload with valid extension rejected with 400
        empty_res = client.post(
            f"/api/v1/products/{pid}/images",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert empty_res.status_code == 400

        assert not (paths.media_dir / "products" / str(pid)).exists()

        # Filename attempting `..` traversal is sanitized strictly inside `media/products/<id>/`
        outside_canary = tmp_path / "escape_target.png"
        trav_res = client.post(
            f"/api/v1/products/{pid}/images",
            files={"file": ("../../escape_target.png", PNG_1X1, "image/png")},
        )
        assert trav_res.status_code == 201
        rel = trav_res.json()["product"]["images"][0]
        saved = (paths.media_dir / rel).resolve()
        assert is_strictly_within(paths.media_dir, saved)
        assert is_strictly_within(paths.media_dir / "products" / str(pid), saved)
        assert not outside_canary.exists()

    # Even if `images_json` were tampered with a traversal string, delete_product_image never unlinks outside media_dir
    outside_keep = tmp_path / "do_not_delete.png"
    outside_keep.write_bytes(PNG_1X1)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE products SET images_json = ? WHERE id = ?",
            (json.dumps(["../do_not_delete.png"]), pid),
        )
    cleaned = delete_product_image(paths, pid, 0, actor="test")
    assert cleaned["images"] == []
    assert outside_keep.is_file()
