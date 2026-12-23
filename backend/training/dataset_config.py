"""
Phase 1 Dataset Configuration for ScrapEase Supervised Two-Model Architecture.

Separates:
  - Stage 1: 13 Initial Object Classes (YOLO11s-seg bounding boxes + instance masks)
  - Stage 2: 8 Material Classes (EfficientNet-B0 over masked object crops)
  - Deterministic E-waste recycling stream mapping
"""

from __future__ import annotations

from typing import Dict, List

# Approved 17 Stage 1 object classes:
#   0..12 preserved unchanged from initial 13-class specification
#   13..16 added for Key / Keyring, ID Card, Wallet / Small Purse, Coin
OBJECT_CLASSES: List[str] = [
    "Bracelet",           # 0
    "Pen",                # 1
    "Pencil",             # 2
    "Bottle",             # 3
    "Metal can",          # 4
    "Mobile phone",       # 5
    "Circuit board",      # 6
    "Charger",            # 7
    "USB cable",          # 8
    "Battery",            # 9
    "Cardboard box",      # 10
    "Newspaper",          # 11
    "Paper sheet",        # 12
    "Key / Keyring",      # 13
    "ID Card",            # 14
    "Wallet / Small Purse",  # 15
    "Coin",               # 16
]
OBJECT_CLASS_TO_ID: Dict[str, int] = {name: idx for idx, name in enumerate(OBJECT_CLASSES)}

# Collection & hard-negative guidance for the 4 new classes (no automatic material assignment)
NEW_CLASS_COLLECTION_GUIDANCE: Dict[str, Dict[str, object]] = {
    "Key / Keyring": {
        "target_initial_images": "200-300",
        "scenarios": [
            "Single keys and multiple keys on keyrings/keychains",
            "Different shapes, sizes, and metallic/plastic fobs",
            "Varied backgrounds and indoor/natural lighting",
        ],
        "hard_negatives": ["pens", "chains", "metal tools", "jewellery"],
        "format_note": "Thin keys may lose edge detail on 160x160 YOLO11s-seg masks; verify mask IoU vs. tight bboxes.",
    },
    "ID Card": {
        "target_initial_images": "200-300",
        "scenarios": [
            "Dummy/fictional ID cards and generic access cards only (NEVER real personal IDs)",
            "Different colours, orientations, held in hand and placed on surfaces",
        ],
        "hard_negatives": ["paper sheets", "photographs", "credit cards", "rectangular packaging"],
        "format_note": "Rigid rectangular geometry works well with both bbox and polygon segmentation.",
    },
    "Wallet / Small Purse": {
        "target_initial_images": "200-300",
        "scenarios": [
            "Open and closed wallets and coin purses",
            "Different materials, colours, shapes, and backgrounds",
        ],
        "hard_negatives": ["mobile phones", "pouches", "small bags", "phone cases"],
        "format_note": "Works well with both bbox and polygon segmentation.",
    },
    "Coin": {
        "target_initial_images": "200-300",
        "scenarios": [
            "Individual coins and multiple coins in one frame",
            "Different denominations, orientations, overlapping and partially occluded coins",
        ],
        "hard_negatives": ["buttons", "washers", "bottle caps", "circular tokens"],
        "format_note": "Tiny coins (<24px at 640px) have coarse 160x160 seg masks; box detection or higher imgsz may outperform seg.",
    },
}

# Stage 2 physical material classes
MATERIAL_CLASSES: List[str] = [
    "Plastic",
    "Metal",
    "Glass",
    "Paper",
    "Cardboard",
    "Organic",
    "Mixed Material",
    "Unknown",
]
MATERIAL_CLASS_TO_ID: Dict[str, int] = {name: idx for idx, name in enumerate(MATERIAL_CLASSES)}

# Objects belonging to the E-waste recycling stream regardless of outer casing material
EWASTE_OBJECTS = {
    "Mobile phone",
    "Circuit board",
    "Charger",
    "USB cable",
    "Battery",
}

