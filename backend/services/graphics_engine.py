"""Local CPU-first Graphic Design Engine using Pillow and OpenCV.

Supports:
  - Presets: 1080x1080, 1080x1350, 1200x630, 1080x1920, and custom dimensions
  - Reusable templates: promo_bold, service_spotlight, seasonal_banner, minimal_price_card
  - Smooth brand gradients, shadows, promotional labels, price callouts, logo placement, contact footer
  - Editable JSON project configurations saved in media_assets so designs can be reopened & modified
  - PNG and JPEG export
"""

from __future__ import annotations

import os
import textwrap
import uuid
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PRESET_DIMENSIONS: dict[str, tuple[int, int]] = {
    "1080x1080": (1080, 1080),
    "1080x1350": (1080, 1350),
    "1200x630": (1200, 630),
    "1080x1920": (1080, 1920),
}

AVAILABLE_TEMPLATES = [
    "promo_bold",
    "service_spotlight",
    "seasonal_banner",
    "minimal_price_card",
]


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = (30, 58, 138)) -> tuple[int, int, int]:
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return fallback


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for font_path in candidates:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _build_gradient_bg(width: int, height: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    """Create a smooth diagonal gradient using NumPy + OpenCV."""
    y_grad = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    x_grad = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    mix = np.clip((y_grad * 0.65 + x_grad * 0.35), 0.0, 1.0)[..., None]

    top = np.array(c1, dtype=np.float32)[None, None, :]
    bottom = np.array(c2, dtype=np.float32)[None, None, :]
    arr = (top * (1.0 - mix) + bottom * mix).astype(np.uint8)

    # Subtle vignette polish with OpenCV Gaussian blur on an accent highlight
    overlay = np.zeros_like(arr)
    cv2.circle(overlay, (int(width * 0.85), int(height * 0.18)), int(min(width, height) * 0.35), c2, -1)
    overlay = cv2.GaussianBlur(overlay, (0, 0), sigmaX=max(15, width // 18))
    blended = cv2.addWeighted(arr, 0.88, overlay, 0.22, 0)
    return Image.fromarray(blended, mode="RGB")


def _draw_shadow_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int] = (255, 255, 255),
    shadow_offset: int = 3,
) -> None:
    x, y = pos
    draw.text((x + shadow_offset, y + shadow_offset), text, font=font, fill=(10, 15, 30))
    draw.text((x, y), text, font=font, fill=fill)


def render_poster(
    config: dict[str, Any],
    output_dir: Path,
    logo_file_path: Path | None = None,
    background_image_path: Path | None = None,
) -> dict[str, Any]:
    """Render a promotional poster to PNG or JPEG and return metadata + full editable config."""
    output_dir.mkdir(parents=True, exist_ok=True)

    preset = config.get("preset", "1080x1080")
    if preset in PRESET_DIMENSIONS:
        width, height = PRESET_DIMENSIONS[preset]
    else:
        width = max(320, min(4096, int(config.get("width", 1080))))
        height = max(320, min(4096, int(config.get("height", 1080))))

    template = config.get("template", "promo_bold")
    if template not in AVAILABLE_TEMPLATES:
        template = "promo_bold"

    export_format = str(config.get("export_format", "PNG")).upper()
    if export_format not in ("PNG", "JPEG"):
        export_format = "PNG"

    primary_rgb = _hex_to_rgb(config.get("primary_color", "#1E3A8A"), (30, 58, 138))
    secondary_rgb = _hex_to_rgb(config.get("secondary_color", "#F59E0B"), (245, 158, 11))
    accent_rgb = _hex_to_rgb(config.get("accent_color", "#10B981"), (16, 185, 129))
    dark_bg = tuple(max(8, int(c * 0.35)) for c in primary_rgb)

    if template == "minimal_price_card":
        img = _build_gradient_bg(width, height, (15, 23, 42), primary_rgb)
    elif template == "seasonal_banner":
        img = _build_gradient_bg(width, height, primary_rgb, secondary_rgb)
    elif template == "service_spotlight":
        img = _build_gradient_bg(width, height, dark_bg, accent_rgb)
    else:
        img = _build_gradient_bg(width, height, primary_rgb, dark_bg)

    # Optional cropped background photo with dark readability wash
    if background_image_path and background_image_path.exists():
        try:
            bg_photo = Image.open(background_image_path).convert("RGB")
            scale = max(width / bg_photo.width, height / bg_photo.height)
            resized = bg_photo.resize((int(bg_photo.width * scale), int(bg_photo.height * scale)), Image.Resampling.LANCZOS)
            left = (resized.width - width) // 2
            top = (resized.height - height) // 2
            cropped = resized.crop((left, top, left + width, top + height))
            img = Image.blend(cropped, img, alpha=0.62)
        except Exception:
            pass

    draw = ImageDraw.Draw(img, "RGBA")
    pad = int(min(width, height) * 0.065)

    # Decorative framing card
    draw.rounded_rectangle(
        [pad // 2, pad // 2, width - pad // 2, height - pad // 2],
        radius=28,
        outline=(255, 255, 255, 55),
        width=3,
    )

    # Optional logo placement in top-right corner
    if logo_file_path and logo_file_path.exists():
        try:
            logo = Image.open(logo_file_path).convert("RGBA")
            max_logo = int(min(width, height) * 0.14)
            logo.thumbnail((max_logo, max_logo), Image.Resampling.LANCZOS)
            img.paste(logo, (width - pad - logo.width, pad), logo)
        except Exception:
            pass

    scale_unit = min(width, height)
    badge_font = _load_font(max(18, int(scale_unit * 0.032)), bold=True)
    head_font = _load_font(max(28, int(scale_unit * 0.072)), bold=True)
    sub_font = _load_font(max(20, int(scale_unit * 0.036)), bold=False)
    price_font = _load_font(max(26, int(scale_unit * 0.062)), bold=True)
    footer_font = _load_font(max(16, int(scale_unit * 0.026)), bold=False)

    cursor_y = pad + 10

    # Promotional badge pill
    promo_badge = (config.get("promo_badge") or "").strip()
    if promo_badge:
        bbox = draw.textbbox((0, 0), promo_badge.upper(), font=badge_font)
        bw = (bbox[2] - bbox[0]) + 44
        bh = (bbox[3] - bbox[1]) + 24
        draw.rounded_rectangle([pad, cursor_y, pad + bw, cursor_y + bh], radius=bh // 2, fill=(*secondary_rgb, 245))
        draw.text((pad + 22, cursor_y + 10), promo_badge.upper(), font=badge_font, fill=(15, 23, 42))
        cursor_y += bh + int(scale_unit * 0.04)

    # Business name tag
    business_name = (config.get("business_name") or "").strip()
    if business_name:
        _draw_shadow_text(draw, (pad, cursor_y), business_name.upper(), badge_font, fill=(226, 232, 240), shadow_offset=2)
        cursor_y += int(scale_unit * 0.055)

    # Headline (wrapped cleanly)
    headline = (config.get("headline") or "Promotional Offer").strip()
    wrap_chars = 18 if width <= height else 26
    for line in textwrap.wrap(headline, width=wrap_chars)[:4]:
        _draw_shadow_text(draw, (pad, cursor_y), line, head_font, fill=(255, 255, 255), shadow_offset=4)
        cursor_y += int(scale_unit * 0.085)

    cursor_y += int(scale_unit * 0.02)

    # Subheadline
    subheadline = (config.get("subheadline") or "").strip()
    if subheadline:
        sub_wrap = 32 if width <= height else 48
        for line in textwrap.wrap(subheadline, width=sub_wrap)[:3]:
            _draw_shadow_text(draw, (pad, cursor_y), line, sub_font, fill=(226, 232, 240), shadow_offset=2)
            cursor_y += int(scale_unit * 0.048)

    # Price callout box
    price_text = (config.get("price_text") or "").strip()
    if price_text:
        cursor_y += int(scale_unit * 0.03)
        pb = draw.textbbox((0, 0), price_text, font=price_font)
        pw = (pb[2] - pb[0]) + 56
        ph = (pb[3] - pb[1]) + 34
        draw.rounded_rectangle(
            [pad, cursor_y, min(width - pad, pad + pw), cursor_y + ph],
            radius=18,
            fill=(*accent_rgb, 240),
        )
        draw.text((pad + 28, cursor_y + 14), price_text, font=price_font, fill=(10, 15, 28))

    # Footer contact bar
    footer_text = (config.get("contact_info") or "").strip()
    footer_h = int(scale_unit * 0.095)
    draw.rectangle([0, height - footer_h, width, height], fill=(8, 13, 25, 220))
    cta = (config.get("cta_text") or "Message us to order").strip()
    bar_text = f"{cta}   •   {footer_text}" if footer_text else cta
    draw.text((pad, height - footer_h + int(footer_h * 0.32)), bar_text[:95], font=footer_font, fill=(241, 245, 249))

    ext = "png" if export_format == "PNG" else "jpg"
    filename = f"poster_{uuid.uuid4().hex[:12]}.{ext}"
    output_path = (output_dir / filename).resolve()

    if export_format == "JPEG":
        img.convert("RGB").save(output_path, format="JPEG", quality=92, optimize=True)
        mime_type = "image/jpeg"
    else:
        img.save(output_path, format="PNG", optimize=True)
        mime_type = "image/png"

    normalized_config = {
        "template": template,
        "preset": preset,
        "width": width,
        "height": height,
        "export_format": export_format,
        "business_name": business_name,
        "headline": headline,
        "subheadline": subheadline,
        "promo_badge": promo_badge,
        "price_text": price_text,
        "cta_text": cta,
        "contact_info": footer_text,
        "primary_color": config.get("primary_color", "#1E3A8A"),
        "secondary_color": config.get("secondary_color", "#F59E0B"),
        "accent_color": config.get("accent_color", "#10B981"),
    }

    return {
        "filename": filename,
        "relative_path": f"posters/{filename}",
        "mime_type": mime_type,
        "width": width,
        "height": height,
        "file_size_bytes": output_path.stat().st_size,
        "project_config": normalized_config,
    }
