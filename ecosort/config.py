# -*- coding: utf-8 -*-
"""
EcoSort Configuration Module
Centralized configuration loaded from environment variables with safe defaults.
Aligned with EcoSort_VGG16 (EcoSort_DL_Project.ipynb) and 377-feature Classical CV.
"""
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


class Config:
    HOST = os.environ.get('HOST', '0.0.0.0')
    PORT = int(os.environ.get('PORT', 5000))
    DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1')

    # VGG16 Transfer Learning Model Paths & Preprocessing
    MODEL_PATH = os.environ.get(
        'MODEL_PATH',
        str(ROOT_DIR / "models" / "ecosort_vgg16.keras"),
    )
    TFLITE_MODEL_PATH = os.environ.get(
        'TFLITE_MODEL_PATH',
        str(ROOT_DIR / "models" / "ecosort_vgg16.tflite"),
    )
    INPUT_SIZE = (224, 224)
    # Exact match to tf.keras.applications.vgg16.preprocess_input (RGB->BGR, Caffe ImageNet mean sub)
    PREPROCESS_MODE = os.environ.get('PREPROCESS_MODE', 'vgg16_caffe')
    TTA_ENABLED = os.environ.get('TTA_ENABLED', 'False').lower() in ('true', '1')

    # Benchmarks CSV (CV vs DL empirical comparison table)
    BENCHMARKS_CSV_PATH = os.environ.get(
        'BENCHMARKS_CSV_PATH',
        str(ROOT_DIR / "docs" / "metrics" / "ecosort_cv_features.csv"),
    )

    # Confidence Gating Thresholds
    CONF_HIGH = float(os.environ.get('CONF_HIGH', 75.0))   # >= 75% for confident decision
    CONF_LOW = float(os.environ.get('CONF_LOW', 45.0))     # < 45% for rejected decision
    MARGIN_MIN = float(os.environ.get('MARGIN_MIN', 20.0))  # Top1 - Top2 margin >= 20%

    # Image Quality Thresholds (Pre-inference heuristics)
    BLUR_VAR_MIN = float(os.environ.get('BLUR_VAR_MIN', 35.0))
    DARK_MEAN_MAX = float(os.environ.get('DARK_MEAN_MAX', 30.0))
    BRIGHT_MEAN_MIN = float(os.environ.get('BRIGHT_MEAN_MIN', 230.0))
    FLAT_STD_MIN = float(os.environ.get('FLAT_STD_MIN', 15.0))

    # Request limits (4 MB)
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 4 * 1024 * 1024))

    # CORS settings
    CORS_ORIGINS = os.environ.get('CORS_ORIGINS', '*')

    # Standard TrashNet alphabetical class order (matching EcoSort_DL_Project.ipynb)
    CLASS_NAMES = ['cardboard', 'glass', 'metal', 'paper', 'plastic', 'trash']
