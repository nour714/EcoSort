#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcoSort - Train Lightweight Classical CV 377-Feature Classifier
===============================================================
Extracts the exact 377 classical CV features from `ecosort/cv_features.py`:
  Shape (5) + HSV Color Histogram (48) + HOG (324) = 377 features
and trains a compact StandardScaler + RBF SVM classifier (`models/cv_377_classifier.joblib`)
for live side-by-side CV vs VGG16 comparison inside the EcoSort web lab.
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ecosort.config import Config  # noqa: E402
from ecosort.cv_features import (  # noqa: E402
    extract_color_histogram_features,
    extract_hog_features,
    extract_shape_features,
)
from ecosort.preprocess import load_image  # noqa: E402


def _extract_one(args):
    img_path, label_idx = args
    img = load_image(img_path.read_bytes())
    s_vec, _, _ = extract_shape_features(img)
    c_vec, _, _ = extract_color_histogram_features(img)
    h_vec, _, _ = extract_hog_features(img)
    return np.concatenate([s_vec, c_vec, h_vec]).astype(np.float32), label_idx


def main():
    parser = argparse.ArgumentParser(description="Train EcoSort Classical CV 377-feature SVM classifier")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "raw" / "dataset-resized")
    parser.add_argument("--output", type=Path, default=ROOT / "models" / "cv_377_classifier.joblib")
    args = parser.parse_args()

    t0 = time.time()
    class_names = list(Config.CLASS_NAMES)
    tasks = []
    for idx, cls in enumerate(class_names):
        cls_dir = args.data_dir / cls
        for img_path in sorted(cls_dir.glob("*.jpg")):
            tasks.append((img_path, idx))

    print(f"Extracting 377 CV features from {len(tasks)} images...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_extract_one, tasks))

    X = np.vstack([r[0] for r in results])
    y = np.array([r[1] for r in results], dtype=np.int32)
    print(f"Extracted feature matrix {X.shape} in {time.time() - t0:.1f}s")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42, stratify=y
    )

    clf = Pipeline([
        ("scaler", StandardScaler()),
        ("svm", SVC(C=5.0, kernel="rbf", probability=True, random_state=42)),
    ])
    clf.fit(X_train, y_train)
    acc = accuracy_score(y_test, clf.predict(X_test))
    print(f"Classical CV (377) SVM Held-Out Test Accuracy: {acc * 100:.2f}% ({len(y_test)} images)")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": clf,
        "class_names": class_names,
        "feature_count": 377,
        "test_accuracy_pct": round(float(acc) * 100.0, 2),
    }
    joblib.dump(bundle, args.output, compress=3)
    print(f"Saved Classical CV classifier -> {args.output} ({args.output.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
