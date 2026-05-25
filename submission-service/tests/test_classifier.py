"""
Unit tests for the image classifier.
These are pure function tests — no database, no HTTP, no MinIO.
"""
import io

import pytest
from PIL import Image

from app.classifier import (
    _classify_category,
    _classify_quality,
    _extract_dominant_colors,
    _invalid_result,
    classify_image,
)


def _make_image_bytes(width: int, height: int, color=(100, 150, 200), fmt="PNG") -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_classify_invalid_returns_photo_valid_false(invalid_bytes: bytes) -> None:
    result = classify_image(invalid_bytes)
    assert result["photo_valid"] is False
    assert result["contains_person"] is False


def test_classify_valid_png(small_png_bytes: bytes) -> None:
    result = classify_image(small_png_bytes)
    assert result["photo_valid"] is True
    assert "image_quality" in result
    assert "dominant_colors" in result
    assert "category" in result
    assert "contains_person" in result


def test_quality_low() -> None:
    assert _classify_quality(100, 100) == "low"


def test_quality_medium() -> None:
    assert _classify_quality(800, 700) == "medium"


def test_quality_high() -> None:
    assert _classify_quality(1600, 1300) == "high"


def test_category_landscape() -> None:
    img = Image.new("RGB", (1920, 800))
    assert _classify_category(img, 1920, 800) == "landscape"


def test_category_portrait() -> None:
    img = Image.new("RGB", (400, 900))
    assert _classify_category(img, 400, 900) == "portrait"


def test_category_other_square() -> None:
    img = Image.new("RGB", (600, 600), color=(200, 200, 200))
    result = _classify_category(img, 600, 600)
    assert result in ("other", "document")


def test_dominant_colors_returns_hex_list(small_png_bytes: bytes) -> None:
    img = Image.open(io.BytesIO(small_png_bytes))
    colors = _extract_dominant_colors(img)
    assert isinstance(colors, list)
    assert len(colors) <= 3
    for c in colors:
        assert c.startswith("#")
        assert len(c) == 7


def test_dominant_colors_solid_red() -> None:
    img = Image.new("RGB", (100, 100), color=(255, 0, 0))
    colors = _extract_dominant_colors(img)
    assert len(colors) >= 1
    # A solid red image should produce a reddish dominant color
    r_val = int(colors[0][1:3], 16)
    assert r_val > 150


def test_invalid_result_shape() -> None:
    result = _invalid_result()
    assert result["photo_valid"] is False
    assert result["image_quality"] == "low"
    assert result["dominant_colors"] == []
    assert result["category"] == "other"


def test_classify_large_jpeg(large_jpeg_bytes: bytes) -> None:
    result = classify_image(large_jpeg_bytes)
    assert result["photo_valid"] is True
    assert result["image_quality"] == "high"


def test_classify_landscape(landscape_jpeg_bytes: bytes) -> None:
    result = classify_image(landscape_jpeg_bytes)
    assert result["photo_valid"] is True
    assert result["category"] == "landscape"


def test_classify_portrait(portrait_jpeg_bytes: bytes) -> None:
    result = classify_image(portrait_jpeg_bytes)
    assert result["photo_valid"] is True
    assert result["category"] == "portrait"
