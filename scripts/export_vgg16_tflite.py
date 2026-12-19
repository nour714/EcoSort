#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcoSort - Export VGG16 Keras Model to Compact TFLite / LiteRT Flatbuffer
========================================================================
Converts `models/ecosort_vgg16.keras` (~57-115 MB) into `models/ecosort_vgg16.tflite`:
- Strips training-only data augmentation layers automatically when building an inference wrapper
  (or uses TensorFlow Lite conversion directly with `training=False`).
- Applies dynamic-range quantization by default (~14.9 MB) or float16 (~29.7 MB) so it fits
  comfortably inside Vercel Serverless Function limits with `ai-edge-litert`.
- Verifies numerical agreement between Keras and TFLite on a random probe tensor.
"""
import argparse
from pathlib import Path

import numpy as np


def convert_keras_to_tflite(
    keras_path: Path,
    tflite_path: Path,
    quantization: str = "dynamic",
) -> Path:
    import tensorflow as tf

    if not keras_path.exists():
        raise FileNotFoundError(f"Keras model not found: {keras_path}")

    print(f"Loading Keras model: {keras_path}")
    model = tf.keras.models.load_model(keras_path, compile=False)

    # Trace a concrete inference function (training=False disables RandomFlip/Rotation/Zoom/Dropout)
    @tf.function(input_signature=[tf.TensorSpec(shape=[1, 224, 224, 3], dtype=tf.float32)])
    def serve(x):
        return model(x, training=False)

    concrete_fn = serve.get_concrete_function()
    converter = tf.lite.TFLiteConverter.from_concrete_functions([concrete_fn], model)

    if quantization == "dynamic":
        converter.optimizations = [tf.lite.Optimize.DEFAULT]
    elif quantization == "float16":
        converter.optimizations = [tf.lite.Optimize.DEFAULT]
        converter.target_spec.supported_types = [tf.float16]

    print(f"Converting to TFLite (quantization={quantization})...")
    tflite_bytes = converter.convert()

    tflite_path.parent.mkdir(parents=True, exist_ok=True)
    tflite_path.write_bytes(tflite_bytes)
    size_mb = len(tflite_bytes) / (1024 * 1024)
    print(f"Saved TFLite model -> {tflite_path} ({size_mb:.2f} MB)")

    # Verify agreement on a deterministic probe tensor
    rng = np.random.default_rng(42)
    probe = rng.uniform(-123.68, 151.06, size=(1, 224, 224, 3)).astype(np.float32)
    keras_out = model(probe, training=False).numpy()[0]

    interpreter = tf.lite.Interpreter(model_content=tflite_bytes)
    interpreter.allocate_tensors()
    in_idx = interpreter.get_input_details()[0]["index"]
    out_idx = interpreter.get_output_details()[0]["index"]
    interpreter.set_tensor(in_idx, probe)
    interpreter.invoke()
    tflite_out = interpreter.get_tensor(out_idx)[0]

    max_diff = float(np.max(np.abs(keras_out - tflite_out)))
    print(
        f"Verification: Keras top1={int(np.argmax(keras_out))}, "
        f"TFLite top1={int(np.argmax(tflite_out))}, max_abs_diff={max_diff:.5f}"
    )
    return tflite_path


def main():
    parser = argparse.ArgumentParser(description="Convert ecosort_vgg16.keras to compact TFLite")
    parser.add_argument("--input", type=Path, default=Path("models/ecosort_vgg16.keras"))
    parser.add_argument("--output", type=Path, default=Path("models/ecosort_vgg16.tflite"))
    parser.add_argument("--quantization", choices=["dynamic", "float16", "none"], default="dynamic")
    args = parser.parse_args()
    convert_keras_to_tflite(args.input, args.output, quantization=args.quantization)


if __name__ == "__main__":
    main()
