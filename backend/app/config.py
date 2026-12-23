import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models"
CUSTOM_MODEL_PATH = MODELS_DIR / "best.pt"

# Stage 1 models: Open-vocabulary YOLOE-11s + COCO YOLO11m spatial proposal fusion
YOLOE_VARIANT = os.getenv("YOLOE_VARIANT", "yoloe-11s-seg.pt")
YOLO_PROPOSAL_VARIANT = os.getenv("YOLO_PROPOSAL_VARIANT", "yolo11m.pt")
YOLO_VARIANT = os.getenv("YOLO_VARIANT", "yoloe-11s+yolo11m")

# 9 waste material categories
WASTE_CATEGORIES = [
    "Plastic",
    "Metal",
    "E-waste",
    "Paper",
    "Cardboard",
    "Glass",
    "Organic",
    "Mixed Material",
    "Other/Unknown",
]

# Clean, non-overlapping object classes (no redundant synonyms splitting YOLOE score)
OBJECT_DETECTION_CLASSES = [
    "bracelet",
    "key",
    "id card",
    "wallet",
    "coin",
    "pen",
    "pencil",
    "bottle",
    "metal can",
    "mobile phone",
    "circuit board",
    "charger",
    "usb cable",
    "battery",
    "cardboard box",
    "newspaper",
    "paper sheet",
    "plastic bag",
    "fruit",
    "vegetable",
]

# Inference & accuracy controls
CONFIDENCE_THRESHOLD = float(os.getenv("YOLO_CONF_THRESHOLD", "0.40"))
YOLOE_PROPOSAL_FLOOR = float(os.getenv("YOLOE_PROPOSAL_FLOOR", "0.18"))
YOLO_PROPOSAL_FLOOR = float(os.getenv("YOLO_PROPOSAL_FLOOR", "0.32"))
IOU_NMS_THRESHOLD = float(os.getenv("YOLO_IOU_THRESHOLD", "0.45"))
INFERENCE_IMAGE_SIZE = int(os.getenv("YOLO_IMGSZ", "640"))

# OpenCLIP crop-level verification & material classification
CLIP_MODEL_NAME = os.getenv("CLIP_MODEL_NAME", "ViT-B-32")
CLIP_PRETRAINED = os.getenv("CLIP_PRETRAINED", "laion2b_s34b_b79k")
CLIP_MIN_PROB = float(os.getenv("CLIP_MIN_PROB", "0.25"))
CLIP_MIN_MARGIN = float(os.getenv("CLIP_MIN_MARGIN", "0.04"))

# Temporal smoothing across consecutive frames
SMOOTHING_WINDOW_FRAMES = int(os.getenv("SMOOTHING_WINDOW", "5"))
SMOOTHING_IOU_MATCH = 0.35
SMOOTHING_MAX_AGE_SECONDS = 1.5

UNKNOWN_MESSAGE = "Unable to confidently identify this material."

# Non-waste COCO background classes to ignore from YOLO11m proposals
IGNORED_COCO_CLASSES = {
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "airplane",
    "bus",
    "train",
    "truck",
    "boat",
    "traffic light",
    "fire hydrant",
    "stop sign",
    "parking meter",
    "bench",
    "bird",
    "cat",
    "dog",
    "horse",
    "sheep",
    "cow",
    "elephant",
    "bear",
    "zebra",
    "giraffe",
    "chair",
    "couch",
    "potted plant",
    "bed",
    "dining table",
    "toilet",
    "sink",
    "refrigerator",
    "tie",
    "handbag",
    "backpack",
    "suitcase",
    "umbrella",
    "vase",
    "clock",
    "teddy bear",
    "tv",
}

OBJECT_MATERIAL_HINTS = {
    "mobile phone": "E-waste",
    "circuit board": "E-waste",
    "charger": "E-waste",
    "usb cable": "E-waste",
    "battery": "E-waste",
    "cardboard box": "Cardboard",
    "newspaper": "Paper",
    "paper sheet": "Paper",
    "fruit": "Organic",
    "vegetable": "Organic",
}
