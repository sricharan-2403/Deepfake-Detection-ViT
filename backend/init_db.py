# MongoDB initialization script

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from models import User
from backend.logger import get_logger

logger = get_logger('init_db')


def init_db():
    """Initialize MongoDB with sample data"""
    app = create_app()
    
    with app.app_context():
        logger.info("MongoDB connection initialized")
        
        # Create sample user (optional)
        existing_user = User.objects(username='demo').first()
        if not existing_user:
            demo_user = User(
                username='demo',
                email='demo@example.com'
            )
            demo_user.set_password(os.getenv('DEMO_PASSWORD', 'ChangeMe@12345'))
            demo_user.save()
            logger.info("Demo user created: username=demo (change password via env DEMO_PASSWORD)")
        else:
            logger.info("Demo user already exists")


if __name__ == '__main__':
    init_db()
