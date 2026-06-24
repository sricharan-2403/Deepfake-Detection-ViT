import os
from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_login import LoginManager, current_user
from flask_cors import CORS
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from backend.config import config
from backend.logger import setup_logger, get_logger

logger = get_logger('app')

# Initialize extensions
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name=None):
    """Application factory pattern with MongoDB, security, and scheduling."""
    
    if config_name is None:
        config_name = os.getenv('FLASK_ENV', 'development')
    
    app = Flask(__name__, template_folder='../frontend/templates', static_folder='../frontend/static')
    app.config.from_object(config[config_name])
    app.config['JSON_SORT_KEYS'] = False
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

    @app.after_request
    def add_header(response):
        """Force browser to never cache responses."""
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '-1'
        return response
    
    # Initialize configuration
    config[config_name].init_app(app)
    
    # Setup structured logging
    setup_logger()
    
    # --- Security: CORS ---
    allowed_origins = os.getenv(
        'CORS_ORIGINS', 
        'http://localhost:5000,http://127.0.0.1:5000'
    ).split(',')
    CORS(app, supports_credentials=True, origins=allowed_origins)
    
    # --- Security: CSRF protection ---
    csrf.init_app(app)
    
    # Exempt API routes from CSRF (they use token auth or are session-based API calls)
    # The frontend sends JSON, not form data, so CSRF via double-submit cookie pattern
    app.config['WTF_CSRF_CHECK_DEFAULT'] = False  # Disable for JSON APIs
    
    # --- Security: Rate limiting ---
    limiter = Limiter(
        app=app,
        key_func=get_remote_address,
        default_limits=["1000 per hour"],
        storage_uri="memory://"
    )
    
    # Apply stricter limits to auth endpoints
    @limiter.limit("10 per minute")
    def auth_rate_limit():
        pass
    
    # --- MongoDB connection ---
    from mongoengine import connect
    try:
        connect(
            db=app.config['MONGODB_DB'],
            host=app.config['MONGODB_URI'],
            connect=False
        )
        logger.info(f"Connected to MongoDB: {app.config['MONGODB_DB']}")
    except Exception as e:
        logger.error(f"MongoDB connection failed: {e}")
        raise
    
    # --- Flask-Login ---
    from backend.models import User
    
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return User.objects(id=user_id).first()
        except Exception:
            return None
    
    login_manager.init_app(app)
    login_manager.login_view = 'login'
    login_manager.login_message = 'Please log in to access this page.'
    
    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Unauthorized'}), 401
        return redirect(url_for('login'))
    
    # --- Register blueprints ---
    from backend.auth import auth_bp
    from backend.api_routes import detection_bp, init_detector
    
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(detection_bp)
    
    # Apply rate limiting to auth blueprint
    limiter.limit("10 per minute")(auth_bp)
    # Rate-limit only the upload endpoint (expensive GPU inference), not reads
    # The detection_bp read endpoints (history, stats, export) use the default limit
    
    # Initialize detector
    init_detector(app)
    
    # --- Image cleanup scheduler ---
    _setup_cleanup_scheduler(app)
    
    # --- Route handlers ---
    @app.route('/')
    def index():
        """Home page"""
        return render_template('index.html', user=current_user)
    
    @app.route('/login')
    def login():
        """Login page"""
        if current_user.is_authenticated:
            return redirect(url_for('dashboard'))
        return render_template('login.html')
    
    @app.route('/register')
    def register():
        """Registration page"""
        if current_user.is_authenticated:
            return redirect(url_for('dashboard'))
        return render_template('register.html')
    
    @app.route('/dashboard')
    def dashboard():
        """Dashboard page"""
        return render_template('dashboard.html', user=current_user)
    
    @app.route('/api/health', methods=['GET'])
    def health_check():
        """Health check endpoint"""
        return jsonify({
            'status': 'healthy',
            'database': 'MongoDB',
            'version': '2.0.0'
        }), 200
    
    # --- Error handlers ---
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Resource not found'}), 404
    
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({'error': 'Bad request'}), 400
    
    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        return jsonify({'error': 'Rate limit exceeded. Please try again later.'}), 429
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal server error: {error}")
        return jsonify({'error': 'Internal server error'}), 500
    
    return app


def _setup_cleanup_scheduler(app):
    """Setup APScheduler to periodically clean up old uploads."""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from backend.utils import delete_old_uploads
        
        scheduler = BackgroundScheduler()
        upload_folder = app.config.get('UPLOAD_FOLDER', 'backend/uploads')
        cleanup_days = int(os.getenv('CLEANUP_DAYS', '7'))
        
        scheduler.add_job(
            func=delete_old_uploads,
            trigger='interval',
            hours=6,
            args=[upload_folder, cleanup_days],
            id='cleanup_uploads',
            name='Delete old uploaded images',
            replace_existing=True
        )
        scheduler.start()
        
        logger.info(f"Upload cleanup scheduler started (every 6h, delete files older than {cleanup_days}d)")
    except ImportError:
        logger.warning("APScheduler not installed. Automatic upload cleanup disabled. "
                      "Install with: pip install APScheduler")
    except Exception as e:
        logger.warning(f"Failed to start cleanup scheduler: {e}")


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, host='0.0.0.0', port=5000)
