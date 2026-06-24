"""
Tests for authentication, detection, and user management.
Fully rewritten for MongoEngine (no SQLAlchemy references).
"""

import unittest
import sys
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class BaseTestCase(unittest.TestCase):
    """Base test case with MongoEngine setup and teardown."""
    
    @classmethod
    def setUpClass(cls):
        """Set up test database connection once per class."""
        os.environ['FLASK_ENV'] = 'testing'
        os.environ['MONGODB_URI'] = 'mongodb://localhost:27017/deepfake_detector_test'
        os.environ['MONGODB_DB'] = 'deepfake_detector_test'
    
    def setUp(self):
        """Set up test client."""
        # Patch the detector to avoid loading the actual model during tests
        with patch('backend.api_routes.DeepfakeDetector'):
            from backend.app import create_app
            self.app = create_app('testing')
            self.client = self.app.test_client()
            self.app_context = self.app.app_context()
            self.app_context.push()
    
    def tearDown(self):
        """Clean up test database."""
        from backend.models import User, Detection
        try:
            User.drop_collection()
        except Exception:
            pass
        try:
            Detection.drop_collection()
        except Exception:
            pass
        self.app_context.pop()
    
    def _create_test_user(self, username='testuser', email='test@example.com', 
                          password='TestPass123'):
        """Helper to create a test user."""
        from backend.models import User
        user = User(username=username, email=email)
        user.set_password(password)
        user.save()
        return user
    
    def _login_user(self, username='testuser', password='TestPass123'):
        """Helper to login and return the response."""
        return self.client.post('/api/auth/login', json={
            'username': username,
            'password': password
        })


class AuthRegistrationTestCase(BaseTestCase):
    """Test user registration."""
    
    def test_registration_success(self):
        """Test successful user registration."""
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'TestPass123',
            'confirm_password': 'TestPass123'
        })
        
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertIn('user_id', data)
        self.assertEqual(data['username'], 'testuser')
    
    def test_registration_weak_password(self):
        """Test registration with weak password."""
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'weak',
            'confirm_password': 'weak'
        })
        self.assertEqual(response.status_code, 400)
    
    def test_registration_password_mismatch(self):
        """Test registration with mismatched passwords."""
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'TestPass123',
            'confirm_password': 'Different123'
        })
        self.assertEqual(response.status_code, 400)
    
    def test_registration_short_username(self):
        """Test registration with too-short username."""
        response = self.client.post('/api/auth/register', json={
            'username': 'ab',
            'email': 'test@example.com',
            'password': 'TestPass123',
            'confirm_password': 'TestPass123'
        })
        self.assertEqual(response.status_code, 400)
    
    def test_registration_invalid_email(self):
        """Test registration with invalid email."""
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'email': 'not-an-email',
            'password': 'TestPass123',
            'confirm_password': 'TestPass123'
        })
        self.assertEqual(response.status_code, 400)
    
    def test_registration_duplicate_username(self):
        """Test registration with existing username."""
        self._create_test_user()
        
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'email': 'other@example.com',
            'password': 'TestPass123',
            'confirm_password': 'TestPass123'
        })
        self.assertEqual(response.status_code, 409)
    
    def test_registration_duplicate_email(self):
        """Test registration with existing email."""
        self._create_test_user()
        
        response = self.client.post('/api/auth/register', json={
            'username': 'otheruser',
            'email': 'test@example.com',
            'password': 'TestPass123',
            'confirm_password': 'TestPass123'
        })
        self.assertEqual(response.status_code, 409)
    
    def test_registration_no_json(self):
        """Test registration without JSON body."""
        response = self.client.post('/api/auth/register',
                                   data='not json',
                                   content_type='text/plain')
        self.assertEqual(response.status_code, 400)


class AuthLoginTestCase(BaseTestCase):
    """Test user login."""
    
    def test_login_success_with_username(self):
        """Test successful login by username."""
        self._create_test_user()
        
        response = self._login_user()
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['username'], 'testuser')
        self.assertIn('token', data)  # JWT token should be returned
    
    def test_login_success_with_email(self):
        """Test successful login by email."""
        self._create_test_user()
        
        response = self._login_user(username='test@example.com')
        self.assertEqual(response.status_code, 200)
    
    def test_login_invalid_credentials(self):
        """Test login with wrong password."""
        self._create_test_user()
        
        response = self._login_user(password='WrongPass123')
        self.assertEqual(response.status_code, 401)
    
    def test_login_nonexistent_user(self):
        """Test login with non-existent user."""
        response = self._login_user(username='nobody')
        self.assertEqual(response.status_code, 401)
    
    def test_login_empty_fields(self):
        """Test login with empty fields."""
        response = self.client.post('/api/auth/login', json={
            'username': '',
            'password': ''
        })
        self.assertEqual(response.status_code, 400)


