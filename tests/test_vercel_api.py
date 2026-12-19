# -*- coding: utf-8 -*-
"""
Tests for EcoSort Vercel Serverless Function API (api/index.py)
"""
import io
from unittest.mock import patch
import numpy as np
import pytest
from api.index import app as vercel_app


@pytest.fixture
def vercel_client():
    vercel_app.config['TESTING'] = True
    with vercel_app.test_client() as client:
        yield client


def test_vercel_health_endpoint(vercel_client):
    res = vercel_client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'healthy'
    assert data['model_name'] == 'EcoSort_VGG16'
    assert data['cv_features_available'] is True
    assert data['knowledge_base_ready'] is True
    assert len(data['classes']) == 6


def test_vercel_benchmarks_and_cv_features(vercel_client, sample_jpeg_bytes):
    res_bench = vercel_client.get('/api/benchmarks')
    assert res_bench.status_code == 200
    assert res_bench.get_json()['vgg16_report']['overall_accuracy'] == 89.04

    res_cv = vercel_client.post(
        '/api/cv-features',
        data={'file': (io.BytesIO(sample_jpeg_bytes), 'sample.jpg')},
        content_type='multipart/form-data',
    )
    assert res_cv.status_code == 200
    assert res_cv.get_json()['total_features'] == 377


def test_vercel_predict_with_mocked_engine_and_503_fallback(vercel_client, sample_jpeg_bytes):
    from api.index import engine

    fake_probs = np.array([0.88, 0.03, 0.03, 0.02, 0.02, 0.02], dtype=np.float32)  # cardboard
    with patch.object(type(engine), 'is_loaded', property(lambda self: True)), \
         patch.object(engine, '_run_raw_inference', return_value=fake_probs):
        res = vercel_client.post(
            '/predict',
            data={'file': (io.BytesIO(sample_jpeg_bytes), 'box.jpg')},
            content_type='multipart/form-data',
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body['class_name'] == 'cardboard'
        assert body['decision'] == 'confident'

    with patch.object(type(engine), 'is_loaded', property(lambda self: False)), \
         patch.object(engine, 'load_model', return_value=False):
        res_503 = vercel_client.post(
            '/predict',
            data={'file': (io.BytesIO(sample_jpeg_bytes), 'box.jpg')},
            content_type='multipart/form-data',
        )
        assert res_503.status_code == 503


def test_vercel_security_headers(vercel_client):
    res = vercel_client.get('/health')
    assert res.headers.get('X-Content-Type-Options') == 'nosniff'
    assert res.headers.get('X-Frame-Options') == 'SAMEORIGIN'
    assert res.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'
    assert res.headers.get('Permissions-Policy') == 'camera=(self), geolocation=(), microphone=()'


def test_vercel_startup_error_forces_500_and_no_leak():
    import json
    import sys
    from werkzeug.test import Client
    from werkzeug.wrappers import Response

    with patch.dict(sys.modules):
        sys.modules.pop("api.index", None)
        with patch("flask.Flask", side_effect=RuntimeError("Simulated critical startup error")):
            import api.index as error_module
            assert error_module.STARTUP_ERROR is not None

            client = Client(error_module.app, Response)
            resp = client.get("/health")
            assert resp.status_code == 500

            text = resp.get_data(as_text=True)
            assert "Traceback" not in text
            assert "sys_path" not in text
            assert "python_version" not in text
            assert "Simulated critical startup error" not in text

            payload = json.loads(text)
            assert payload == {
                "status": "error",
                "message": "Service temporarily unavailable"
            }


def test_vercel_health_reports_backend_proxy_flag(vercel_client, monkeypatch):
    monkeypatch.setenv('ECOSORT_BACKEND_URL', 'https://mock-backend.railway.app')
    res = vercel_client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['backend_proxy_configured'] is True
    assert data['status'] == 'healthy'
