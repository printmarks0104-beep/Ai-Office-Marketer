"""Phase 4 tests: Brand Management CRUD and Local Pillow/OpenCV Graphic Design Engine (Acceptance Test 5)."""

from __future__ import annotations

from io import BytesIO

from PIL import Image


def test_brand_profile_create_and_update(app_client):
    client, _app = app_client
    create_res = client.post(
        "/api/v1/brands",
        json={
            "name": "Bacoor Print Hub",
            "industry": "Printing Services",
            "contact_phone": "0917-555-0199",
            "address": "Bacoor, Cavite",
            "brand_colors": {"primary": "#0F172A", "secondary": "#F59E0B", "accent": "#10B981"},
            "services_catalog": [{"name": "Tarpaulin Printing", "price": "PHP 25/sq ft"}],
        },
    )
    assert create_res.status_code == 200
    biz = create_res.json()
    assert biz["name"] == "Bacoor Print Hub"
    assert biz["brand"]["brand_colors"]["primary"] == "#0F172A"

    upd_res = client.put(
        f"/api/v1/brands/{biz['id']}",
        json={"address": "Molino Blvd, Bacoor, Cavite"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["address"] == "Molino Blvd, Bacoor, Cavite"


def test_generate_reopen_edit_promotional_poster_png_and_jpeg(app_client):
    """Acceptance Test 5: Generate a professional promotional poster, verify real image bytes & dimensions, and reopen/edit."""
    client, _app = app_client

    # Seed business profile so poster inherits real contact info & colors
    client.post(
        "/api/v1/brands",
        json={
            "name": "Bacoor Print Hub",
            "contact_phone": "0917-555-0199",
            "address": "Bacoor, Cavite",
        },
    )

    # 1. Generate 1080x1080 PNG poster
    render_res = client.post(
        "/api/v1/graphics/render",
        json={
            "template": "promo_bold",
            "preset": "1080x1080",
            "export_format": "PNG",
            "promo_badge": "GRAND SALE",
            "headline": "Tarpaulin & Sticker Printing Promo",
            "subheadline": "Same-day rush printing available for Bacoor businesses.",
            "price_text": "PHP 25 / sq ft",
            "cta_text": "Message us to order",
        },
    )
    assert render_res.status_code == 200
    poster = render_res.json()
    assert poster["width"] == 1080
    assert poster["height"] == 1080
    assert poster["mime_type"] == "image/png"
    assert poster["file_size_bytes"] > 5000

    # Verify real PNG bytes via Pillow
    file_resp = client.get(poster["file_url"])
    assert file_resp.status_code == 200
    with Image.open(BytesIO(file_resp.content)) as img:
        assert img.size == (1080, 1080)
        assert img.format == "PNG"

    # 2. Reopen saved editable project_config and modify to 1080x1920 JPEG Reel cover
    meta_resp = client.get(f"/api/v1/media/{poster['id']}")
    assert meta_resp.status_code == 200
    saved_cfg = meta_resp.json()["project_config"]
    assert saved_cfg["headline"] == "Tarpaulin & Sticker Printing Promo"

    edit_res = client.post(
        "/api/v1/graphics/render",
        json={
            "asset_id": poster["id"],
            "template": "seasonal_banner",
            "preset": "1080x1920",
            "export_format": "JPEG",
            "promo_badge": "UPDATED OFFER",
            "headline": "Vertical Reel Cover Promo",
            "price_text": "PHP 20 / sq ft",
        },
    )
    assert edit_res.status_code == 200
    edited = edit_res.json()
    assert edited["id"] == poster["id"]  # Reopened & updated same project
    assert edited["width"] == 1080
    assert edited["height"] == 1920
    assert edited["mime_type"] == "image/jpeg"

    edited_bytes = client.get(edited["file_url"]).content
    with Image.open(BytesIO(edited_bytes)) as img2:
        assert img2.size == (1080, 1920)
        assert img2.format == "JPEG"
