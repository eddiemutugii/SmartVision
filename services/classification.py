# ==============================
# ENV CONFIG
# ==============================
import os
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"

# ==============================
# IMPORTS
# ==============================
import logging
import numpy as np
from PIL import Image, ImageOps
import tensorflow as tf
from tensorflow.keras.models import load_model
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input

# ==============================
# LOGGING
# ==============================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==============================
# PATH CONFIG
# ==============================
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODEL_PATH = os.path.join(BASE_DIR, "models", "waste_classification_model.keras")

# ==============================
# LOAD MODEL
# ==============================
try:
    logger.info("Loading model...")

    model = load_model(MODEL_PATH, compile=False)

    logger.info("Model loaded successfully")

    input_shape = model.input_shape
    if isinstance(input_shape, list):
        input_shape = input_shape[0]

    _, H, W, C = input_shape
    IMAGE_SIZE = (int(H), int(W))

    logger.info("Model input size: %s", IMAGE_SIZE)

except Exception as e:
    logger.exception("Failed to load model")
    raise RuntimeError(f"Model load error: {e}")

# ==============================
# FIXED CLASS ORDER (TRAINING ORDER)
# ==============================
class_labels = [
    "E-Waste",
    "Glass",
    "Hazardous Waste",
    "Metal",
    "Organic Waste",
    "Paper",
    "Plastic"
]

# ==============================
# DISPOSAL MAPPING
# ==============================
DISPOSAL_MAPPING = {
    "E-Waste": "E-Waste Recycling Center",
    "Glass": "Recyclable Bin (for general recycling)",
    "Hazardous Waste": "Hazardous Waste Collection (special disposal)",
    "Metal": "Recyclable Bin (for general recycling)",
    "Organic Waste": "Organic Bin (for composting)",
    "Paper": "Recyclable Bin (for general recycling)",
    "Plastic": "Recyclable Bin (for general recycling)"
}

# ==============================
# IMAGE PREPROCESSING (MobileNetV2 FIXED)
# ==============================
def preprocess_image(image_path):
    try:
        with Image.open(image_path) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img = img.resize(IMAGE_SIZE)

            arr = np.array(img).astype(np.float32)

        # IMPORTANT: matches MobileNetV2 training
        arr = preprocess_input(arr)

        arr = np.expand_dims(arr, axis=0)

        logger.info("Processed image shape: %s", arr.shape)

        return arr

    except Exception as e:
        logger.exception("Image preprocessing failed")
        raise RuntimeError(f"Preprocessing error: {e}")

# ==============================
# CLASSIFICATION FUNCTION
# ==============================
def classify_image(image_path):
    try:
        x = preprocess_image(image_path)

        preds = model.predict(x, verbose=0)[0]

        logger.info("Prediction vector:")

        for i, p in enumerate(preds):
            logger.info(
                "Index %d -> %s = %.4f",
                i,
                class_labels[i],
                float(p)
            )

        logger.info("SUM probs: %.4f", np.sum(preds))
        logger.info("MAX index: %d", np.argmax(preds))

        idx = int(np.argmax(preds))
        confidence = float(preds[idx])

        label = class_labels[idx]

        recommendation = DISPOSAL_MAPPING.get(
            label,
            "Follow local disposal guidelines"
        )

        logger.info("Final Prediction: %s (%.4f)", label, confidence)

        return label, round(confidence, 4), recommendation

    except Exception as e:
        logger.exception("Prediction failed")
        return "error", 0.0, f"Prediction failed: {str(e)}"