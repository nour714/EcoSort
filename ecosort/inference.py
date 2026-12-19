# -*- coding: utf-8 -*-
"""
EcoSort VGG16 Transfer Learning Inference & Confidence Gating Engine
====================================================================
Unified thread-safe inference engine supporting:
1. Keras 3 native runtime (`models/ecosort_vgg16.keras`) for local Flask / Docker.
2. LiteRT / TFLite runtime (`models/ecosort_vgg16.tflite`) for Vercel Serverless or
   lightweight environments without full TensorFlow.
"""
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from ecosort.config import Config
from ecosort.knowledge import WASTE_KNOWLEDGE_BASE
from ecosort.preprocess import preprocess_image

logger = logging.getLogger("EcoSortInference")


def decide(top1: float, margin: float, quality_warnings: Optional[List[str]] = None) -> str:
    """
    Apply EcoSort 3-tier confidence gating policy:
    - 'rejected': empty/flat image warning OR top1 confidence < Config.CONF_LOW (45%).
    - 'confident': (top1 >= CONF_HIGH AND margin >= MARGIN_MIN) OR (top1 >= 60% AND margin >= 15%).
    - 'uncertain': intermediate confidence or close runner-up.
    """
    warnings = quality_warnings or []
    if "image_empty_or_flat" in warnings or top1 < Config.CONF_LOW:
        return "rejected"
    if (top1 >= Config.CONF_HIGH and margin >= Config.MARGIN_MIN) or (
        top1 >= 60.0 and margin >= 15.0
    ):
        return "confident"
    return "uncertain"


def _load_tflite_interpreter_class():
    """Safely locate an available LiteRT / TFLite Interpreter class."""
    try:
        from ai_edge_litert.interpreter import Interpreter
        return Interpreter, "litert"
    except BaseException:
        pass
    try:
        from tflite_runtime.interpreter import Interpreter
        return Interpreter, "tflite_runtime"
    except BaseException:
        pass
    try:
        from tensorflow.lite.python.interpreter import Interpreter
        return Interpreter, "tf_lite"
    except BaseException:
        return None, None


