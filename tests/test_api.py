# -*- coding: utf-8 -*-
import base64
import io
from unittest.mock import patch
import numpy as np


def test_health_endpoint(client):
    res = client.get('/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'healthy'
    assert data['model_name'] == 'EcoSort_VGG16'
    assert data['cv_features_available'] is True
    assert data['knowledge_base_ready'] is True
    assert len(data['classes']) == 6
    assert data['config']['preprocess_mode'] == 'vgg16_caffe'


def test_benchmarks_endpoint(client):
    res = client.get('/api/benchmarks')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'success'
    assert len(data['methods']) == 6
    assert data['vgg16_report']['overall_accuracy'] == 89.04


def test_cv_features_endpoint_multipart_and_base64(client, sample_jpeg_bytes):
    res = client.post(
        '/api/cv-features',
        data={'file': (io.BytesIO(sample_jpeg_bytes), 'sample.jpg')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body['status'] == 'success'
    assert body['total_features'] == 377
    assert len(body['stages']) == 4

    b64 = base64.b64encode(sample_jpeg_bytes).decode('utf-8')
    res_json = client.post('/api/cv-features', json={'image': f'data:image/jpeg;base64,{b64}'})
    assert res_json.status_code == 200
    assert res_json.get_json()['total_features'] == 377


def test_predict_with_mocked_vgg16_engine(client, sample_jpeg_bytes):
    from app import engine

    fake_probs = np.array([0.02, 0.03, 0.04, 0.86, 0.03, 0.02], dtype=np.float32)  # paper
    with patch.object(type(engine), 'is_loaded', property(lambda self: True)), \
         patch.object(engine, '_run_raw_inference', return_value=fake_probs):
        res = client.post(
            '/predict',
            data={'file': (io.BytesIO(sample_jpeg_bytes), 'paper.jpg')},
            content_type='multipart/form-data',
        )
        assert res.status_code == 200
        body = res.get_json()
        assert body['status'] == 'success'
        assert body['class_name'] == 'paper'
        assert body['decision'] == 'confident'
        assert body['confidence'] == 86.0
        assert len(body['top_k']) == 3
        assert body['target_bin'] == 'paper'
        assert body['preprocess_mode'] == 'vgg16_caffe'


def test_predict_returns_503_when_model_weights_not_present(client, sample_jpeg_bytes):
    from app import engine

    with patch.object(type(engine), 'is_loaded', property(lambda self: False)), \
         patch.object(engine, 'load_model', return_value=False):
        res = client.post(
            '/predict',
            data={'file': (io.BytesIO(sample_jpeg_bytes), 'sample.jpg')},
            content_type='multipart/form-data',
        )
        assert res.status_code == 503
        body = res.get_json()
        assert body['status'] == 'error'
        assert body['code'] == 'MODEL_NOT_LOADED'


def test_predict_empty_and_corrupt_400(client):
    res_empty = client.post('/predict', data={})
    assert res_empty.status_code == 400

    res_bad_b64 = client.post('/predict', json={'image': '!!!invalid-base64!!!'})
    assert res_bad_b64.status_code == 400
    assert 'binascii' not in res_bad_b64.get_json()['message']


def test_index_renders_vision_and_cvdl_lab(client):
    res = client.get('/')
    assert res.status_code == 200
    assert b'EcoSort' in res.data
    assert b'vision-module.js' in res.data
    assert b'cv-dl-lab.js' in res.data
    assert b'manual-waste-selector' in res.data


def test_security_headers(client):
    res = client.get('/health')
    assert res.headers.get('X-Content-Type-Options') == 'nosniff'
    assert res.headers.get('X-Frame-Options') == 'SAMEORIGIN'
    assert res.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'
    assert res.headers.get('Permissions-Policy') == 'camera=(self), geolocation=(), microphone=()'


def test_robots_and_sitemap(client):
    res_robots = client.get('/robots.txt')
    assert res_robots.status_code == 200
    assert b'User-agent' in res_robots.data

    res_sitemap = client.get('/sitemap.xml')
    assert res_sitemap.status_code == 200
    assert b'urlset' in res_sitemap.data
