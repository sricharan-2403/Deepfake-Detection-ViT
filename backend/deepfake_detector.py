import torch
import torch.nn as nn
from transformers import ViTImageProcessor, ViTForImageClassification
from PIL import Image
import cv2
import json
import numpy as np
import os
from typing import Tuple, Optional, Dict, List
import time
import base64
from io import BytesIO
from backend.logger import get_logger

logger = get_logger('detector')


class GradCAM:
    """Grad-CAM visualization for Vision Transformers."""
    
    def __init__(self, model, target_layer=None):
        self.model = model
        self.gradients = None
        self.activations = None
        
        # Default: use the last ViT encoder layer's layernorm
        if target_layer is None:
            target_layer = model.vit.layernorm
        
        self.target_layer = target_layer
        self._register_hooks()
    
    def _register_hooks(self):
        def forward_hook(module, input, output):
            self.activations = output.detach()
        
        def backward_hook(module, grad_input, grad_output):
            self.gradients = grad_output[0].detach()
        
        self.target_layer.register_forward_hook(forward_hook)
        self.target_layer.register_full_backward_hook(backward_hook)
    
    def generate(self, input_tensor: torch.Tensor, target_class: int = None) -> np.ndarray:
        """
        Generate Grad-CAM heatmap.
        
        Args:
            input_tensor: Preprocessed image tensor
            target_class: Target class index (None = predicted class)
        
        Returns:
            Heatmap as numpy array (H, W) normalized to [0, 1]
        """
        self.model.eval()
        input_tensor.requires_grad_(True)
        
        output = self.model(input_tensor)
        logits = output.logits
        
        if target_class is None:
            target_class = logits.argmax(dim=1).item()
        
        self.model.zero_grad()
        logits[0, target_class].backward(retain_graph=True)
        
        if self.gradients is None or self.activations is None:
            logger.warning("Grad-CAM: No gradients/activations captured")
            return np.zeros((14, 14), dtype=np.float32)
        
        # Pool gradients across token dimension
        weights = self.gradients.mean(dim=1, keepdim=True)  # (B, 1, D)
        
        # Weighted combination of activations
        cam = (weights * self.activations).sum(dim=-1)  # (B, seq_len)
        
        # Remove CLS token, reshape to spatial grid
        cam = cam[:, 1:]  # Remove CLS token
        num_patches = cam.shape[1]
        grid_size = int(np.sqrt(num_patches))
        
        cam = cam.reshape(1, grid_size, grid_size)
        cam = torch.relu(cam)
        
        # Normalize
        cam = cam - cam.min()
        if cam.max() > 0:
            cam = cam / cam.max()
        
        return cam.squeeze().cpu().numpy()


class FaceDetector:
    """MTCNN-based face detection for preprocessing."""
    
    def __init__(self, device: str = 'cpu', min_face_size: int = 40, margin: int = 40):
        self.device = device
        self.margin = margin
        self.mtcnn = None
        self.min_face_size = min_face_size
        self._load_mtcnn()
    
    def _load_mtcnn(self):
        """Load MTCNN face detector."""
        try:
            from facenet_pytorch import MTCNN
            self.mtcnn = MTCNN(
                keep_all=True,
                device=self.device,
                min_face_size=self.min_face_size,
                thresholds=[0.6, 0.7, 0.7],
                post_process=False
            )
            logger.info("MTCNN face detector loaded successfully")
        except ImportError:
            logger.warning("facenet-pytorch not installed. Face detection disabled. "
                         "Install with: pip install facenet-pytorch")
            self.mtcnn = None
    
    def detect_and_crop(self, image: Image.Image) -> Optional[Image.Image]:
        """
        Detect the largest face and crop it with margin.
        
        Args:
            image: PIL Image (RGB)
        
        Returns:
            Cropped face as PIL Image, or None if no face found
        """
        if self.mtcnn is None:
            return None
        
        try:
            boxes, probs = self.mtcnn.detect(image)
            
            if boxes is None or len(boxes) == 0:
                logger.debug("No face detected in image")
                return None
            
            # Select largest face by area
            areas = [(box[2] - box[0]) * (box[3] - box[1]) for box in boxes]
            best_idx = np.argmax(areas)
            box = boxes[best_idx]
            
            # Add margin
            w, h = image.size
            x1 = max(0, int(box[0]) - self.margin)
            y1 = max(0, int(box[1]) - self.margin)
            x2 = min(w, int(box[2]) + self.margin)
            y2 = min(h, int(box[3]) + self.margin)
            
            face = image.crop((x1, y1, x2, y2))
            logger.debug(f"Face detected and cropped: ({x1},{y1})-({x2},{y2}), "
                        f"confidence={probs[best_idx]:.3f}")
            return face
        
        except Exception as e:
            logger.warning(f"Face detection failed: {e}")
            return None


