# -*- coding: utf-8 -*-
"""
Tests for P2-2: Frontend hygiene, translated toasts, zero fabricated latency,
and zero inline onclick handlers across web assets.
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent


def test_zero_inline_onclick_handlers_across_web_assets():
    """Verify there are zero inline onclick handlers in HTML or JS for strict CSP compatibility."""
    targets = [
        ROOT / "index.html",
        ROOT / "templates" / "index.html",
        ROOT / "static" / "js" / "app.js",
        ROOT / "static" / "js" / "modules" / "evaluation-ui.js",
        ROOT / "static" / "js" / "modules" / "vision-module.js",
        ROOT / "static" / "js" / "modules" / "cv-dl-lab.js",
    ]

    for target in targets:
        content = target.read_text(encoding="utf-8")
        matches = re.findall(r"\bonclick\s*=", content, re.IGNORECASE)
        assert len(matches) == 0, f"Found inline onclick in {target.name}: {matches}"


def test_no_fabricated_latency_or_dev_cmd_in_vision_module():
    vision_file = ROOT / "static" / "js" / "modules" / "vision-module.js"
    content = vision_file.read_text(encoding="utf-8")
    assert "18.5" not in content
    assert "python app.py" not in content


def test_translations_contain_step3_toasts():
    trans_file = ROOT / "static" / "js" / "data" / "translations.js"
    content = trans_file.read_text(encoding="utf-8")

    assert "toastDijkstraTitle" in content
    assert "toastAStarTitle" in content
    assert "toastNoRouteTitle" in content


def test_new_vgg16_and_cvdl_lab_scripts_linked():
    for html_path in (ROOT / "index.html", ROOT / "templates" / "index.html"):
        content = html_path.read_text(encoding="utf-8")
        assert "vision-module.js" in content
        assert "cv-dl-lab.js" in content
        assert "cv-lab.js" not in content
