# -*- coding: utf-8 -*-
"""
EcoSort Image Loading, Quality Guardrails, and VGG16 Preprocessing Module
=========================================================================
Pure Pillow + NumPy implementation (zero TensorFlow dependency) so both the
local Flask server and Vercel LiteRT serverless function execute bit-exact
VGG16 preprocessing matching `tf.keras.applications.vgg16.preprocess_input`.
"""
import io
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from ecosort.config import Config

# Caffe / ImageNet channel means in BGR order (exact Keras VGG16 constants)
VGG16_BGR_MEANS = np.array([103.939, 116.779, 123.68], dtype=np.float32)


class InvalidImageError(ValueError):
    """Raised when uploaded bytes cannot be decoded as a safe valid image."""


def load_image(image_bytes: bytes) -> Image.Image:
    """
    Safely decode raw image bytes into an EXIF-oriented RGB PIL Image.
    Composites transparent images over a clean white background and guards
    against decompression bombs.
    """
    if not image_bytes:
        raise InvalidImageError("لم يتم استلام بيانات صورة صالحة.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)

            # Composite alpha channel over white background for PNG/WEBP transparency
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                return bg

            return img.convert("RGB")
    except Image.DecompressionBombError as e:
        raise InvalidImageError(f"تم رفض الصورة لأسباب أمنية (Decompression Bomb): {e}") from e
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise InvalidImageError(f"الملف المرفوع ليس ملف صورة صالح: {e}") from e


def _laplacian_variance(gray: np.ndarray) -> float:
    """Compute discrete 4-neighbor Laplacian variance as a sharpness proxy."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    center = gray[1:-1, 1:-1]
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * center
    )
    return float(np.var(lap))


def check_image_quality(img: Image.Image) -> List[str]:
    """
    Evaluate image quality heuristics before neural inference.
    Returns a list of canonical warning codes:
    - 'image_empty_or_flat'
    - 'image_too_dark'
    - 'image_too_bright'
    - 'image_blurry'
    """
    warnings: List[str] = []
    # Analyze at standard 224x224 grayscale resolution for consistent thresholds
    gray_img = img.resize((224, 224), Image.Resampling.BILINEAR).convert("L")
    gray = np.asarray(gray_img, dtype=np.float32)

    mean_val = float(np.mean(gray))
    std_val = float(np.std(gray))
    blur_var = _laplacian_variance(gray)

    if std_val < Config.FLAT_STD_MIN:
        warnings.append("image_empty_or_flat")
    if mean_val < Config.DARK_MEAN_MAX:
        warnings.append("image_too_dark")
    elif mean_val > Config.BRIGHT_MEAN_MIN:
        warnings.append("image_too_bright")

    if "image_empty_or_flat" not in warnings and blur_var < Config.BLUR_VAR_MIN:
        warnings.append("image_blurry")

    return warnings


def vgg16_preprocess_array(rgb_array: np.ndarray) -> np.ndarray:
    """
    Apply exact Keras VGG16 Caffe preprocessing:
    1. Cast to float32 in [0, 255] range (no /255 scaling).
    2. Reverse channel order RGB -> BGR.
    3. Subtract ImageNet channel means [103.939, 116.779, 123.68].
    """
    arr = np.asarray(rgb_array, dtype=np.float32)
    bgr = arr[..., ::-1].copy()
    bgr -= VGG16_BGR_MEANS
    return bgr


def preprocess_image(
    image_bytes: bytes,
    target_size: Tuple[int, int] = Config.INPUT_SIZE,
    preprocess_mode: str = Config.PREPROCESS_MODE,
) -> Tuple[np.ndarray, List[str]]:
    """
    Decode, inspect quality, resize with bilinear interpolation (matching
    `tf.keras.utils.image_dataset_from_directory`), and normalize into a
    `(1, H, W, 3)` float32 tensor batch.
    """
    img = load_image(image_bytes)
    quality_warnings = check_image_quality(img)

    resized = img.resize(target_size, Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32)

    if preprocess_mode == "vgg16_caffe":
        processed = vgg16_preprocess_array(arr)
    elif preprocess_mode == "zero_one":
        processed = arr / 255.0
    elif preprocess_mode == "signed":
        processed = (arr / 127.5) - 1.0
    else:
        processed = vgg16_preprocess_array(arr)

    tensor_batch = np.expand_dims(processed, axis=0).astype(np.float32)
    return tensor_batch, quality_warnings
