#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcoSort - Post-Deployment Health, VGG16 Inference & CV 377 Verification Script
"""
import argparse
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import requests
except ImportError:
    requests = None


def generate_sample_image_bytes() -> bytes:
    """Generate a textured 224x224 RGB JPEG sample for verification."""
    rng = np.random.default_rng(42)
    arr = rng.integers(40, 210, size=(224, 224, 3), dtype=np.uint8)
    arr[56:168, 70:154] = [215, 175, 55]
    img = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def check_deployment(base_url: str, timeout: int = 25) -> bool:
    base_url = base_url.rstrip("/")
    print(f"=== EcoSort Verification for {base_url} ===")
    if not requests:
        print("[FAIL] 'requests' library is required.")
        return False

    # 1. Health
    resp = requests.get(f"{base_url}/health", timeout=timeout)
    print(f"1. GET /health -> HTTP {resp.status_code}: {resp.json()}")
    if resp.status_code != 200 or not resp.json().get("model_loaded"):
        print("   [FAIL] Health check failed or model not loaded.")
        return False

    # 2. Benchmarks
    b_resp = requests.get(f"{base_url}/api/benchmarks", timeout=timeout)
    print(f"2. GET /api/benchmarks -> HTTP {b_resp.status_code} ({len(b_resp.json().get('methods', []))} methods)")
    if b_resp.status_code != 200:
        return False

    # 3. Classical CV 377
    img_bytes = generate_sample_image_bytes()
    cv_resp = requests.post(
        f"{base_url}/api/cv-features",
        files={"file": ("verify.jpg", img_bytes, "image/jpeg")},
        timeout=timeout,
    )
    cv_data = cv_resp.json()
    print(f"3. POST /api/cv-features -> HTTP {cv_resp.status_code} (features={cv_data.get('total_features')})")
    if cv_resp.status_code != 200 or cv_data.get("total_features") != 377:
        return False

    # 4. VGG16 Predict
    p_resp = requests.post(
        f"{base_url}/predict",
        files={"file": ("verify.jpg", img_bytes, "image/jpeg")},
        timeout=timeout,
    )
    p_data = p_resp.json()
    print(
        f"4. POST /predict -> HTTP {p_resp.status_code}: "
        f"{p_data.get('class_name')} ({p_data.get('confidence')}%) "
        f"[{p_data.get('model_version')}]"
    )
    if p_resp.status_code != 200 or p_data.get("status") != "success":
        return False

    # 5. Local bundle check
    root = Path(__file__).resolve().parent.parent
    for name in ("ecosort_vgg16.keras", "ecosort_vgg16.tflite"):
        p = root / "models" / name
        if p.is_file():
            print(f"   [OK] Found models/{name} ({p.stat().st_size / (1024*1024):.2f} MB)")

    print("=== All EcoSort VGG16 + CV 377 checks PASSED! ===")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EcoSort Deployment Verification")
    parser.add_argument("--url", default="http://127.0.0.1:5000")
    parser.add_argument("--timeout", type=int, default=25)
    args = parser.parse_args()
    sys.exit(0 if check_deployment(args.url, args.timeout) else 1)
