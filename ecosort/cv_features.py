# -*- coding: utf-8 -*-
"""
EcoSort - Classical Computer Vision 377-Feature Extractor & Benchmark Loader
============================================================================
Matches the exact feature dimensions evaluated in `docs/metrics/ecosort_cv_features.csv`:
  1. Shape Descriptors  (5 features):   area_ratio, aspect_ratio, extent, compactness, edge_density
  2. Color Histogram    (48 features):  16 bins x 3 HSV channels (H, S, V) L1-normalized
  3. HOG Descriptors    (324 features): 64x64 image -> 4x4 cells (16x16 px) -> 3x3 blocks of 2x2 cells x 9 orientations

Pure Pillow + NumPy implementation: runs identically in both local Flask/Docker
and Vercel Serverless runtimes with zero OpenCV/C++ binary requirement.
"""
import base64
import csv
import io
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw

from ecosort.config import Config
from ecosort.knowledge import WASTE_KNOWLEDGE_BASE
from ecosort.preprocess import load_image

_CV_CLASSIFIER_CACHE = None
_CV_CLASSIFIER_LOADED = False


def _get_cv_classifier():
    """Safely load optional trained 377-feature Classical CV SVM classifier if present."""
    global _CV_CLASSIFIER_CACHE, _CV_CLASSIFIER_LOADED
    if _CV_CLASSIFIER_LOADED:
        return _CV_CLASSIFIER_CACHE

    _CV_CLASSIFIER_LOADED = True
    model_path = Path(Config.MODEL_PATH).parent / "cv_377_classifier.joblib"
    if not model_path.is_file():
        return None
    try:
        import joblib
        _CV_CLASSIFIER_CACHE = joblib.load(model_path)
    except Exception:
        _CV_CLASSIFIER_CACHE = None
    return _CV_CLASSIFIER_CACHE


def predict_with_cv_classifier(combined_vec: np.ndarray) -> Dict[str, Any] | None:
    """Run live Classical CV (377-feature SVM) prediction if the classifier bundle is available."""
    bundle = _get_cv_classifier()
    if not bundle or "model" not in bundle:
        return None
    try:
        clf = bundle["model"]
        class_names = bundle.get("class_names") or Config.CLASS_NAMES
        probs = clf.predict_proba(combined_vec.reshape(1, -1))[0]
        order = np.argsort(probs)[::-1]
        top1_idx = int(order[0])
        pred_cls = class_names[top1_idx]
        info = WASTE_KNOWLEDGE_BASE.get(pred_cls, WASTE_KNOWLEDGE_BASE["trash"])
        return {
            "class_name": pred_cls,
            "confidence": round(float(probs[top1_idx] * 100.0), 1),
            "material_name_ar": info["material_name_ar"],
            "material_name_en": info["material_name_en"],
            "classifier": "RBF-SVM (377 CV Features)",
            "top_3": [
                {
                    "class_name": class_names[int(i)],
                    "confidence": round(float(probs[int(i)] * 100.0), 1),
                }
                for i in order[:3]
            ],
        }
    except Exception:
        return None

# Exact VGG16 per-class test report from EcoSort_DL_Project.ipynb (374 TrashNet test images)
VGG16_TEST_REPORT = {
    "model_name": "EcoSort_VGG16",
    "dataset": "TrashNet (2,527 images; 70% train / 15% val / 15% test)",
    "test_samples": 374,
    "overall_accuracy": 89.04,
    "macro_f1": 88.0,
    "weighted_f1": 89.0,
    "small_cnn_accuracy": 46.79,
    "input_size": "224x224x3",
    "preprocess": "vgg16.preprocess_input (RGB->BGR, ImageNet mean subtraction)",
    "fine_tuned_layers": ["block5_conv1", "block5_conv2", "block5_conv3", "block5_pool"],
    "per_class": [
        {"class_name": "cardboard", "precision": 88.0, "recall": 96.0, "f1": 92.0, "support": 55},
        {"class_name": "glass", "precision": 87.0, "recall": 82.0, "f1": 84.0, "support": 65},
        {"class_name": "metal", "precision": 89.0, "recall": 92.0, "f1": 90.0, "support": 60},
        {"class_name": "paper", "precision": 95.0, "recall": 94.0, "f1": 94.0, "support": 97},
        {"class_name": "plastic", "precision": 87.0, "recall": 83.0, "f1": 85.0, "support": 70},
        {"class_name": "trash", "precision": 82.0, "recall": 85.0, "f1": 84.0, "support": 27},
    ],
}


