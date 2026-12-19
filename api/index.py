# -*- coding: utf-8 -*-
"""
EcoSort - Vercel Serverless Function API Entrypoint
Supports VGG16 LiteRT/TFLite serverless inference (or external backend proxy)
plus pure-NumPy 377-feature Classical CV inspection and benchmark reporting.
"""
import base64
import json
import logging
import os
import sys
import traceback
from pathlib import Path

STARTUP_ERROR = None

try:
    from flask import Flask, jsonify, request
    from flask_cors import CORS

    API_DIR = Path(__file__).resolve().parent
    ROOT_DIR = API_DIR.parent

    for p in [str(API_DIR), str(ROOT_DIR)]:
        if p not in sys.path:
            sys.path.insert(0, p)

    from ecosort.config import Config
    from ecosort.cv_features import extract_combined_cv_features, load_benchmarks_summary
    from ecosort.inference import VGG16ModelEngine
    from ecosort.knowledge import WASTE_KNOWLEDGE_BASE
    from ecosort.preprocess import InvalidImageError
    from ecosort.rate_limiter import RateLimiter, get_client_ip

    logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
    logger = logging.getLogger('EcoSortVercelAPI')

    flask_app = Flask(__name__)
    flask_app.url_map.strict_slashes = False
    flask_app.config['MAX_CONTENT_LENGTH'] = Config.MAX_CONTENT_LENGTH
    CORS(flask_app)

    class VercelPathFixer:
        """WSGI middleware to restore original request path when Vercel rewrites requests."""
        ROUTE_MAP = {
            'predict': '/predict',
            'health': '/health',
            'cv-features': '/api/cv-features',
            'benchmarks': '/api/benchmarks',
        }

        def __init__(self, wsgi_app):
            self.wsgi_app = wsgi_app

        def __call__(self, environ, start_response):
            from urllib.parse import parse_qs

            qs = parse_qs(environ.get('QUERY_STRING', ''))
            route_hint = (qs.get('route') or [None])[0]
            if route_hint in self.ROUTE_MAP:
                environ['PATH_INFO'] = self.ROUTE_MAP[route_hint]
                return self.wsgi_app(environ, start_response)

            matched_path = (
                environ.get('HTTP_X_VERCEL_MATCHED_PATH') or
                environ.get('HTTP_X_MATCHED_PATH')
            )
            if matched_path:
                clean_path = matched_path.split('?')[0]
                environ['PATH_INFO'] = clean_path
            return self.wsgi_app(environ, start_response)

    flask_app.wsgi_app = VercelPathFixer(flask_app.wsgi_app)
    rate_limiter = RateLimiter(max_requests=30, window_seconds=60)

    # Prefer lightweight LiteRT/TFLite engine in serverless environment
    engine = VGG16ModelEngine(prefer_tflite=True)

    @flask_app.errorhandler(413)
    def request_entity_too_large(error):
        return jsonify({
            'status': 'error',
            'code': 413,
            'message': 'حجم الملف المرفوع يتجاوز الحد الأقصى المسموح به (4 ميجابايت).'
        }), 413

    @flask_app.after_request
    def set_security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'camera=(self), geolocation=(), microphone=()'
        return response

    def _extract_image_bytes(req):
        if 'file' in req.files:
            f = req.files['file']
            if f.filename != '':
                return f.read(), None
            return None, ('لم يتم تحديد أي ملف للرفع.', 400)
        if 'image' in req.files:
            f = req.files['image']
            if f.filename != '':
                return f.read(), None
            return None, ('لم يتم تحديد أي ملف للرفع.', 400)
        if req.is_json and req.json and 'image' in req.json:
            data_uri = req.json['image']
            if not isinstance(data_uri, str):
                return None, ('تنسيق الصورة غير صالح.', 400)
            if ',' in data_uri:
                data_uri = data_uri.split(',', 1)[1]
            try:
                return base64.b64decode(data_uri, validate=True), None
            except Exception:
                return None, ('بيانات Base64 غير صالحة. يرجى إرسال تنسيق تشفير صالح.', 400)
        return None, ('لم يتم توفير صورة. يرجى إرسال الصورة عبر multipart form-data أو Base64.', 400)

    @flask_app.route('/', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/index', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/index.py', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/health', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/health', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/index/health', methods=['GET', 'HEAD', 'OPTIONS'])
    @flask_app.route('/api/index.py/health', methods=['GET', 'HEAD', 'OPTIONS'])
    def health():
        if request.method == 'OPTIONS':
            return ('', 204)
        backend_url = os.environ.get('ECOSORT_BACKEND_URL') or os.environ.get('BACKEND_URL')
        model_loaded = engine.is_loaded
        return jsonify({
            'status': 'healthy',
            'service': 'EcoSort Vercel Serverless API (VGG16 + CV 377)',
            'model_name': 'EcoSort_VGG16',
            'model_loaded': model_loaded,
            'runtime': engine.runtime,
            'cv_features_available': True,
            'classes': Config.CLASS_NAMES,
            'knowledge_base_ready': len(WASTE_KNOWLEDGE_BASE) > 0,
            'backend_proxy_configured': bool(backend_url),
        })

    @flask_app.route('/api/benchmarks', methods=['GET', 'OPTIONS'])
    @flask_app.route('/benchmarks', methods=['GET', 'OPTIONS'])
    def benchmarks():
        if request.method == 'OPTIONS':
            return ('', 204)
        return jsonify({
            'status': 'success',
            'model_loaded': engine.is_loaded,
            **load_benchmarks_summary(),
        })

    @flask_app.route('/api/cv-features', methods=['POST', 'OPTIONS'])
    @flask_app.route('/cv-features', methods=['POST', 'OPTIONS'])
    def cv_features():
        if request.method == 'OPTIONS':
            return ('', 204)
        client_ip = get_client_ip(request)
        allowed, retry_after = rate_limiter.is_allowed(client_ip)
        if not allowed:
            return jsonify({
                'status': 'error',
                'message': 'تم تجاوز معدل الطلبات المسموح به. يرجى الانتظار قليلاً ثم إعادة المحاولة.'
            }), 429, {'Retry-After': str(retry_after)}

        image_bytes, err = _extract_image_bytes(request)
        if err or not image_bytes:
            msg, code = err or ('لم يتم توفير صورة.', 400)
            return jsonify({'status': 'error', 'message': msg}), code

        try:
            return jsonify(extract_combined_cv_features(image_bytes))
        except InvalidImageError as e:
            return jsonify({'status': 'error', 'message': str(e) or 'الملف المرفوع ليس ملف صورة صالح.'}), 400
        except Exception as e:
            logger.error(f"CV feature extraction failed: {e}", exc_info=True)
            return jsonify({'status': 'error', 'message': 'تعذّر استخراج ميزات الرؤية الحاسوبية من هذه الصورة.'}), 500

    @flask_app.route('/predict', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/predict', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/index/predict', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/index.py/predict', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/index', methods=['POST', 'OPTIONS'])
    @flask_app.route('/api/index.py', methods=['POST', 'OPTIONS'])
    @flask_app.route('/', methods=['POST', 'OPTIONS'])
    def predict():
        if request.method == 'OPTIONS':
            return ('', 204)
        client_ip = get_client_ip(request)
        allowed, retry_after = rate_limiter.is_allowed(client_ip)
        if not allowed:
            return jsonify({
                'status': 'error',
                'message': 'تم تجاوز معدل الطلبات المسموح به. يرجى الانتظار قليلاً ثم إعادة المحاولة.'
            }), 429, {'Retry-After': str(retry_after)}

        image_bytes, err = _extract_image_bytes(request)
        if err or not image_bytes:
            msg, code = err or ('لم يتم توفير صورة.', 400)
            return jsonify({'status': 'error', 'message': msg}), code

        backend_url = os.environ.get('ECOSORT_BACKEND_URL') or os.environ.get('BACKEND_URL')
        if backend_url:
            try:
                import requests
                resp = requests.post(
                    backend_url.rstrip('/') + '/predict',
                    files={'file': ('waste.jpg', image_bytes, 'image/jpeg')},
                    timeout=25
                )
                return jsonify(resp.json()), resp.status_code
            except Exception as e:
                logger.warning(f"External backend proxy failed: {e}")

        if not engine.is_loaded:
            return jsonify({
                'status': 'error',
                'code': 'MODEL_NOT_LOADED',
                'message': 'ملف أوزان موديل VGG16 غير محمّل حالياً على الخادم. يرجى إضافة ecosort_vgg16.tflite أو تهيئة ECOSORT_BACKEND_URL.'
            }), 503

        try:
            response_data = engine.predict(image_bytes)
            return jsonify(response_data)
        except InvalidImageError as e:
            return jsonify({'status': 'error', 'message': str(e) or 'الملف المرفوع ليس ملف صورة صالح.'}), 400
        except Exception as e:
            logger.error(f"Prediction failed: {e}", exc_info=True)
            return jsonify({'status': 'error', 'message': 'حدث خطأ داخلي أثناء معالجة الصورة. يرجى المحاولة لاحقاً.'}), 500

except Exception:
    STARTUP_ERROR = traceback.format_exc()


if STARTUP_ERROR:
    print("EcoSort startup error:\n" + STARTUP_ERROR, file=sys.stderr)

    def error_app(environ, start_response):
        body = json.dumps({
            'status': 'error',
            'message': 'Service temporarily unavailable'
        }).encode('utf-8')
        start_response('500 Internal Server Error', [
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Length', str(len(body)))
        ])
        return [body]

    _entrypoint = error_app
else:
    _entrypoint = flask_app

# IMPORTANT: Vercel's zero-config detection only recognises a Python function when
# `app` (or `handler`) is assigned at MODULE LEVEL (column 0).
app = _entrypoint
handler = _entrypoint

if __name__ == '__main__':
    if not STARTUP_ERROR:
        flask_app.run(port=5000)
    else:
        print("STARTUP ERROR:", STARTUP_ERROR)