# Verified source dataset metadata (licenses, annotation formats, approximate download sizes)
DATASET_SOURCES = {
    "taco": {
        "name": "TACO (Trash Annotations in Context)",
        "license": "CC BY 4.0",
        "annotations": "COCO JSON (bounding boxes + polygon segmentation masks)",
        "images_count": 1500,
        "annotations_count": 4784,
        "approx_size_gb": "1.1 - 2.4 GB",
        "usable_for_stage1_seg": True,
        "usable_for_stage2_crops": True,
    },
    "open_images_v7": {
        "name": "Open Images V7 (filtered class subset)",
        "license": "CC BY 4.0 (annotations/masks) / CC BY 2.0 (Flickr images)",
        "annotations": "Bounding boxes (600/601 classes) + instance masks (subset of classes)",
        "approx_size_gb": "561 GB full; ~2 - 6 GB for filtered class subset via FiftyOne",
        "usable_for_stage1_seg": True,
        "usable_for_stage2_crops": True,
    },
    "lvis_v1": {
        "name": "LVIS v1 (Large Vocabulary Instance Segmentation)",
        "license": "CC BY 4.0 (annotations) / COCO Flickr terms (images)",
        "annotations": "COCO-style JSON (bounding boxes + polygon segmentation masks, 1,203 classes)",
        "approx_size_gb": "~1 GB annotations + ~18 GB train / ~1 GB val COCO 2017 images",
        "usable_for_stage1_seg": True,
        "usable_for_stage2_crops": True,
    },
    "trashnet": {
        "name": "TrashNet (Gary Thung)",
        "license": "MIT",
        "annotations": "Image-level labels only (2,527 images, NO bounding boxes or masks)",
        "approx_size_gb": "~0.04 GB (42 MB)",
        "usable_for_stage1_seg": False,
        "usable_for_stage2_crops": True,
    },
    "custom_webcam": {
        "name": "ScrapEase Custom Webcam Captures",
        "license": "Owned (internal)",
        "annotations": "Session-grouped frames + polygon/bbox annotations",
        "approx_size_gb": "< 0.5 GB",
        "usable_for_stage1_seg": True,
        "usable_for_stage2_crops": True,
    },
}

# TACO (60 categories) -> Stage 1 Object Class
TACO_TO_OBJECT: Dict[str, str] = {
    "Clear plastic bottle": "Bottle",
    "Other plastic bottle": "Bottle",
    "Glass bottle": "Bottle",
    "Drink can": "Metal can",
    "Food can": "Metal can",
    "Aerosol": "Metal can",
    "Corrugated carton": "Cardboard box",
    "Other carton": "Cardboard box",
    "Egg carton": "Cardboard box",
    "Drink carton": "Cardboard box",
    "Meal carton": "Cardboard box",
    "Pizza box": "Cardboard box",
    "Paper": "Paper sheet",
    "Normal paper": "Paper sheet",
    "Magazine paper": "Newspaper",
    "Battery": "Battery",
}

# TACO (60 categories) -> Stage 2 Physical Material Class
TACO_TO_MATERIAL: Dict[str, str] = {
    "Clear plastic bottle": "Plastic",
    "Other plastic bottle": "Plastic",
    "Plastic bottle cap": "Plastic",
    "Plastic film": "Plastic",
    "Single-use carrier bag": "Plastic",
    "Polypropylene bag": "Plastic",
    "Other plastic wrapper": "Plastic",
    "Plastic container": "Plastic",
    "Disposable plastic cup": "Plastic",
    "Plastic lid": "Plastic",
    "Plastic straw": "Plastic",
    "Plastic utensils": "Plastic",
    "Styrofoam piece": "Plastic",
    "Drink can": "Metal",
    "Food can": "Metal",
    "Aerosol": "Metal",
    "Aluminium foil": "Metal",
    "Metal bottle cap": "Metal",
    "Metal lid": "Metal",
    "Scrap metal": "Metal",
    "Glass bottle": "Glass",
    "Glass jar": "Glass",
    "Glass cup": "Glass",
    "Broken glass": "Glass",
    "Normal paper": "Paper",
    "Magazine paper": "Paper",
    "Paper bag": "Paper",
    "Paper cup": "Paper",
    "Tissues": "Paper",
    "Wrapping paper": "Paper",
    "Corrugated carton": "Cardboard",
    "Other carton": "Cardboard",
    "Egg carton": "Cardboard",
    "Pizza box": "Cardboard",
    "Drink carton": "Mixed Material",
    "Food waste": "Organic",
    "Battery": "Mixed Material",
}

# Open Images V7 (verified 601 boxable classes) -> Stage 1 Object Class
OPEN_IMAGES_TO_OBJECT: Dict[str, str] = {
    "Pen": "Pen",
    "Bottle": "Bottle",
    "Tin can": "Metal can",
    "Mobile phone": "Mobile phone",
    "Box": "Cardboard box",
    # Note: Bracelet, Pencil, Circuit board, Charger, USB cable, Battery, Newspaper
    # are NOT in Open Images V7's 601 boxable classes.
}

# LVIS v1 (1,203 instance segmentation classes) -> Stage 1 Object Class
LVIS_TO_OBJECT: Dict[str, str] = {
    "bracelet": "Bracelet",
    "pen": "Pen",
    "pencil": "Pencil",
    "bottle": "Bottle",
    "can": "Metal can",
    "cellular_telephone": "Mobile phone",
    "battery": "Battery",
    "carton": "Cardboard box",
    "newspaper": "Newspaper",
}

# TrashNet (6 classification-only classes) -> Stage 2 Physical Material Class
TRASHNET_TO_MATERIAL: Dict[str, str] = {
    "plastic": "Plastic",
    "metal": "Metal",
    "glass": "Glass",
    "paper": "Paper",
    "cardboard": "Cardboard",
    # 'trash' is excluded or mapped to Unknown after inspection
    "trash": "Unknown",
}