def _pil_to_data_uri(img: Image.Image, max_dim: int = 260, quality: int = 82) -> str:
    w, h = img.size
    scale = min(1.0, max_dim / max(w, h))
    if scale < 1.0:
        img = img.resize(
            (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
            Image.Resampling.BILINEAR,
        )
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _otsu_threshold(gray_u8: np.ndarray) -> int:
    """Compute optimal global threshold via Otsu's between-class variance maximization."""
    hist, _ = np.histogram(gray_u8.ravel(), bins=256, range=(0, 256))
    total = float(gray_u8.size)
    if total == 0:
        return 128

    prob = hist.astype(np.float64) / total
    omega = np.cumsum(prob)
    mu = np.cumsum(prob * np.arange(256, dtype=np.float64))
    mu_t = mu[-1]

    denom = omega * (1.0 - omega)
    valid = denom > 1e-12
    sigma_b = np.zeros(256, dtype=np.float64)
    sigma_b[valid] = ((mu_t * omega[valid] - mu[valid]) ** 2) / denom[valid]
    return int(np.argmax(sigma_b))


def _sobel_gradients(gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute Sobel Gx, Gy, and gradient magnitude on a 2D float32 array."""
    padded = np.pad(gray, ((1, 1), (1, 1)), mode="edge")
    gx = (
        -padded[:-2, :-2] + padded[:-2, 2:]
        - 2.0 * padded[1:-1, :-2] + 2.0 * padded[1:-1, 2:]
        - padded[2:, :-2] + padded[2:, 2:]
    )
    gy = (
        -padded[:-2, :-2] - 2.0 * padded[:-2, 1:-1] - padded[:-2, 2:]
        + padded[2:, :-2] + 2.0 * padded[2:, 1:-1] + padded[2:, 2:]
    )
    mag = np.hypot(gx, gy)
    return gx, gy, mag


def extract_shape_features(img: Image.Image) -> Tuple[np.ndarray, Dict[str, Any], Image.Image]:
    """
    Extract 5 classical shape descriptors using Otsu segmentation + foreground geometry:
    [area_ratio, aspect_ratio, extent, compactness, edge_density]
    """
    small = img.resize((128, 128), Image.Resampling.BILINEAR)
    gray_u8 = np.asarray(small.convert("L"), dtype=np.uint8)
    thresh = _otsu_threshold(gray_u8)

    # Estimate background polarity from border pixels (object usually centered against lighter/darker bg)
    border = np.concatenate([gray_u8[0, :], gray_u8[-1, :], gray_u8[:, 0], gray_u8[:, -1]])
    bg_is_bright = float(np.mean(border)) >= thresh
    mask = (gray_u8 < thresh) if bg_is_bright else (gray_u8 > thresh)

    # Fallback if mask is nearly empty or full
    fg_pixels = int(np.sum(mask))
    total_pixels = int(mask.size)
    if fg_pixels < 16 or fg_pixels > int(total_pixels * 0.96):
        _, _, mag = _sobel_gradients(gray_u8.astype(np.float32))
        mask = mag > float(np.percentile(mag, 75))
        fg_pixels = max(1, int(np.sum(mask)))

    ys, xs = np.nonzero(mask)
    y_min, y_max = int(ys.min()), int(ys.max())
    x_min, x_max = int(xs.min()), int(xs.max())
    bbox_w = max(1, x_max - x_min + 1)
    bbox_h = max(1, y_max - y_min + 1)
    bbox_area = float(bbox_w * bbox_h)

    area_ratio = float(fg_pixels) / float(total_pixels)
    aspect_ratio = float(bbox_w) / float(bbox_h)
    extent = float(fg_pixels) / bbox_area

    # Boundary pixel count via 4-neighborhood erosion difference
    padded = np.pad(mask, ((1, 1), (1, 1)), mode="constant", constant_values=False)
    eroded = (
        padded[1:-1, 1:-1]
        & padded[:-2, 1:-1]
        & padded[2:, 1:-1]
        & padded[1:-1, :-2]
        & padded[1:-1, 2:]
    )
    boundary = mask & (~eroded)
    perimeter = max(1.0, float(np.sum(boundary)))
    compactness = min(1.0, float((4.0 * math.pi * fg_pixels) / (perimeter * perimeter)))
    edge_density = float(perimeter) / float(total_pixels)

    vec = np.array(
        [area_ratio, aspect_ratio, extent, compactness, edge_density],
        dtype=np.float32,
    )

    # Create ROI visual overlay
    vis = small.convert("RGB").copy()
    vis_arr = np.asarray(vis, dtype=np.uint8).copy()
    vis_arr[boundary] = [16, 185, 129]  # Emerald contour highlight
    vis = Image.fromarray(vis_arr)
    draw = ImageDraw.Draw(vis)
    draw.rectangle([x_min, y_min, x_max, y_max], outline=(245, 158, 11), width=2)

    meta = {
        "otsu_threshold": int(thresh),
        "area_ratio": round(area_ratio, 4),
        "aspect_ratio": round(aspect_ratio, 4),
        "extent": round(extent, 4),
        "compactness": round(compactness, 4),
        "edge_density": round(edge_density, 4),
        "bbox": [x_min, y_min, bbox_w, bbox_h],
    }
    return vec, meta, vis


def extract_color_histogram_features(img: Image.Image) -> Tuple[np.ndarray, Dict[str, Any], Image.Image]:
    """
    Extract 48 HSV color histogram features (16 bins x 3 channels = 48),
    each channel normalized to sum to 1.0.
    """
    small = img.resize((128, 128), Image.Resampling.BILINEAR)
    hsv_arr = np.asarray(small.convert("HSV"), dtype=np.uint8)

    h_hist, _ = np.histogram(hsv_arr[:, :, 0], bins=16, range=(0, 256))
    s_hist, _ = np.histogram(hsv_arr[:, :, 1], bins=16, range=(0, 256))
    v_hist, _ = np.histogram(hsv_arr[:, :, 2], bins=16, range=(0, 256))

    h_norm = h_hist.astype(np.float32) / max(1.0, float(h_hist.sum()))
    s_norm = s_hist.astype(np.float32) / max(1.0, float(s_hist.sum()))
    v_norm = v_hist.astype(np.float32) / max(1.0, float(v_hist.sum()))

    vec = np.concatenate([h_norm, s_norm, v_norm]).astype(np.float32)

    # Render clean HSV saturation heatmap visualization
    sat = hsv_arr[:, :, 1]
    val = hsv_arr[:, :, 2]
    vis_rgb = np.stack([sat, val, (255 - sat) // 2], axis=-1).astype(np.uint8)
    vis = Image.fromarray(vis_rgb, mode="RGB")

    meta = {
        "bins_per_channel": 16,
        "channels": ["H", "S", "V"],
        "mean_hue": round(float(np.mean(hsv_arr[:, :, 0])), 1),
        "mean_saturation": round(float(np.mean(sat)), 1),
        "mean_value": round(float(np.mean(val)), 1),
        "hist_h": [round(float(x), 4) for x in h_norm],
        "hist_s": [round(float(x), 4) for x in s_norm],
        "hist_v": [round(float(x), 4) for x in v_norm],
    }
    return vec, meta, vis


def extract_hog_features(img: Image.Image) -> Tuple[np.ndarray, Dict[str, Any], Image.Image]:
    """
    Extract exact 324 HOG features:
    - Image resized to 64x64 grayscale
    - 4x4 grid of 16x16 pixel cells
    - 9 unsigned orientation bins in [0, 180) degrees
    - 3x3 overlapping blocks of 2x2 cells with L2-Hys normalization:
      3 * 3 * 2 * 2 * 9 = 324 features
    """
    gray_img = img.resize((64, 64), Image.Resampling.BILINEAR).convert("L")
    gray = np.asarray(gray_img, dtype=np.float32)

    gx, gy, mag = _sobel_gradients(gray)
    angles = (np.degrees(np.arctan2(gy, gx)) % 180.0).astype(np.float32)

    cell_size = 16
    n_cells = 64 // cell_size  # 4
    n_bins = 9
    bin_width = 180.0 / n_bins  # 20 deg

    cell_hists = np.zeros((n_cells, n_cells, n_bins), dtype=np.float32)
    for cy in range(n_cells):
        for cx in range(n_cells):
            y0, y1 = cy * cell_size, (cy + 1) * cell_size
            x0, x1 = cx * cell_size, (cx + 1) * cell_size
            c_mag = mag[y0:y1, x0:x1].ravel()
            c_ang = angles[y0:y1, x0:x1].ravel()

            bin_pos = c_ang / bin_width
            b0 = np.floor(bin_pos).astype(np.int32) % n_bins
            b1 = (b0 + 1) % n_bins
            w1 = bin_pos - np.floor(bin_pos)
            w0 = 1.0 - w1

            np.add.at(cell_hists[cy, cx], b0, c_mag * w0)
            np.add.at(cell_hists[cy, cx], b1, c_mag * w1)

    blocks: List[np.ndarray] = []
    eps = 1e-6
    for by in range(n_cells - 1):  # 3
        for bx in range(n_cells - 1):  # 3
            block = cell_hists[by:by + 2, bx:bx + 2, :].ravel()
            norm = float(np.sqrt(np.sum(block * block) + eps))
            block = block / norm
            block = np.clip(block, 0.0, 0.2)
            norm2 = float(np.sqrt(np.sum(block * block) + eps))
            blocks.append((block / norm2).astype(np.float32))

    vec = np.concatenate(blocks).astype(np.float32)  # 324

    # High-resolution gradient magnitude preview for visual inspection
    gray_vis = np.asarray(img.resize((128, 128), Image.Resampling.BILINEAR).convert("L"), dtype=np.float32)
    _, _, mag_vis = _sobel_gradients(gray_vis)
    max_m = float(np.percentile(mag_vis, 99)) + 1e-6
    mag_u8 = np.clip((mag_vis / max_m) * 255.0, 0, 255).astype(np.uint8)
    # Cool cyan-emerald edge map
    vis_rgb = np.stack([mag_u8 // 4, mag_u8, np.clip(mag_u8 * 1.15, 0, 255).astype(np.uint8)], axis=-1)
    vis = Image.fromarray(vis_rgb, mode="RGB")

    # Dominant orientation bin across the entire image
    total_orient = np.sum(cell_hists, axis=(0, 1))
    dom_bin = int(np.argmax(total_orient))

    meta = {
        "cell_grid": "4x4 (16x16 px)",
        "block_grid": "3x3 (2x2 cells)",
        "orientation_bins": n_bins,
        "mean_gradient": round(float(np.mean(mag)), 2),
        "dominant_angle_deg": int(dom_bin * bin_width),
        "vector_l2_norm": round(float(np.linalg.norm(vec)), 4),
    }
    return vec, meta, vis


def extract_combined_cv_features(image_bytes: bytes) -> Dict[str, Any]:
    """
    Run the full 377-feature Classical CV extraction pipeline on uploaded image bytes
    and return quantitative descriptors + 4 visual inspection stages.
    """
    t0 = time.time()
    img = load_image(image_bytes)

    shape_vec, shape_meta, shape_vis = extract_shape_features(img)
    color_vec, color_meta, color_vis = extract_color_histogram_features(img)
    hog_vec, hog_meta, hog_vis = extract_hog_features(img)

    combined = np.concatenate([shape_vec, color_vec, hog_vec]).astype(np.float32)
    cv_prediction = predict_with_cv_classifier(combined)
    elapsed_ms = round((time.time() - t0) * 1000.0, 2)

    return {
        "status": "success",
        "total_features": int(combined.shape[0]),
        "breakdown": {
            "shape": int(shape_vec.shape[0]),
            "color_histogram": int(color_vec.shape[0]),
            "hog": int(hog_vec.shape[0]),
        },
        "extraction_time_ms": elapsed_ms,
        "cv_prediction": cv_prediction,
        "image_dimensions": {"width": img.width, "height": img.height},
        "shape_metrics": shape_meta,
        "color_metrics": color_meta,
        "hog_metrics": hog_meta,
        "vector_stats": {
            "min": round(float(np.min(combined)), 4),
            "max": round(float(np.max(combined)), 4),
            "mean": round(float(np.mean(combined)), 4),
            "std": round(float(np.std(combined)), 4),
        },
        "stages": [
            {
                "id": "original",
                "title_ar": "الصورة الأصلية",
                "title_en": "Original Capture",
                "subtitle_ar": f"{img.width}×{img.height} RGB بعد تصحيح EXIF",
                "subtitle_en": f"{img.width}×{img.height} EXIF-corrected RGB",
                "image": _pil_to_data_uri(img),
            },
            {
                "id": "shape_roi",
                "title_ar": "استخراج الشكل (5 ميزات)",
                "title_en": "Shape & Contour ROI (5)",
                "subtitle_ar": f"Otsu={shape_meta['otsu_threshold']} • Extent={shape_meta['extent']}",
                "subtitle_en": f"Otsu={shape_meta['otsu_threshold']} • Extent={shape_meta['extent']}",
                "image": _pil_to_data_uri(shape_vis),
            },
            {
                "id": "color_hsv",
                "title_ar": "مخطط الألوان HSV (48 ميزة)",
                "title_en": "HSV Color Histogram (48)",
                "subtitle_ar": f"16×3 قنوات • S̄={color_meta['mean_saturation']}",
                "subtitle_en": f"16×3 bins • Mean S={color_meta['mean_saturation']}",
                "image": _pil_to_data_uri(color_vis),
            },
            {
                "id": "hog_edges",
                "title_ar": "تدرجات HOG (324 ميزة)",
                "title_en": "HOG Gradients (324)",
                "subtitle_ar": f"الزاوية السائدة {hog_meta['dominant_angle_deg']}° • 9 اتجاهات",
                "subtitle_en": f"Dominant {hog_meta['dominant_angle_deg']}° • 9 bins",
                "image": _pil_to_data_uri(hog_vis),
            },
        ],
        "benchmarks": load_benchmarks_summary(),
    }


def load_benchmarks_summary() -> Dict[str, Any]:
    """Load empirical CV vs DL comparison table from `ecosort_cv_features.csv`."""
    csv_path = Path(Config.BENCHMARKS_CSV_PATH)
    methods: List[Dict[str, Any]] = []

    if csv_path.is_file():
        with open(csv_path, "r", encoding="utf-8", newline="") as fp:
            reader = csv.DictReader(fp)
            for row in reader:
                method = (row.get("Method") or "").strip()
                features = (row.get("Features") or "").strip()
                raw_acc = float(row.get("Test Accuracy") or 0.0)
                acc_pct = round(raw_acc * 100.0 if raw_acc <= 1.0 else raw_acc, 2)
                category = "dl" if "DL" in method or "CNN" in method or "VGG16" in method else "cv"
                methods.append({
                    "method": method,
                    "features": features,
                    "accuracy_pct": acc_pct,
                    "category": category,
                })

    if not methods:
        # Fallback mirror of docs/metrics/ecosort_cv_features.csv when /docs/ is excluded (e.g. Vercel)
        methods = [
            {"method": "Shape Only (5)", "features": "5", "accuracy_pct": 32.02, "category": "cv"},
            {"method": "HOG Only (324)", "features": "324", "accuracy_pct": 59.68, "category": "cv"},
            {"method": "Color Hist Only (48)", "features": "48", "accuracy_pct": 69.96, "category": "cv"},
            {"method": "Combined CV (377)", "features": "377", "accuracy_pct": 70.36, "category": "cv"},
            {"method": "Small CNN (DL Scratch)", "features": "Auto", "accuracy_pct": 46.79, "category": "dl"},
            {"method": "VGG16 (DL Transfer)", "features": "Auto", "accuracy_pct": 89.04, "category": "dl"},
        ]

    return {
        "source_csv": csv_path.name,
        "methods": methods,
        "vgg16_report": VGG16_TEST_REPORT,
    }
