# -*- coding: utf-8 -*-
"""
EcoSort - Smart Waste Sorting & Route Retrieval System (Kafrelsheikh University)
Backend Flask Application Server (VGG16 Transfer Learning + 377-Feature Classical CV)
"""
import base64
import logging
import os
from flask import Flask, jsonify, render_template, request, send_from_directory
from flask_cors import CORS

from ecosort.config import Config
from ecosort.cv_features import extract_combined_cv_features, load_benchmarks_summary
from ecosort.inference import VGG16ModelEngine
from ecosort.knowledge import WASTE_KNOWLEDGE_BASE
from ecosort.preprocess import InvalidImageError
from ecosort.rate_limiter import RateLimiter, get_client_ip

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('EcoSortApp')

# Initialize Flask application
app = Flask(__name__, static_folder='static', template_folder='templates')
app.config['MAX_CONTENT_LENGTH'] = Config.MAX_CONTENT_LENGTH
app.config['TEMPLATES_AUTO_RELOAD'] = True

# Basic rate limiter: 30 requests per minute per IP
rate_limiter = RateLimiter(max_requests=30, window_seconds=60)

# Configure CORS
if Config.CORS_ORIGINS == '*':
    CORS(app)
else:
    origins = [orig.strip() for orig in Config.CORS_ORIGINS.split(',')]
    CORS(app, origins=origins)


# Security Headers Middleware
@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'camera=(self), geolocation=(), microphone=()'
    return response


# Initialize VGG16 transfer learning engine singleton (loads cleanly if weights file is present)
engine = VGG16ModelEngine.get_instance(prefer_tflite=False)


# ---------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------

@app.errorhandler(400)
def bad_request(error):
    msg = getattr(error, 'description', None) or 'طلب غير صالح.'
    return jsonify({
        'status': 'error',
        'code': 400,
        'message': str(msg)
    }), 400


@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({
        'status': 'error',
        'code': 413,
        'message': 'حجم الملف المرفوع يتجاوز الحد الأقصى المسموح به (4 ميجابايت).'
    }), 413


@app.errorhandler(500)
def internal_server_error(error):
    logger.error(f"Internal server error: {error}", exc_info=True)
    return jsonify({
        'status': 'error',
        'code': 500,
        'message': 'حدث خطأ غير متوقع في الخادم. يرجى المحاولة مرة أخرى.'
    }), 500


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def _extract_image_bytes(req):
    """Extract raw image bytes from multipart ('file'/'image') or JSON Base64 ('image')."""
    if 'file' in req.files:
        file = req.files['file']
        if file.filename == '':
            return None, ('لم يتم تحديد أي ملف للرفع.', 400)
        return file.read(), None
    if 'image' in req.files:
        file = req.files['image']
        if file.filename == '':
            return None, ('لم يتم تحديد أي ملف للرفع.', 400)
        return file.read(), None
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


# ---------------------------------------------------------
# Routes
# ---------------------------------------------------------

@app.route('/')
def index():
    """Render the main EcoSort single-page interface."""
    return render_template('index.html')


@app.route('/robots.txt')
def robots():
    """Serve robots.txt for search crawlers."""
    return send_from_directory(app.static_folder, 'robots.txt')


@app.route('/sitemap.xml')
def sitemap():
    """Serve sitemap.xml for search engine indexing."""
    return send_from_directory(app.static_folder, 'sitemap.xml', mimetype='application/xml')


@app.route('/health', methods=['GET'])
def health():
    """Health check and model status diagnostics endpoint."""
    return jsonify({
        'status': 'healthy',
        'service': 'EcoSort AI Backend (VGG16 + CV 377)',
        'model_name': 'EcoSort_VGG16',
        'model_loaded': engine.is_loaded,
        'runtime': engine.runtime,
        'cv_features_available': True,
        'classes': Config.CLASS_NAMES,
        'knowledge_base_ready': len(WASTE_KNOWLEDGE_BASE) > 0,
        'config': {
            'input_size': list(Config.INPUT_SIZE),
            'preprocess_mode': Config.PREPROCESS_MODE,
            'conf_high': Config.CONF_HIGH,
            'conf_low': Config.CONF_LOW,
            'margin_min': Config.MARGIN_MIN,
            'tta_enabled': Config.TTA_ENABLED,
        },
    })


@app.route('/api/benchmarks', methods=['GET'])
def benchmarks():
    """Return empirical CV (377 features) vs Small CNN vs VGG16 benchmark results."""
    return jsonify({
        'status': 'success',
        'model_loaded': engine.is_loaded,
        **load_benchmarks_summary(),
    })


@app.route('/predict', methods=['POST'])
def predict():
    """
    Main VGG16 waste classification endpoint.
    Receives image via multipart/form-data ('file' or 'image') or JSON Base64 ('image').
    """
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
        response_data = engine.predict(image_bytes)
        logger.info(
            f"VGG16 Prediction: {response_data['class_name']} ({response_data['confidence']}%) "
            f"- Decision: {response_data['decision']} in {response_data['inference_time_ms']}ms"
        )
        return jsonify(response_data)
    except InvalidImageError as e:
        return jsonify({'status': 'error', 'message': str(e) or 'الملف المرفوع ليس ملف صورة صالح.'}), 400
    except RuntimeError as e:
        logger.warning(f"Inference runtime unavailable: {e}")
        return jsonify({
            'status': 'error',
            'code': 'MODEL_NOT_LOADED',
            'message': 'ملف أوزان موديل VGG16 غير محمّل حالياً على الخادم. يرجى إضافة ecosort_vgg16.keras أو اختيار الخامة يدوياً.'
        }), 503
    except Exception as e:
        logger.error(f"Prediction failed: {e}", exc_info=True)
        return jsonify({'status': 'error', 'message': 'حدث خطأ داخلي أثناء معالجة الصورة. يرجى المحاولة لاحقاً.'}), 500


@app.route('/api/cv-features', methods=['POST'])
def cv_features():
    """
    Classical Computer Vision 377-Feature Extractor Endpoint.
    Extracts Shape (5) + Color Histogram (48) + HOG (324) = 377 descriptors + 4 visual stages.
    """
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
        report = extract_combined_cv_features(image_bytes)
        return jsonify(report)
    except InvalidImageError as e:
        return jsonify({'status': 'error', 'message': str(e) or 'الملف المرفوع ليس ملف صورة صالح.'}), 400
    except Exception as e:
        logger.error(f"CV feature extraction failed: {e}", exc_info=True)
        return jsonify({'status': 'error', 'message': 'تعذّر استخراج ميزات الرؤية الحاسوبية من هذه الصورة.'}), 500


@app.route('/<path:filename>')
def static_fallback(filename):
    """Fallback route to serve static assets directly if requested without /static prefix."""
    static_file = os.path.join(app.static_folder, filename)
    if os.path.isfile(static_file):
        return send_from_directory(app.static_folder, filename)
    return "Not Found", 404


if __name__ == '__main__':
    logger.info(f"Starting EcoSort server on http://{Config.HOST}:{Config.PORT}")
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False)