class VGG16ModelEngine:
    """Thread-safe singleton inference engine for EcoSort_VGG16."""

    _instance = None
    _lock = threading.Lock()

    def __init__(self, prefer_tflite: bool = False):
        self.prefer_tflite = prefer_tflite
        self.model = None
        self.interpreter = None
        self.input_index = None
        self.output_index = None
        self.runtime: Optional[str] = None
        self.model_path: Optional[str] = None
        self.class_names = list(Config.CLASS_NAMES)
        self.load_model()

    @classmethod
    def get_instance(cls, prefer_tflite: bool = False) -> "VGG16ModelEngine":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(prefer_tflite=prefer_tflite)
        return cls._instance

    @property
    def is_loaded(self) -> bool:
        return self.model is not None or self.interpreter is not None

    @property
    def model_version(self) -> str:
        if self.runtime == "keras":
            return "EcoSort VGG16 Transfer v3.0 (Keras)"
        if self.runtime:
            return f"EcoSort VGG16 Transfer v3.0 ({self.runtime})"
        return "EcoSort VGG16 Transfer v3.0 (Not Loaded)"

    def _try_load_keras(self, keras_path: Path) -> bool:
        if not keras_path.is_file():
            return False
        try:
            import tensorflow as tf
        except BaseException as e:
            logger.info(f"TensorFlow unavailable for Keras loading: {e}")
            return False

        try:
            logger.info(f"Loading EcoSort VGG16 Keras model from: {keras_path}")
            model = tf.keras.models.load_model(str(keras_path), compile=False)
            dummy = np.zeros((1, Config.INPUT_SIZE[0], Config.INPUT_SIZE[1], 3), dtype=np.float32)
            _ = model(dummy, training=False)
            self.model = model
            self.runtime = "keras"
            self.model_path = str(keras_path)
            logger.info("EcoSort VGG16 Keras model loaded and warmed up.")
            return True
        except Exception as e:
            logger.error(f"Failed to load Keras model from {keras_path}: {e}", exc_info=True)
            self.model = None
            return False

    def _try_load_tflite(self, tflite_path: Path) -> bool:
        if not tflite_path.is_file():
            return False
        Interpreter, runtime_name = _load_tflite_interpreter_class()
        if Interpreter is None:
            logger.warning("No LiteRT/TFLite runtime installed.")
            return False

        try:
            logger.info(f"Loading EcoSort VGG16 TFLite model from: {tflite_path}")
            interp = Interpreter(model_path=str(tflite_path))
            interp.allocate_tensors()
            self.interpreter = interp
            self.input_index = interp.get_input_details()[0]["index"]
            self.output_index = interp.get_output_details()[0]["index"]
            self.runtime = runtime_name
            self.model_path = str(tflite_path)
            logger.info(f"EcoSort VGG16 TFLite model loaded via {runtime_name}.")
            return True
        except BaseException as e:
            logger.warning(f"Failed to initialize TFLite interpreter: {e}")
            self.interpreter = None
            return False

    def load_model(self) -> bool:
        """Load Keras or TFLite VGG16 weights cleanly if present on disk."""
        if self.is_loaded:
            return True

        keras_path = Path(Config.MODEL_PATH)
        tflite_path = Path(Config.TFLITE_MODEL_PATH)

        if self.prefer_tflite:
            if self._try_load_tflite(tflite_path):
                return True
            return self._try_load_keras(keras_path)

        if self._try_load_keras(keras_path):
            return True
        return self._try_load_tflite(tflite_path)

    def _run_raw_inference(self, tensor_batch: np.ndarray, tta: bool) -> np.ndarray:
        """Execute thread-safe forward pass through active backend."""
        with self._lock:
            if self.model is not None:
                if not tta:
                    return self.model(tensor_batch, training=False).numpy()[0]
                flipped = np.flip(tensor_batch, axis=2)
                combined = np.concatenate([tensor_batch, flipped], axis=0)
                return np.mean(self.model(combined, training=False).numpy(), axis=0)

            if self.interpreter is not None:
                self.interpreter.set_tensor(self.input_index, tensor_batch)
                self.interpreter.invoke()
                first = self.interpreter.get_tensor(self.output_index)[0].copy()
                if not tta:
                    return first
                flipped = np.ascontiguousarray(np.flip(tensor_batch, axis=2))
                self.interpreter.set_tensor(self.input_index, flipped)
                self.interpreter.invoke()
                second = self.interpreter.get_tensor(self.output_index)[0].copy()
                return 0.5 * (first + second)

        raise RuntimeError(
            "EcoSort VGG16 model weights are not loaded. "
            f"Place 'ecosort_vgg16.keras' at {Config.MODEL_PATH} "
            f"or 'ecosort_vgg16.tflite' at {Config.TFLITE_MODEL_PATH}."
        )

    def predict(self, image_bytes: bytes, use_tta: Optional[bool] = None) -> Dict[str, Any]:
        """Run VGG16 preprocessing, inference, confidence gating, and IR enrichment."""
        if not self.is_loaded:
            # Retry loading once in case the user dropped the weights file while running
            self.load_model()
        if not self.is_loaded:
            raise RuntimeError(
                "ملف أوزان موديل VGG16 غير موجود حالياً على الخادم. "
                "يرجى وضع ecosort_vgg16.keras أو ecosort_vgg16.tflite داخل مجلد models/."
            )

        start_time = time.time()
        tta = Config.TTA_ENABLED if use_tta is None else bool(use_tta)

        tensor_batch, quality_warnings = preprocess_image(
            image_bytes,
            target_size=Config.INPUT_SIZE,
            preprocess_mode=Config.PREPROCESS_MODE,
        )

        raw_preds = self._run_raw_inference(tensor_batch, tta=tta)
        probs = np.asarray(raw_preds, dtype=np.float64)
        prob_sum = float(np.sum(probs))
        if prob_sum > 0 and not np.isclose(prob_sum, 1.0, atol=1e-2):
            exp_p = np.exp(probs - np.max(probs))
            probs = exp_p / np.sum(exp_p)

        sorted_indices = np.argsort(probs)[::-1]
        top1_idx = int(sorted_indices[0])
        top2_idx = int(sorted_indices[1]) if len(sorted_indices) > 1 else top1_idx

        top1_conf = round(float(probs[top1_idx] * 100.0), 1)
        top2_conf = round(float(probs[top2_idx] * 100.0), 1)
        margin = round(top1_conf - top2_conf, 1)

        predicted_class = (
            self.class_names[top1_idx] if top1_idx < len(self.class_names) else "trash"
        )
        decision = decide(top1_conf, margin, quality_warnings)

        top_k = [
            {
                "class_name": self.class_names[idx],
                "confidence": round(float(probs[idx] * 100.0), 1),
                "confidence_formatted": f"{float(probs[idx] * 100.0):.1f}%",
                "material_name_ar": WASTE_KNOWLEDGE_BASE.get(self.class_names[idx], {}).get(
                    "material_name_ar", self.class_names[idx]
                ),
                "material_name_en": WASTE_KNOWLEDGE_BASE.get(self.class_names[idx], {}).get(
                    "material_name_en", self.class_names[idx]
                ),
            }
            for idx in sorted_indices[:3]
        ]

        info = WASTE_KNOWLEDGE_BASE.get(predicted_class, WASTE_KNOWLEDGE_BASE["trash"])
        all_probs = {
            self.class_names[i]: round(float(probs[i] * 100.0), 2)
            for i in range(min(len(self.class_names), len(probs)))
        }
        latency_ms = round((time.time() - start_time) * 1000.0, 2)

        return {
            "status": "success",
            "decision": decision,
            "class_name": predicted_class,
            "confidence": top1_conf,
            "confidence_formatted": f"{top1_conf:.1f}%",
            "margin": margin,
            "top_k": top_k,
            "quality_warnings": quality_warnings,
            "tta_used": tta,
            "model_version": self.model_version,
            "runtime": self.runtime,
            "preprocess_mode": Config.PREPROCESS_MODE,
            "inference_time_ms": latency_ms,
            "material": info["material"],
            "material_name_ar": info["material_name_ar"],
            "material_name_en": info["material_name_en"],
            "resin_code": info["resin_code"],
            "target_bin": info["target_bin"],
            "bin_name_ar": info["bin_name_ar"],
            "bin_name_en": info["bin_name_en"],
            "bin_color": info["bin_color"],
            "co2_saved_grams": info["co2_saved_grams"],
            "energy_saved": info["energy_saved"],
            "energy_saved_en": info["energy_saved_en"],
            "water_saved_liters": info["water_saved_liters"],
            "guide": info["guide"],
            "guide_en": info["guide_en"],
            "texture_description_ar": info["texture_description_ar"],
            "texture_description_en": info["texture_description_en"],
            "all_probabilities": all_probs,
        }