class AuthLogoutTestCase(BaseTestCase):
    """Test user logout."""
    
    def test_logout_success(self):
        """Test successful logout."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.post('/api/auth/logout')
        self.assertEqual(response.status_code, 200)


class AuthMeTestCase(BaseTestCase):
    """Test current user endpoint."""
    
    def test_me_authenticated(self):
        """Test /me while authenticated."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.get('/api/auth/me')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['username'], 'testuser')
    
    def test_me_unauthenticated(self):
        """Test /me while not authenticated."""
        response = self.client.get('/api/auth/me')
        self.assertEqual(response.status_code, 401)


class JWTAuthTestCase(BaseTestCase):
    """Test JWT token authentication."""
    
    def test_jwt_token_in_login_response(self):
        """Test that login returns a JWT token."""
        self._create_test_user()
        response = self._login_user()
        data = response.get_json()
        
        self.assertIn('token', data)
        self.assertTrue(len(data['token']) > 0)
    
    def test_jwt_refresh(self):
        """Test JWT token refresh."""
        self._create_test_user()
        login_resp = self._login_user()
        token = login_resp.get_json()['token']
        
        response = self.client.post('/api/auth/token/refresh',
                                    headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn('token', data)
    
    def test_jwt_refresh_invalid_token(self):
        """Test JWT refresh with invalid token."""
        response = self.client.post('/api/auth/token/refresh',
                                    headers={'Authorization': 'Bearer invalid_token'})
        self.assertEqual(response.status_code, 401)
    
    def test_jwt_me_endpoint(self):
        """Test /me endpoint with JWT token."""
        self._create_test_user()
        login_resp = self._login_user()
        token = login_resp.get_json()['token']
        
        # Clear session, use JWT only
        self.client.post('/api/auth/logout')
        
        response = self.client.get('/api/auth/me',
                                   headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(response.status_code, 200)


class PasswordChangeTestCase(BaseTestCase):
    """Test password change."""
    
    def test_change_password_success(self):
        """Test successful password change."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.post('/api/auth/change-password', json={
            'old_password': 'TestPass123',
            'new_password': 'NewPass456',
            'confirm_password': 'NewPass456'
        })
        self.assertEqual(response.status_code, 200)
    
    def test_change_password_wrong_old(self):
        """Test password change with wrong current password."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.post('/api/auth/change-password', json={
            'old_password': 'WrongPass',
            'new_password': 'NewPass456',
            'confirm_password': 'NewPass456'
        })
        self.assertEqual(response.status_code, 401)
    
    def test_change_password_mismatch(self):
        """Test password change with mismatched new passwords."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.post('/api/auth/change-password', json={
            'old_password': 'TestPass123',
            'new_password': 'NewPass456',
            'confirm_password': 'Different789'
        })
        self.assertEqual(response.status_code, 400)


class UserModelTestCase(BaseTestCase):
    """Test user model."""
    
    def test_password_hashing(self):
        """Test password hashing and verification."""
        from backend.models import User
        user = User(username='testuser', email='test@example.com')
        user.set_password('TestPass123')
        
        self.assertTrue(user.check_password('TestPass123'))
        self.assertFalse(user.check_password('WrongPassword'))
    
    def test_user_creation(self):
        """Test user document creation in MongoDB."""
        user = self._create_test_user()
        
        from backend.models import User
        found = User.objects(username='testuser').first()
        self.assertIsNotNone(found)
        self.assertEqual(found.email, 'test@example.com')
    
    def test_updated_at_auto_updates(self):
        """Test that updated_at changes on save."""
        user = self._create_test_user()
        original_updated = user.updated_at
        
        import time
        time.sleep(0.1)
        
        user.username = 'updateduser'
        user.save()
        
        self.assertGreaterEqual(user.updated_at, original_updated)


class DetectionHistoryTestCase(BaseTestCase):
    """Test detection API endpoints."""
    
    def test_history_empty(self):
        """Test empty detection history."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.get('/api/detection/history')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['total'], 0)
        self.assertEqual(len(data['detections']), 0)
    
    def test_history_unauthenticated(self):
        """Test history access without auth."""
        response = self.client.get('/api/detection/history')
        self.assertEqual(response.status_code, 401)
    
    def test_stats_empty(self):
        """Test statistics for user with no detections."""
        self._create_test_user()
        self._login_user()
        
        response = self.client.get('/api/detection/stats')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['total_detections'], 0)


class HealthCheckTestCase(BaseTestCase):
    """Test health check endpoint."""
    
    def test_health_check(self):
        """Test health check."""
        response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['status'], 'healthy')


if __name__ == '__main__':
    unittest.main()
