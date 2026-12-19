# -*- coding: utf-8 -*-
import io
import os
import sys
import pytest
from PIL import Image

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))


@pytest.fixture
def client():
    from app import app

    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def sample_jpeg_bytes():
    """Generate a textured 256x256 RGB JPEG so sharpness/variance checks see realistic detail."""
    import numpy as np

    rng = np.random.default_rng(42)
    arr = rng.integers(40, 210, size=(256, 256, 3), dtype=np.uint8)
    # Draw a bright centered rectangle to give clear Otsu foreground shape
    arr[64:192, 80:176] = [220, 180, 60]
    img = Image.fromarray(arr, mode='RGB')
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=92)
    return buf.getvalue()


@pytest.fixture
def sample_rgba_bytes():
    img = Image.new('RGBA', (250, 250), color=(255, 0, 0, 128))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()
