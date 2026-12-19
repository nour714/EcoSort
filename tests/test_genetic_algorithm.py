# -*- coding: utf-8 -*-
"""
Pytest verification for EcoSort Genetic Algorithm (Algorithms Course Module):
1. Runs deterministic Node.js unit tests for GA operators & convergence.
2. Verifies GA UI elements, scripts, bilingual translations, and zero inline onclicks.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_genetic_algorithm_node_suite():
    test_file = ROOT / "tests" / "test_genetic_algorithm.test.js"
    result = subprocess.run(
        ["node", "--test", str(test_file)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"GA Node tests failed:\n{result.stdout}\n{result.stderr}"


def test_ga_ui_wired_cleanly_with_zero_inline_handlers():
    index_html = (ROOT / "index.html").read_text(encoding="utf-8")
    ga_ui_js = (ROOT / "static" / "js" / "modules" / "ga-ui.js").read_text(encoding="utf-8")
    ga_algo_js = (ROOT / "static" / "js" / "algorithms" / "genetic-algorithm.js").read_text(encoding="utf-8")
    trans_js = (ROOT / "static" / "js" / "data" / "translations.js").read_text(encoding="utf-8")

    assert 'id="ga-optimizer-section"' in index_html
    assert 'id="btn-run-ga"' in index_html
    assert 'static/js/algorithms/genetic-algorithm.js' in index_html
    assert 'static/js/modules/ga-ui.js' in index_html
    assert "gaPanelTitle" in trans_js
    assert "btnPlotGaTour" in trans_js

    for name, src in [("ga-ui.js", ga_ui_js), ("genetic-algorithm.js", ga_algo_js)]:
        matches = re.findall(r"\bonclick\s*=", src, re.IGNORECASE)
        assert len(matches) == 0, f"Found inline onclick in {name}: {matches}"
