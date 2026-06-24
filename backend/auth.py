from flask import Blueprint, request, jsonify
from flask_login import login_user, logout_user, current_user
from backend.models import User
from backend.logger import get_logger
import re
import jwt
import os
from datetime import datetime, timezone, timedelta
from functools import wraps

logger = get_logger('auth')

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

# JWT configuration
JWT_SECRET = os.getenv('JWT_SECRET', os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production'))
JWT_ALGORITHM = 'HS256'
JWT_EXPIRY_HOURS = int(os.getenv('JWT_EXPIRY_HOURS', '24'))


def generate_jwt_token(user_id: str, username: str) -> str:
    """Generate a JWT token for API authentication."""
    payload = {
        'user_id': user_id,
        'username': username,
        'iat': datetime.now(timezone.utc),
        'exp': datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRY_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_jwt_token(token: str) -> dict:
    """Decode and validate a JWT token."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def jwt_required(f):
    """Decorator for JWT-protected API endpoints."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        # Check Authorization header
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            token = auth_header[7:]
        
        # Also check query parameter (for backward compat)
        if not token:
            token = request.args.get('token')
        
        if not token:
            return jsonify({'error': 'Authentication token required'}), 401
        
        payload = decode_jwt_token(token)
        if payload is None:
            return jsonify({'error': 'Invalid or expired token'}), 401
        
        # Attach user info to request
        request.jwt_user = payload
        return f(*args, **kwargs)
    return decorated


def validate_email(email):
    """Validate email format"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def validate_password(password):
    """Validate password strength"""
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter"
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one digit"
    return True, ""


@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user"""
    try:
        data = request.get_json(silent=True)
        
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
        
        username = data.get('username', '').strip()
        email = data.get('email', '').strip()
        password = data.get('password', '')
        confirm_password = data.get('confirm_password', '')
        
        # Validation
        if not username or len(username) < 3:
            return jsonify({'error': 'Username must be at least 3 characters'}), 400
        
        if not email or not validate_email(email):
            return jsonify({'error': 'Invalid email format'}), 400
        
        if not password:
            return jsonify({'error': 'Password is required'}), 400
        
        if password != confirm_password:
            return jsonify({'error': 'Passwords do not match'}), 400
        
        valid, message = validate_password(password)
        if not valid:
            return jsonify({'error': message}), 400
        
        # Check if user already exists
        if User.objects(username=username).first():
            return jsonify({'error': 'Username already exists'}), 409
        
        if User.objects(email=email).first():
            return jsonify({'error': 'Email already registered'}), 409
        
        # Create new user
        user = User(username=username, email=email)
        user.set_password(password)
        user.save()
        
        logger.info(f"New user registered: {username}")
        
        return jsonify({
            'message': 'Registration successful',
            'user_id': user.id,
            'username': user.username
        }), 201
    
    except Exception as e:
        logger.error(f"Registration error: {e}")
        return jsonify({'error': 'Registration failed'}), 500


@auth_bp.route('/login', methods=['POST'])
def login():
    """Login user (session + optional JWT token)"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
        
        username_or_email = data.get('username', '').strip()
        password = data.get('password', '')
        
        if not username_or_email or not password:
            return jsonify({'error': 'Username/Email and password required'}), 400
        
        # Find user by username or email
        user = User.objects(
            __raw__={'$or': [{'username': username_or_email}, {'email': username_or_email}]}
        ).first()
        
        if not user or not user.check_password(password):
            return jsonify({'error': 'Invalid username or password'}), 401
        
        if not user.is_active:
            return jsonify({'error': 'Account is disabled'}), 403
        
        login_user(user, remember=data.get('remember', False))
        
        # Generate JWT token for API access
        token = generate_jwt_token(user.id, user.username)
        
        logger.info(f"User logged in: {user.username}")
        
        return jsonify({
            'message': 'Login successful',
            'user_id': user.id,
            'username': user.username,
            'email': user.email,
            'token': token
        }), 200
    
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({'error': 'Login failed'}), 500


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """Logout user"""
    try:
        logout_user()
        return jsonify({'message': 'Logout successful'}), 200
    except Exception as e:
        logger.error(f"Logout error: {e}")
        return jsonify({'error': 'Logout failed'}), 500


@auth_bp.route('/me', methods=['GET'])
def get_current_user():
    """Get current user info (session or JWT)"""
    # Check session auth first
    if current_user.is_authenticated:
        return jsonify({
            'user_id': current_user.id,
            'username': current_user.username,
            'email': current_user.email,
            'created_at': current_user.created_at.isoformat()
        }), 200
    
    # Fallback to JWT
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        payload = decode_jwt_token(auth_header[7:])
        if payload:
            user = User.objects(id=payload['user_id']).first()
            if user:
                return jsonify({
                    'user_id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'created_at': user.created_at.isoformat()
                }), 200
    
    return jsonify({'error': 'Not authenticated'}), 401


@auth_bp.route('/token/refresh', methods=['POST'])
def refresh_token():
    """Refresh a JWT token"""
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Token required'}), 401
    
    payload = decode_jwt_token(auth_header[7:])
    if payload is None:
        return jsonify({'error': 'Invalid or expired token'}), 401
    
    new_token = generate_jwt_token(payload['user_id'], payload['username'])
    return jsonify({'token': new_token}), 200


@auth_bp.route('/change-password', methods=['POST'])
def change_password():
    """Change user password"""
    if not current_user.is_authenticated:
        return jsonify({'error': 'Authentication required'}), 401
    
    try:
        data = request.get_json()
        
        old_password = data.get('old_password', '')
        new_password = data.get('new_password', '')
        confirm_password = data.get('confirm_password', '')
        
        if not current_user.check_password(old_password):
            return jsonify({'error': 'Current password is incorrect'}), 401
        
        if new_password != confirm_password:
            return jsonify({'error': 'New passwords do not match'}), 400
        
        valid, message = validate_password(new_password)
        if not valid:
            return jsonify({'error': message}), 400
        
        current_user.set_password(new_password)
        current_user.save()
        
        logger.info(f"Password changed for user: {current_user.username}")
        
        return jsonify({'message': 'Password changed successfully'}), 200
    
    except Exception as e:
        logger.error(f"Password change error: {e}")
        return jsonify({'error': 'Failed to change password'}), 500
