# Utility functions for the application

import os
from datetime import datetime, timezone
from backend.logger import get_logger

logger = get_logger('utils')


def get_file_size_mb(filepath):
    """Get file size in MB"""
    if os.path.exists(filepath):
        return os.path.getsize(filepath) / (1024 * 1024)
    return 0


def delete_old_uploads(upload_folder, days=7):
    """Delete uploads older than specified days"""
    import time
    cutoff_time = time.time() - (days * 24 * 60 * 60)
    deleted_count = 0
    
    for filename in os.listdir(upload_folder):
        filepath = os.path.join(upload_folder, filename)
        if os.path.isfile(filepath) and not filename.startswith('.'):
            if os.path.getctime(filepath) < cutoff_time:
                try:
                    os.remove(filepath)
                    deleted_count += 1
                    logger.info(f"Deleted old upload: {filename}")
                except Exception as e:
                    logger.error(f"Error deleting {filename}: {e}")
    
    logger.info(f"Cleanup complete: {deleted_count} files removed")
    return deleted_count


def format_size(size_bytes):
    """Format bytes to human readable size"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} TB"


def time_ago(dt):
    """Convert datetime to 'time ago' format"""
    now = datetime.now(timezone.utc)
    diff = now - dt
    
    if diff.days > 365:
        return f"{diff.days // 365} years ago"
    elif diff.days > 30:
        return f"{diff.days // 30} months ago"
    elif diff.days > 0:
        return f"{diff.days} days ago"
    elif diff.seconds > 3600:
        return f"{diff.seconds // 3600} hours ago"
    elif diff.seconds > 60:
        return f"{diff.seconds // 60} minutes ago"
    else:
        return "just now"


def validate_image_file(filepath):
    """Validate if file is a proper image by checking magic bytes"""
    try:
        from PIL import Image
        image = Image.open(filepath)
        image.verify()
        return True
    except Exception as e:
        logger.warning(f"Image validation failed for {filepath}: {e}")
        return False


def get_image_info(filepath):
    """Get image information"""
    try:
        from PIL import Image
        image = Image.open(filepath)
        return {
            'format': image.format,
            'size': image.size,
            'mode': image.mode,
            'width': image.width,
            'height': image.height
        }
    except Exception as e:
        logger.error(f"Error getting image info: {e}")
        return None
