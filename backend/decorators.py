from functools import wraps
from flask import request, jsonify
from flask_login import current_user
from backend.logger import get_logger

logger = get_logger('decorators')


def login_required(f):
    """Custom login required decorator that supports both session and JWT auth."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check session auth
        if current_user.is_authenticated:
            return f(*args, **kwargs)
        
        # Check JWT auth
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            from backend.auth import decode_jwt_token
            from backend.models import User
            
            payload = decode_jwt_token(auth_header[7:])
            if payload:
                user = User.objects(id=payload['user_id']).first()
                if user and user.is_active:
                    # Attach user to request context for downstream use
                    request.jwt_user_obj = user
                    return f(*args, **kwargs)
        
        return jsonify({'error': 'Authentication required'}), 401
    return decorated_function


def validate_file_upload(allowed_extensions=None, max_size_mb=16):
    """Decorator to validate file uploads with MIME type checking."""
    if allowed_extensions is None:
        allowed_extensions = {'jpg', 'jpeg', 'png', 'bmp', 'gif'}
    
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'file' not in request.files:
                return jsonify({'error': 'No file part in request'}), 400
            
            file = request.files['file']
            
            if file.filename == '':
                return jsonify({'error': 'No file selected'}), 400
            
            # Check file extension
            if '.' not in file.filename or \
               file.filename.rsplit('.', 1)[1].lower() not in allowed_extensions:
                return jsonify({
                    'error': f'Only {", ".join(sorted(allowed_extensions))} files are allowed'
                }), 400
            
            # Check MIME type
            allowed_mimes = {
                'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                'png': 'image/png', 'gif': 'image/gif',
                'bmp': 'image/bmp'
            }
            if file.content_type not in allowed_mimes.values():
                logger.warning(f"Rejected file with MIME type: {file.content_type}")
                return jsonify({'error': 'Invalid file type'}), 400
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def handle_exceptions(f):
    """Decorator to handle exceptions — returns safe error messages."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            logger.error(f"Unhandled exception in {f.__name__}: {e}", exc_info=True)
            return jsonify({'error': 'Internal server error'}), 500
    return decorated_function
