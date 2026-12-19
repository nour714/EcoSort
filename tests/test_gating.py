# -*- coding: utf-8 -*-
"""Unit tests for EcoSort 3-tier confidence gating policy."""
from ecosort.inference import decide


def test_decide_confident_high():
    assert decide(top1=88.5, margin=45.0, quality_warnings=[]) == "confident"


def test_decide_confident_mid_with_margin():
    assert decide(top1=65.0, margin=18.0, quality_warnings=[]) == "confident"


def test_decide_uncertain_close_runner_up():
    assert decide(top1=58.0, margin=8.0, quality_warnings=[]) == "uncertain"


def test_decide_rejected_below_low_threshold():
    assert decide(top1=39.0, margin=25.0, quality_warnings=[]) == "rejected"


def test_decide_rejected_on_flat_image_warning():
    assert decide(top1=95.0, margin=80.0, quality_warnings=["image_empty_or_flat"]) == "rejected"
