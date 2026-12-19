# EcoSort Models Directory

Place your trained **VGG16 Transfer Learning** model artifacts here:

| File | Runtime | Preprocessing | Notes |
| :--- | :--- | :--- | :--- |
| `ecosort_vgg16.keras` | Local Flask / Docker (TensorFlow/Keras) | `vgg16.preprocess_input` (RGB→BGR, ImageNet mean subtraction) | Output of `EcoSort_DL_Project.ipynb` (`89.04%` test accuracy) |
| `ecosort_vgg16.tflite` | Vercel Serverless (`ai-edge-litert`) & Lightweight Local | Same NumPy `vgg16_preprocess` | Generate via `python scripts/export_vgg16_tflite.py` (~15 MB dynamic-range quantized) |

## Exporting `.tflite` from `.keras`

```bash
python scripts/export_vgg16_tflite.py --input models/ecosort_vgg16.keras --output models/ecosort_vgg16.tflite
```

## Retraining from Scratch

```bash
python training/train_vgg16.py --data-dir dataset-resized --output-dir models
```
