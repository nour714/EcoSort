#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EcoSort - Reproducible VGG16 Transfer Learning & Small CNN Training Script
==========================================================================
Mirrors EcoSort_DL_Project.ipynb:
- Dataset: TrashNet (6 classes in alphabetical order: cardboard, glass, metal, paper, plastic, trash)
- Split: 70% train / 15% validation / 15% test (seed=42)
- Stage 1: Frozen VGG16 ImageNet base + GAP + Dense(256, ReLU) + Dropout(0.4) + Softmax(6), Adam(1e-3)
- Stage 2: Fine-tuning block5_* layers with Adam(1e-5) + EarlyStopping
- Saves models/ecosort_vgg16.keras (and optionally exports models/ecosort_vgg16.tflite)
"""
import argparse
import json
from pathlib import Path

import tensorflow as tf
from tensorflow.keras import layers, models
from tensorflow.keras.applications import VGG16
from tensorflow.keras.applications.vgg16 import preprocess_input

SEED = 42
VGG_SIZE = (224, 224)


def build_vgg16_model(num_classes: int = 6):
    data_augmentation = tf.keras.Sequential([
        layers.RandomFlip("horizontal"),
        layers.RandomRotation(0.1),
        layers.RandomZoom(0.1),
    ], name="vgg_data_augmentation")

    vgg_base = VGG16(weights="imagenet", include_top=False, input_shape=(224, 224, 3))
    vgg_base.trainable = False

    inputs = layers.Input(shape=(224, 224, 3))
    x = data_augmentation(inputs)
    x = vgg_base(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dense(256, activation="relu")(x)
    x = layers.Dropout(0.4)(x)
    outputs = layers.Dense(num_classes, activation="softmax")(x)

    return models.Model(inputs, outputs, name="EcoSort_VGG16"), vgg_base


def load_datasets(data_dir: Path, batch_size: int = 32):
    train_raw = tf.keras.utils.image_dataset_from_directory(
        data_dir,
        validation_split=0.30,
        subset="training",
        seed=SEED,
        image_size=VGG_SIZE,
        batch_size=batch_size,
        label_mode="int",
    )
    val_test_raw = tf.keras.utils.image_dataset_from_directory(
        data_dir,
        validation_split=0.30,
        subset="validation",
        seed=SEED,
        image_size=VGG_SIZE,
        batch_size=batch_size,
        label_mode="int",
    )

    class_names = list(train_raw.class_names)

    def prep_vgg(images, labels):
        return preprocess_input(images), labels

    autotune = tf.data.AUTOTUNE
    val_batches = int(val_test_raw.cardinality().numpy())
    train_ds = train_raw.map(prep_vgg, num_parallel_calls=autotune).cache().shuffle(1000, seed=SEED).prefetch(autotune)
    val_ds = val_test_raw.take(val_batches // 2).map(prep_vgg, num_parallel_calls=autotune).cache().prefetch(autotune)
    test_ds = val_test_raw.skip(val_batches // 2).map(prep_vgg, num_parallel_calls=autotune).cache().prefetch(autotune)
    return train_ds, val_ds, test_ds, class_names


def main():
    parser = argparse.ArgumentParser(description="Train EcoSort VGG16 Transfer Learning model")
    parser.add_argument("--data-dir", type=Path, required=True, help="Path to TrashNet dataset-resized directory")
    parser.add_argument("--output-dir", type=Path, default=Path("models"), help="Directory to save model artifacts")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--epochs-stage1", type=int, default=10)
    parser.add_argument("--epochs-stage2", type=int, default=10)
    parser.add_argument("--export-tflite", action="store_true", help="Also export quantized TFLite model")
    args = parser.parse_args()

    tf.keras.utils.set_random_seed(SEED)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    train_ds, val_ds, test_ds, class_names = load_datasets(args.data_dir, batch_size=args.batch_size)
    vgg_model, vgg_base = build_vgg16_model(num_classes=len(class_names))

    # Stage 1: Feature Extraction
    vgg_model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    vgg_model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=args.epochs_stage1,
        callbacks=[tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)],
    )

    # Stage 2: Fine-Tuning block5_*
    vgg_base.trainable = True
    for layer in vgg_base.layers:
        layer.trainable = layer.name.startswith("block5_")

    vgg_model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-5),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    vgg_model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=args.epochs_stage2,
        callbacks=[tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)],
    )

    test_loss, test_acc = vgg_model.evaluate(test_ds, verbose=0)
    print(f"VGG16 Test Accuracy: {test_acc:.4f} | Test Loss: {test_loss:.4f}")

    keras_path = args.output_dir / "ecosort_vgg16.keras"
    vgg_model.save(keras_path)
    print(f"Saved Keras model -> {keras_path}")

    summary = {
        "model_name": "EcoSort_VGG16",
        "classes": class_names,
        "input_size": list(VGG_SIZE),
        "preprocess": "vgg16_caffe",
        "test_accuracy": round(float(test_acc), 4),
        "test_loss": round(float(test_loss), 4),
    }
    (args.output_dir / "model_metadata.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if args.export_tflite:
        from scripts.export_vgg16_tflite import convert_keras_to_tflite
        convert_keras_to_tflite(keras_path, args.output_dir / "ecosort_vgg16.tflite")


if __name__ == "__main__":
    main()
