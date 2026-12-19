# -*- coding: utf-8 -*-
"""
Tests for P1-4: Drift prevention across single sources of truth.
"""
import json
import hashlib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_no_drift_index_html():
    src = ROOT_DIR / "index.html"
    dst = ROOT_DIR / "templates" / "index.html"

    assert src.exists(), "Root index.html must exist as primary source of truth"
    assert dst.exists(), "templates/index.html must exist for Flask rendering"
    assert sha256_file(src) == sha256_file(dst), "Drift detected between index.html and templates/index.html"


def test_no_drift_ecosort_package():
    root_ecosort = ROOT_DIR / "ecosort"
    for mod in ("config.py", "knowledge.py", "preprocess.py", "inference.py", "cv_features.py", "rate_limiter.py"):
        assert (root_ecosort / mod).exists(), f"Missing ecosort/{mod}"


def test_vercel_serverless_routing_and_no_unmatched_functions():
    vercel_path = ROOT_DIR / "vercel.json"
    with open(vercel_path, "r", encoding="utf-8") as fp:
        config = json.load(fp)

    rewrites = {r.get("source"): r.get("destination") for r in config.get("rewrites", [])}
    for route in ("/predict", "/health", "/api/cv-features", "/api/benchmarks"):
        assert route in rewrites, f"vercel.json missing rewrite for {route}"
        assert rewrites[route].split("?")[0] in ["/api/index.py", "/api", "/api/index"]

    funcs = config.get("functions", {})
    assert "api/index.py" not in funcs
