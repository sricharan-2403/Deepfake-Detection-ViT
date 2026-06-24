from flask import Blueprint, request, jsonify, current_app
from flask_login import current_user, login_required
from backend.models import Detection, User
from backend.deepfake_detector import DeepfakeDetector
from backend.decorators import validate_file_upload, handle_exceptions
from backend.logger import get_logger
import os
import uuid
from werkzeug.utils import secure_filename

logger = get_logger('api')

detection_bp = Blueprint('detection', __name__, url_prefix='/api/detection')

# Initialize detector globally
detector = None


def init_detector(app):
    """Initialize detector with app context"""
    global detector
    detector = DeepfakeDetector(
        model_name=app.config['MODEL_NAME'],
        model_path=app.config['MODEL_PATH'],
        device=app.config['DEVICE'],
        enable_face_detection=True,
        enable_gradcam=True
    )


@detection_bp.route('/upload', methods=['POST'])
@login_required
@validate_file_upload()
@handle_exceptions
def upload_and_detect():
    """Upload image and detect deepfake (with Grad-CAM)"""
    try:
        file = request.files['file']
        
        # Generate unique filename
        unique_id = str(uuid.uuid4())
        ext = secure_filename(file.filename).rsplit('.', 1)[1].lower()
        filename = f"{unique_id}.{ext}"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        # Save uploaded file
        file.save(filepath)
        
        # Run detection with Grad-CAM
        result = detector.detect_with_gradcam(filepath)
        
        # Save to database
        detection = Detection(
            user_id=current_user.id,
            filename=filename,
            original_filename=secure_filename(file.filename),
            prediction=result['prediction'],
            confidence=result['confidence'],
            processing_time=result['processing_time']
        )
        detection.save()
        
        explanation = ""
        conf_pct = round(result['confidence'] * 100, 1)
        
        # Try to use Gemini for dynamic explanation
        gemini_api_key = os.environ.get('GEMINI_API_KEY') or current_app.config.get('GEMINI_API_KEY')
        if gemini_api_key:
            try:
                from google import genai
                client = genai.Client(api_key=gemini_api_key)
                prompt = f"You are an AI Deepfake Detection Assistant. The system has analyzed an image and classified it as '{result['prediction']}' with {conf_pct}% confidence. Write 2 simple sentences explaining this verdict to a non-technical user. Mention that they can look at the Grad-CAM heatmap to see which regions the AI focused on."
                
                gemini_response = client.models.generate_content(
                    model='gemini-2.5-flash',
                    contents=prompt
                )
                explanation = gemini_response.text.strip()
            except Exception as e:
                logger.error(f"Gemini API failed: {e}")
                gemini_api_key = None  # trigger fallback
                
        if not gemini_api_key:
            if result['prediction'] == 'DEEPFAKE':
                if result['confidence'] > 0.9:
                    explanation = f"The AI is highly confident ({conf_pct}%) this is a deepfake. The heatmap highlights strong unnatural patterns and artifacts (such as irregular blending or blurring) in specific regions."
                else:
                    explanation = f"The AI detected signs of manipulation with {conf_pct}% confidence. Check the heatmap to see which regions triggered the deepfake classification."
            else:
                if result['confidence'] > 0.9:
                    explanation = f"The AI is highly confident ({conf_pct}%) this image is authentic. The heatmap confirms no significant unnatural artifacts were found."
                else:
                    explanation = f"The image leans towards being real ({conf_pct}% confidence), though some mild noise was detected in the highlighted areas."

        response = {
            'detection_id': detection.id,
            'prediction': result['prediction'],
            'confidence': round(result['confidence'], 4),
            'fake_probability': round(result.get('fake_probability', 0), 4),
            'decision_threshold': round(result.get('decision_threshold', 0.99), 4),
            'processing_time': round(result['processing_time'], 2),
            'filename': file.filename,
            'message': f"Image classified as {result['prediction'].upper()}",
            'text_explanation': explanation
        }
        
        # Include Grad-CAM if available
        if result.get('gradcam_base64'):
            response['gradcam_image'] = result['gradcam_base64']
        
        return jsonify(response), 200
    
    except Exception as e:
        # Clean up uploaded file if detection fails
        if 'filepath' in locals() and os.path.exists(filepath):
            os.remove(filepath)
        raise


