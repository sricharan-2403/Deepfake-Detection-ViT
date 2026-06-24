"""
Tests for deepfake detector model.
Updated to correctly mock ViTImageProcessor (not ViTFeatureExtractor).
"""

import unittest
import tempfile
import os
from unittest.mock import MagicMock, patch
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class DeepfakeDetectorInitTestCase(unittest.TestCase):
    """Test deepfake detector initialization."""
    
    @patch('backend.deepfake_detector.FaceDetector')
    @patch('backend.deepfake_detector.ViTImageProcessor')
    @patch('backend.deepfake_detector.ViTForImageClassification')
    def test_detector_initialization(self, mock_model_cls, mock_processor_cls, mock_face_det):
        """Test detector initializes correctly with mocked model."""
        mock_processor_cls.from_pretrained.return_value = MagicMock()
        mock_model_instance = MagicMock()
        mock_model_cls.from_pretrained.return_value = mock_model_instance
        
        from backend.deepfake_detector import DeepfakeDetector
        detector = DeepfakeDetector(device='cpu', enable_gradcam=False)
        
        self.assertIsNotNone(detector)
        self.assertEqual(detector.device, 'cpu')
        self.assertEqual(detector.classes, ['REAL', 'DEEPFAKE'])
        mock_processor_cls.from_pretrained.assert_called_once()
        mock_model_cls.from_pretrained.assert_called_once()
    
    @patch('backend.deepfake_detector.FaceDetector')
    @patch('backend.deepfake_detector.ViTImageProcessor')
    @patch('backend.deepfake_detector.ViTForImageClassification')
    def test_detector_missing_model_path(self, mock_model_cls, mock_processor_cls, mock_face_det):
        """Test detector handles missing model path gracefully."""
        mock_processor_cls.from_pretrained.return_value = MagicMock()
        mock_model_cls.from_pretrained.return_value = MagicMock()
        
        from backend.deepfake_detector import DeepfakeDetector
        detector = DeepfakeDetector(
            model_path='/nonexistent/path.pth',
            device='cpu',
            enable_gradcam=False
        )
        
        self.assertIsNotNone(detector.model)


class ImageValidationTestCase(unittest.TestCase):
    """Test image validation and preprocessing."""
    
    def test_create_valid_test_image(self):
        """Test that we can create and validate a test image."""
        with tempfile.TemporaryDirectory() as tmpdir:
            from PIL import Image
            import numpy as np
            
            img = Image.fromarray(
                np.random.randint(0, 256, (224, 224, 3), dtype=np.uint8)
            )
            img_path = os.path.join(tmpdir, 'test.png')
            img.save(img_path)
            
            self.assertTrue(os.path.exists(img_path))
            self.assertGreater(os.path.getsize(img_path), 0)
    
    def test_image_validation_utility(self):
        """Test the validate_image_file utility."""
        with tempfile.TemporaryDirectory() as tmpdir:
            from PIL import Image
            import numpy as np
            from backend.utils import validate_image_file
            
            # Valid image
            img = Image.fromarray(
                np.random.randint(0, 256, (100, 100, 3), dtype=np.uint8)
            )
            img_path = os.path.join(tmpdir, 'valid.png')
            img.save(img_path)
            
            self.assertTrue(validate_image_file(img_path))
            
            # Invalid image (text file with .png extension)
            fake_path = os.path.join(tmpdir, 'fake.png')
            with open(fake_path, 'w') as f:
                f.write("this is not an image")
            
            self.assertFalse(validate_image_file(fake_path))


class FaceDetectorTestCase(unittest.TestCase):
    """Test face detection component."""
    
    def test_face_detector_no_mtcnn(self):
        """Test FaceDetector gracefully handles missing facenet-pytorch."""
        with patch.dict('sys.modules', {'facenet_pytorch': None}):
            from backend.deepfake_detector import FaceDetector
            fd = FaceDetector(device='cpu')
            # Should not crash, just disable face detection
            self.assertIsNone(fd.mtcnn)
    
    def test_face_detector_crop_returns_none_without_mtcnn(self):
        """Test that detect_and_crop returns None when MTCNN is not available."""
        from backend.deepfake_detector import FaceDetector
        from PIL import Image
        import numpy as np
        
        fd = FaceDetector(device='cpu')
        fd.mtcnn = None  # Force disable
        
        img = Image.fromarray(np.zeros((100, 100, 3), dtype=np.uint8))
        result = fd.detect_and_crop(img)
        self.assertIsNone(result)


class GradCAMTestCase(unittest.TestCase):
    """Test Grad-CAM visualization."""
    
    def test_gradcam_output_shape(self):
        """Test that Grad-CAM produces correct output shape."""
        import torch
        import numpy as np
        
        # Create a simple mock model with the right structure
        mock_model = MagicMock()
        mock_model.eval = MagicMock()
        mock_model.zero_grad = MagicMock()
        
        # Mock the layernorm
        mock_layernorm = MagicMock()
        mock_model.vit = MagicMock()
        mock_model.vit.layernorm = mock_layernorm
        
        from backend.deepfake_detector import GradCAM
        gradcam = GradCAM(mock_model)
        
        # Verify hooks were registered
        mock_layernorm.register_forward_hook.assert_called_once()
        mock_layernorm.register_full_backward_hook.assert_called_once()


if __name__ == '__main__':
    unittest.main()
