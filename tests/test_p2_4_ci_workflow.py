# -*- coding: utf-8 -*-
"""
Tests for P2-4: GitHub Actions CI workflow validation.
"""
from pathlib import Path


def test_ci_workflow_structure():
    ci_file = Path(".github") / "workflows" / "ci.yml"
    assert ci_file.exists(), ".github/workflows/ci.yml must exist"

    content = ci_file.read_text(encoding="utf-8")

    # 1. Node test step
    assert "setup-node" in content
    assert "node --test tests/*.test.js" in content

    # 2. Playwright audit step
    assert "playwright install" in content
    assert "test_ui_audit.py" in content