@detection_bp.route('/history', methods=['GET'])
@login_required
@handle_exceptions
def get_history():
    """Get detection history for current user"""
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    
    # Validate pagination
    if page < 1 or limit < 1 or limit > 100:
        return jsonify({'error': 'Invalid pagination parameters'}), 400
    
    # Query detections
    skip = (page - 1) * limit
    detections = list(
        Detection.objects(user_id=current_user.id)
        .order_by('-created_at')
        .skip(skip)
        .limit(limit)
    )
    total = Detection.objects(user_id=current_user.id).count()
    pages = (total + limit - 1) // limit
    
    detection_list = [d.to_dict() for d in detections]
    
    return jsonify({
        'detections': detection_list,
        'total': total,
        'pages': pages,
        'current_page': page
    }), 200

import csv
from io import StringIO
from flask import Response

@detection_bp.route('/export', methods=['GET'])
@login_required
@handle_exceptions
def export_data():
    """Export detection history to CSV."""
    detections = Detection.objects(user_id=current_user.id).order_by('-created_at')
    
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['Date', 'Filename', 'Prediction', 'Confidence', 'ProcessingTime(s)'])
    
    for d in detections:
        cw.writerow([
            d.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            d.original_filename,
            d.prediction,
            round(d.confidence, 4),
            round(d.processing_time, 4) if d.processing_time else ''
        ])
        
    return Response(
        si.getvalue(),
        mimetype="text/csv",
        headers={"Content-disposition": "attachment; filename=detection_history.csv"}
    )
@detection_bp.route('/details/<detection_id>', methods=['GET'])
@login_required
@handle_exceptions
def get_detection_details(detection_id):
    """Get details of a specific detection"""
    detection = Detection.objects(
        id=detection_id,
        user_id=current_user.id
    ).first()
    
    if not detection:
        return jsonify({'error': 'Detection not found'}), 404
    
    return jsonify(detection.to_dict()), 200


@detection_bp.route('/delete/<detection_id>', methods=['DELETE'])
@login_required
@handle_exceptions
def delete_detection(detection_id):
    """Delete a detection record"""
    detection = Detection.objects(
        id=detection_id,
        user_id=current_user.id
    ).first()
    
    if not detection:
        return jsonify({'error': 'Detection not found'}), 404
    
    # Delete uploaded image file
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], detection.filename)
    if os.path.exists(filepath):
        os.remove(filepath)
    
    # Delete database record
    detection.delete()
    logger.info(f"Detection {detection_id} deleted by user {current_user.id}")
    
    return jsonify({'message': 'Detection deleted successfully'}), 200


@detection_bp.route('/stats', methods=['GET'])
@login_required
@handle_exceptions
def get_stats():
    """Get detection statistics including time-series data."""
    detections = Detection.objects(user_id=current_user.id).order_by('created_at')
    
    total = len(detections)
    if total == 0:
        return jsonify({
            'total_detections': 0,
            'real_images': 0,
            'deepfake_images': 0,
            'average_confidence': 0,
            'timeline': {'dates': [], 'counts': []},
            'confidence_dist': [0, 0, 0, 0, 0]
        }), 200
        
    real_count = sum(1 for d in detections if d.prediction == 'REAL')
    fake_count = total - real_count
    avg_conf = sum(d.confidence for d in detections) / total
    
    from collections import defaultdict
    timeline = defaultdict(int)
    conf_dist = [0, 0, 0, 0, 0]
    
    for d in detections:
        date_str = d.created_at.strftime('%m-%d')
        timeline[date_str] += 1
        idx = min(int(d.confidence * 5), 4)
        conf_dist[idx] += 1
        
    sorted_dates = sorted(timeline.keys())
    counts = [timeline[d] for d in sorted_dates]
    
    return jsonify({
        'total_detections': total,
        'real_images': real_count,
        'deepfake_images': fake_count,
        'average_confidence': round(avg_conf, 4),
        'timeline': {
            'dates': sorted_dates[-7:],
            'counts': counts[-7:]
        },
        'confidence_dist': conf_dist
    }), 200
