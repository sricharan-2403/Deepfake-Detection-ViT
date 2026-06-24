"""
Multi-model ensemble detector for improved robustness.
Supports combining predictions from multiple model architectures
using voting or weighted averaging strategies.
"""

import torch
import numpy as np
from typing import List, Tuple, Dict, Optional
from backend.deepfake_detector import DeepfakeDetector
from backend.logger import get_logger

logger = get_logger('ensemble')


class EnsembleDetector:
    """
    Ensemble deepfake detector that combines multiple models
    for improved accuracy and robustness.
    
    Supports:
    - Majority voting
    - Weighted average of confidence scores
    - Dynamic weight assignment based on per-model confidence
    """
    
    def __init__(self, model_configs: List[Dict], strategy: str = 'weighted_average'):
        """
        Initialize ensemble with multiple model configurations.
        
        Args:
            model_configs: List of dicts, each with:
                - model_path: Path to model weights
                - model_name: HuggingFace model identifier
                - device: 'cpu' or 'cuda'
                - weight: Optional weight for weighted averaging (default=1.0)
            strategy: 'majority_vote' or 'weighted_average'
        """
        self.models: List[Tuple[DeepfakeDetector, float]] = []
        self.strategy = strategy
        self.classes = ['REAL', 'DEEPFAKE']
        
        for config in model_configs:
            try:
                detector = DeepfakeDetector(
                    model_path=config.get('model_path'),
                    device=config.get('device', 'cpu'),
                    model_name=config.get('model_name', 'google/vit-base-patch16-224-in21k'),
                    enable_face_detection=config.get('enable_face_detection', True),
                    enable_gradcam=False  # Grad-CAM only on primary model
                )
                weight = config.get('weight', 1.0)
                self.models.append((detector, weight))
                logger.info(f"Loaded ensemble model: {config.get('model_name')} (weight={weight})")
            except Exception as e:
                logger.error(f"Failed to load model {config.get('model_name')}: {e}")
        
        if not self.models:
            raise RuntimeError("No models successfully loaded for ensemble")
        
        logger.info(f"Ensemble initialized with {len(self.models)} models, strategy={strategy}")
    
    def detect(self, image_path: str) -> Tuple[str, float, float, Dict]:
        """
        Run ensemble detection.
        
        Args:
            image_path: Path to image file
        
        Returns:
            Tuple of (prediction, confidence, processing_time, details)
            details includes per-model predictions
        """
        import time
        start_time = time.time()
        
        predictions = []
        confidences = []
        weights = []
        per_model = []
        
        for detector, weight in self.models:
            try:
                pred, conf, _ = detector.detect(image_path)
                predictions.append(pred)
                confidences.append(conf)
                weights.append(weight)
                per_model.append({
                    'model': detector.model_name,
                    'prediction': pred,
                    'confidence': round(conf, 4),
                    'weight': weight
                })
            except Exception as e:
                logger.warning(f"Model {detector.model_name} failed: {e}")
                per_model.append({
                    'model': detector.model_name,
                    'prediction': 'ERROR',
                    'confidence': 0.0,
                    'weight': weight
                })
        
        if not predictions:
            raise RuntimeError("All ensemble models failed")
        
        if self.strategy == 'majority_vote':
            final_pred, final_conf = self._majority_vote(predictions, confidences)
        else:
            final_pred, final_conf = self._weighted_average(predictions, confidences, weights)
        
        processing_time = time.time() - start_time
        
        details = {
            'strategy': self.strategy,
            'num_models': len(self.models),
            'per_model_results': per_model
        }
        
        logger.info(f"Ensemble detection: {final_pred} (confidence={final_conf:.4f}, "
                    f"models={len(predictions)}/{len(self.models)})")
        
        return final_pred, final_conf, processing_time, details
    
    def _majority_vote(self, predictions: List[str], 
                       confidences: List[float]) -> Tuple[str, float]:
        """Simple majority voting."""
        deepfake_votes = sum(1 for p in predictions if p == 'DEEPFAKE')
        real_votes = len(predictions) - deepfake_votes
        
        if deepfake_votes > real_votes:
            pred = 'DEEPFAKE'
            conf = np.mean([c for p, c in zip(predictions, confidences) if p == 'DEEPFAKE'])
        elif real_votes > deepfake_votes:
            pred = 'REAL'
            conf = np.mean([c for p, c in zip(predictions, confidences) if p == 'REAL'])
        else:
            # Tie: use highest confidence
            max_idx = np.argmax(confidences)
            pred = predictions[max_idx]
            conf = confidences[max_idx]
        
        return pred, float(conf)
    
    def _weighted_average(self, predictions: List[str], confidences: List[float],
                          weights: List[float]) -> Tuple[str, float]:
        """Weighted average of confidence scores."""
        total_weight = sum(weights)
        
        # Convert to DEEPFAKE probability (class 1)
        deepfake_probs = []
        for pred, conf, weight in zip(predictions, confidences, weights):
            if pred == 'DEEPFAKE':
                deepfake_probs.append(conf * weight)
            else:
                deepfake_probs.append((1 - conf) * weight)
        
        avg_deepfake_prob = sum(deepfake_probs) / total_weight
        
        if avg_deepfake_prob > 0.5:
            return 'DEEPFAKE', float(avg_deepfake_prob)
        else:
            return 'REAL', float(1 - avg_deepfake_prob)