class DeepfakeDetector:
    """ViT-based Deepfake Detector with face detection and Grad-CAM."""
    
    def __init__(self, model_path: str = None, device: str = 'cpu',
                 model_name: str = 'google/vit-base-patch16-224-in21k',
                 enable_face_detection: bool = True,
                 enable_gradcam: bool = True):
        """
        Initialize the deepfake detector.
        
        Args:
            model_path: Path to saved model weights
            device: Device to use ('cpu' or 'cuda')
            model_name: HuggingFace model identifier
            enable_face_detection: Whether to use MTCNN face cropping
            enable_gradcam: Whether to enable Grad-CAM visualization
        """
        self.device = device
        self.model_name = model_name
        self.model_path = model_path
        self.image_processor = None
        self.model = None
        self.classes = ['REAL', 'DEEPFAKE']
        self.decision_threshold = 0.99
        self.fake_class_index = 1
        self.model_metadata = {}
        self.face_detector = None
        self.gradcam = None
        self.enable_gradcam = enable_gradcam
        
        self._load_model()
        
        if enable_face_detection:
            self.face_detector = FaceDetector(device=device)
        
        if enable_gradcam and self.model is not None:
            try:
                self.gradcam = GradCAM(self.model)
                logger.info("Grad-CAM visualization enabled")
            except Exception as e:
                logger.warning(f"Grad-CAM initialization failed: {e}")
    
    def _load_model(self):
        """Load ViT model and image processor."""
        try:
            if self._looks_like_local_path(self.model_name) and not os.path.exists(self.model_name):
                raise FileNotFoundError(f"Model directory not found: {self.model_name}")

            self._load_model_metadata()
            self.image_processor = ViTImageProcessor.from_pretrained(self.model_name)
            
            self.model = ViTForImageClassification.from_pretrained(
                self.model_name,
                num_labels=2,
                ignore_mismatched_sizes=True
            )
            
            if self.model_path:
                if not os.path.exists(self.model_path):
                    raise FileNotFoundError(f"Model checkpoint not found: {self.model_path}")
                try:
                    try:
                        checkpoint = torch.load(
                            self.model_path,
                            map_location=self.device,
                            weights_only=True
                        )
                    except Exception:
                        logger.warning("weights_only=True failed, falling back to weights_only=False "
                                     "(legacy checkpoint). Re-save with save_model() for security.")
                        checkpoint = torch.load(
                            self.model_path,
                            map_location=self.device,
                            weights_only=False
                        )
                    
                    if isinstance(checkpoint, dict):
                        # Training checkpoints wrap state_dict inside a dict with
                        # keys like 'epoch', 'state_dict', 'optimizer', 'best_f1', etc.
                        # We must extract the actual state_dict, NOT pass the whole thing.
                        if 'state_dict' in checkpoint:
                            state_dict = checkpoint['state_dict']
                            logger.info(f"Extracted state_dict from training checkpoint "
                                       f"(epoch={checkpoint.get('epoch')}, "
                                       f"best_f1={checkpoint.get('best_f1', 'N/A')})")
                        else:
                            # Already a raw state_dict (keys are layer names like 'vit.embeddings...')
                            state_dict = checkpoint
                        
                        missing, unexpected = self.model.load_state_dict(state_dict, strict=False)
                        if missing:
                            logger.warning(f"Missing keys when loading weights: {missing[:5]}...")
                        if unexpected:
                            logger.warning(f"Unexpected keys when loading weights: {unexpected[:5]}...")
                        logger.info(f"Model weights loaded successfully from {self.model_path}")
                    else:
                        # Entire model was saved with torch.save(model, path)
                        self.model = checkpoint
                        logger.info(f"Loaded full model object from {self.model_path}")
                except Exception as e:
                    logger.error(f"Could not load configured checkpoint: {e}")
                    raise
            elif os.path.isdir(self.model_name):
                logger.info(
                    f"Loaded local Hugging Face model package from {self.model_name} "
                    f"(threshold={self.decision_threshold})"
                )
            else:
                logger.warning(
                    f"No model checkpoint configured. Using model identifier {self.model_name} "
                    "directly; this is only valid if it is a trained classifier."
                )
            
            self.model.to(self.device)
            self.model.eval()
            logger.info(f"Model loaded successfully on {self.device}")
        except Exception as e:
            logger.error(f"Error loading model: {e}")
            raise

    @staticmethod
    def _looks_like_local_path(value: str) -> bool:
        """Return True when a model identifier appears to be a local path."""
        if not value:
            return False
        return os.path.isabs(value) or value.startswith('.') or os.path.sep in value or '/' in value

    def _load_model_metadata(self):
        """Load deployment metadata saved alongside the Hugging Face model package."""
        if not os.path.isdir(self.model_name):
            return

        metadata_path = os.path.join(self.model_name, 'model_metadata.json')
        if not os.path.exists(metadata_path):
            logger.warning(f"Model metadata not found at {metadata_path}; using default threshold.")
            return

        with open(metadata_path, 'r', encoding='utf-8') as f:
            self.model_metadata = json.load(f)

        self.decision_threshold = float(
            self.model_metadata.get('decision_threshold', self.decision_threshold)
        )
        label_to_id = self.model_metadata.get('label_to_id', {})
        if 'fake' in label_to_id:
            self.fake_class_index = int(label_to_id['fake'])

        logger.info(
            f"Loaded model metadata from {metadata_path} "
            f"(fake_class_index={self.fake_class_index}, threshold={self.decision_threshold})"
        )

    def _classify_fake_probability(self, fake_prob: float) -> Tuple[str, float]:
        """Apply the final deployment threshold to a fake-class probability."""
        if fake_prob >= self.decision_threshold:
            return "DEEPFAKE", fake_prob
        return "REAL", 1 - fake_prob
    
    def preprocess_image(self, image_path: str) -> Tuple[torch.Tensor, Image.Image]:
        """
        Preprocess image: detect face, crop, and transform for model input.
        
        Args:
            image_path: Path to image file
            
        Returns:
            Tuple of (preprocessed tensor, original/cropped PIL image for visualization)
        """
        try:
            pil_image = Image.open(image_path).convert('RGB')
            
            # Attempt face detection
            display_image = pil_image
            if self.face_detector is not None:
                face = self.face_detector.detect_and_crop(pil_image)
                if face is not None:
                    pil_image = face
                    display_image = face
                    logger.debug("Using detected face region for analysis")
                else:
                    logger.debug("No face detected, using full image")
            
            inputs = self.image_processor(images=pil_image, return_tensors='pt')
            
            return inputs['pixel_values'].to(self.device), display_image
        except Exception as e:
            logger.error(f"Error preprocessing image: {e}")
            raise
    
    def detect(self, image_path: str) -> Tuple[str, float, float]:
        """
        Detect if image contains deepfake.
        
        Args:
            image_path: Path to image file
            
        Returns:
            Tuple of (prediction, confidence, processing_time)
        """
        start_time = time.time()
        
        try:
            inputs, _ = self.preprocess_image(image_path)
            
            with torch.no_grad():
                outputs = self.model(inputs)
                logits = outputs.logits
                probabilities = torch.softmax(logits, dim=1)
                deepfake_prob = probabilities[0, self.fake_class_index].item()
                prediction, confidence = self._classify_fake_probability(deepfake_prob)
            processing_time = time.time() - start_time
            
            logger.info(f"Detection: {prediction} (confidence={confidence:.4f}, "
                       f"time={processing_time:.2f}s)")
            
            return prediction, confidence, processing_time
        
        except Exception as e:
            logger.error(f"Error during detection: {e}")
            raise
    
    def detect_with_gradcam(self, image_path: str) -> Dict:
        """
        Detect deepfake and generate Grad-CAM visualization.
        
        Args:
            image_path: Path to image file
        
        Returns:
            Dict with prediction, confidence, processing_time, and gradcam_base64
        """
        start_time = time.time()
        
        try:
            inputs, display_image = self.preprocess_image(image_path)
            
            # Run inference  
            with torch.no_grad():
                outputs = self.model(inputs)
                logits = outputs.logits
                probabilities = torch.softmax(logits, dim=1)
                deepfake_prob = probabilities[0, self.fake_class_index].item()
                prediction, confidence = self._classify_fake_probability(deepfake_prob)
                prediction_idx = self.fake_class_index if prediction == "DEEPFAKE" else 0
            processing_time = time.time() - start_time
            
            result = {
                'prediction': prediction,
                'confidence': confidence,
                'fake_probability': deepfake_prob,
                'decision_threshold': self.decision_threshold,
                'processing_time': processing_time,
                'gradcam_base64': None
            }
            
            # Generate Grad-CAM
            if self.gradcam is not None:
                try:
                    heatmap = self.gradcam.generate(inputs, prediction_idx)
                    
                    # Resize heatmap to match display image
                    display_np = np.array(display_image)
                    h, w = display_np.shape[:2]
                    heatmap_resized = cv2.resize(heatmap, (w, h))
                    
                    # Apply colormap
                    heatmap_colored = cv2.applyColorMap(
                        np.uint8(255 * heatmap_resized), cv2.COLORMAP_JET
                    )
                    heatmap_colored = cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB)
                    
                    # Overlay on original image
                    overlay = np.uint8(0.6 * display_np + 0.4 * heatmap_colored)
                    
                    # Convert to base64
                    overlay_pil = Image.fromarray(overlay)
                    buffer = BytesIO()
                    overlay_pil.save(buffer, format='JPEG', quality=85)
                    gradcam_b64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
                    result['gradcam_base64'] = gradcam_b64
                    
                    logger.debug("Grad-CAM visualization generated")
                except Exception as e:
                    logger.warning(f"Grad-CAM generation failed: {e}")
            
            return result
        
        except Exception as e:
            logger.error(f"Error during detection with Grad-CAM: {e}")
            raise
    
    def detect_batch(self, image_paths: List[str]) -> List[Tuple[str, float]]:
        """
        Detect deepfakes in a true batch (stacked tensor, single forward pass).
        
        Args:
            image_paths: List of image file paths
            
        Returns:
            List of (prediction, confidence) tuples
        """
        if not image_paths:
            return []
        
        tensors = []
        valid_indices = []
        results = [('ERROR', 0.0)] * len(image_paths)
        
        # Preprocess all images
        for i, path in enumerate(image_paths):
            try:
                tensor, _ = self.preprocess_image(path)
                tensors.append(tensor)
                valid_indices.append(i)
            except Exception as e:
                logger.warning(f"Failed to preprocess {path}: {e}")
        
        if not tensors:
            return results
        
        # Stack into single batch and run inference
        batch_tensor = torch.cat(tensors, dim=0)
        
        with torch.no_grad():
            outputs = self.model(batch_tensor)
            logits = outputs.logits
            probabilities = torch.softmax(logits, dim=1)
        
        for batch_idx, orig_idx in enumerate(valid_indices):
            fake_prob = probabilities[batch_idx, self.fake_class_index].item()
            pred, conf = self._classify_fake_probability(fake_prob)
            results[orig_idx] = (pred, conf)
        
        logger.info(f"Batch detection complete: {len(valid_indices)}/{len(image_paths)} processed")
        return results
    
    def save_model(self, path: str):
        """Save model weights as state_dict (safe, portable)."""
        try:
            torch.save(self.model.state_dict(), path)
            logger.info(f"Model state_dict saved to {path}")
        except Exception as e:
            logger.error(f"Error saving model: {e}")
            raise
