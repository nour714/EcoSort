# -*- coding: utf-8 -*-
"""
Unit tests for Classical CV 377-feature extractor (Shape 5 + Color Hist 48 + HOG 324)
and empirical CV-vs-DL benchmark loader (`docs/metrics/ecosort_cv_features.csv`).
"""
import numpy as np

from ecosort.cv_features import (
    extract_color_histogram_features,
    extract_combined_cv_features,
    extract_hog_features,
    extract_shape_features,
    load_benchmarks_summary,
)
from ecosort.preprocess import load_image


def test_individual_feature_dimensions_sum_to_377(sample_jpeg_bytes):
    img = load_image(sample_jpeg_bytes)

    shape_vec, shape_meta, _ = extract_shape_features(img)
    color_vec, color_meta, _ = extract_color_histogram_features(img)
    hog_vec, hog_meta, _ = extract_hog_features(img)

    assert shape_vec.shape == (5,)
    assert color_vec.shape == (48,)
    assert hog_vec.shape == (324,)
    assert shape_vec.shape[0] + color_vec.shape[0] + hog_vec.shape[0] == 377

    assert not np.isnan(shape_vec).any() and not np.isinf(shape_vec).any()
    assert not np.isnan(color_vec).any() and not np.isinf(color_vec).any()
    assert not np.isnan(hog_vec).any() and not np.isinf(hog_vec).any()
    assert shape_meta["otsu_threshold"] >= 0
    assert color_meta["bins_per_channel"] == 16
    assert hog_meta["orientation_bins"] == 9


def test_combined_cv_features_report_structure(sample_jpeg_bytes):
    report = extract_combined_cv_features(sample_jpeg_bytes)
    assert report["status"] == "success"
    assert report["total_features"] == 377
    assert report["breakdown"] == {"shape": 5, "color_histogram": 48, "hog": 324}
    assert len(report["stages"]) == 4
    stage_ids = [s["id"] for s in report["stages"]]
    assert stage_ids == ["original", "shape_roi", "color_hsv", "hog_edges"]
    for st in report["stages"]:
        assert st["image"].startswith("data:image/jpeg;base64,")


def test_benchmarks_loader_reads_cv_vs_dl_csv():
    summary = load_benchmarks_summary()
    methods = summary["methods"]
    assert len(methods) == 6
    names = {m["method"]: m["accuracy_pct"] for m in methods}
    assert names["Combined CV (377)"] == 70.36
    assert names["Small CNN (DL Scratch)"] == 46.79
    assert names["VGG16 (DL Transfer)"] == 89.04
    assert summary["vgg16_report"]["overall_accuracy"] == 89.04
    assert len(summary["vgg16_report"]["per_class"]) == 6
