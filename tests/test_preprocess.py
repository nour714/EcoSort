# -*- coding: utf-8 -*-
"""
Unit tests for VGG16 Caffe preprocessing, EXIF handling, image quality guardrails,
and DecompressionBombError safety.
"""
import io
import numpy as np
import pytest
from PIL import Image

from ecosort.preprocess import (
    InvalidImageError,
    VGG16_BGR_MEANS,
    check_image_quality,
    load_image,
    preprocess_image,
    vgg16_preprocess_array,
)


def test_vgg16_preprocess_matches_caffe_bgr_mean_subtraction():
    rgb = np.array([[[200.0, 150.0, 100.0]]], dtype=np.float32)
    out = vgg16_preprocess_array(rgb)
    # BGR = [100, 150, 200] minus [103.939, 116.779, 123.68]
    expected = np.array([[[100.0 - 103.939, 150.0 - 116.779, 200.0 - 123.68]]], dtype=np.float32)
    assert np.allclose(out, expected, atol=1e-4)
    assert out.dtype == np.float32
    assert np.allclose(VGG16_BGR_MEANS, [103.939, 116.779, 123.68], atol=1e-4)


def test_preprocess_image_shape_and_dtype(sample_jpeg_bytes):
    batch, warnings = preprocess_image(sample_jpeg_bytes)
    assert batch.shape == (1, 224, 224, 3)
    assert batch.dtype == np.float32
    assert not np.isnan(batch).any()
    assert isinstance(warnings, list)


def test_rgba_transparent_png_composited_to_rgb(sample_rgba_bytes):
    img = load_image(sample_rgba_bytes)
    assert img.mode == "RGB"
    # Semi-transparent red (255,0,0,128) over white (255,255,255) -> pinkish RGB
    r, g, b = img.getpixel((10, 10))
    assert r == 255 and 100 <= g <= 140 and 100 <= b <= 140


def test_quality_warnings_for_flat_dark_and_bright():
    flat_dark = Image.new("RGB", (224, 224), color=(10, 10, 10))
    w_dark = check_image_quality(flat_dark)
    assert "image_empty_or_flat" in w_dark
    assert "image_too_dark" in w_dark

    flat_bright = Image.new("RGB", (224, 224), color=(245, 245, 245))
    w_bright = check_image_quality(flat_bright)
    assert "image_empty_or_flat" in w_bright
    assert "image_too_bright" in w_bright


def test_invalid_bytes_raises_invalid_image_error():
    with pytest.raises(InvalidImageError):
        load_image(b"definitely-not-an-image")


def test_decompression_bomb_caught_as_invalid_image():
    img = Image.new("RGB", (64, 64), color=(128, 128, 128))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw_bytes = buf.getvalue()

    original_max = Image.MAX_IMAGE_PIXELS
    try:
        Image.MAX_IMAGE_PIXELS = 100
        with pytest.raises(InvalidImageError) as exc_info:
            load_image(raw_bytes)
        assert "Decompression Bomb" in str(exc_info.value)
    finally:
        Image.MAX_IMAGE_PIXELS = original_max
