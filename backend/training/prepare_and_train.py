"""
Phase 1 Dataset Verification, Deduplication & Split Pipeline for ScrapEase.

Strictly separates:
  1. Stage 1 Object Detection + Segmentation Dataset -> backend/datasets/objects/
  2. Stage 2 Material Classification Dataset       -> backend/datasets/materials/

Leakage Prevention:
  - Perceptual dHash deduplication removes near-duplicate frames (hamming <= 5).
  - Splitting (75% train / 15% val / 10% test) is grouped strictly by capture session ID
    so consecutive frames from the same video/session never appear across splits.

Note: Training is intentionally NOT executed in Phase 1.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_config import (  # noqa: E402
    DATASET_SOURCES,
    MATERIAL_CLASSES,
    OBJECT_CLASS_TO_ID,
    OBJECT_CLASSES,
)

DATASETS_ROOT = Path(__file__).resolve().parent.parent / "datasets"


def compute_dhash(image_path: Path, hash_size: int = 8) -> int:
    """Computes 64-bit difference hash (dHash) using OpenCV for near-duplicate detection."""
    img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"Unable to read image: {image_path}")
    resized = cv2.resize(img, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = diff.flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(bool(b))
    return val


def hamming_distance(h1: int, h2: int) -> int:
    return (h1 ^ h2).bit_count()


def deduplicate_by_dhash(
    items: List[Tuple[Path, str]],
    max_hamming: int = 5,
) -> Tuple[List[Tuple[Path, str]], int]:
    """Removes near-duplicate images within a dataset while preserving first occurrence."""
    kept: List[Tuple[Path, str]] = []
    seen_hashes: List[int] = []
    removed = 0

    for img_path, session_id in items:
        h = compute_dhash(img_path)
        if any(hamming_distance(h, prev) <= max_hamming for prev in seen_hashes):
            removed += 1
            continue
        seen_hashes.append(h)
        kept.append((img_path, session_id))

    return kept, removed


def split_sessions(
    session_ids: List[str],
    train_ratio: float = 0.75,
    val_ratio: float = 0.15,
    seed: int = 42,
) -> Dict[str, str]:
    """Assigns entire sessions to train/val/test to prevent frame-level data leakage."""
    unique = sorted(set(session_ids))
    rng = random.Random(seed)
    rng.shuffle(unique)

    n = len(unique)
    if n == 1:
        return {unique[0]: "train"}
    if n == 2:
        return {unique[0]: "train", unique[1]: "val"}

    n_train = max(1, int(round(n * train_ratio)))
    n_val = max(1, int(round(n * val_ratio)))
    if n_train + n_val >= n:
        n_train = max(1, n - 2)
        n_val = 1

    mapping: Dict[str, str] = {}
    for idx, sess in enumerate(unique):
        if idx < n_train:
            mapping[sess] = "train"
        elif idx < n_train + n_val:
            mapping[sess] = "val"
        else:
            mapping[sess] = "test"
    return mapping


def prepare_objects_dataset(raw_dir: Path, out_dir: Path, label_mode: str = "seg") -> dict:
    """
    Prepares YOLO11-seg (or bbox) object detection dataset from annotated YOLO-format folders:
      raw_dir/<source_or_session>/images/*.jpg + labels/*.txt + classes.txt

    Validates:
      - Non-corrupt images (cv2.imread)
      - Valid class IDs and normalized [0..1] coordinates
      - No empty or invalid label files
      - Strict format consistency (never silently mixes bbox-only and polygon-seg formats)
      - Reports both unique_image_counts and instance_counts per class
    """
    for split in ("train", "val", "test"):
        (out_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (out_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

    candidates: List[Tuple[Path, Path, Dict[int, int], str]] = []
    instance_counts = {c: 0 for c in OBJECT_CLASSES}
    unique_image_counts = {c: 0 for c in OBJECT_CLASSES}
    bbox_count = 0
    seg_polygon_count = 0
    corrupt_images = 0
    empty_or_invalid_labels = 0
    skipped_format_mismatch = 0

    if raw_dir.exists():
        for ds_dir in sorted(raw_dir.iterdir()):
            if not ds_dir.is_dir():
                continue
            classes_file = ds_dir / "classes.txt"
            img_dir = ds_dir / "images"
            lbl_dir = ds_dir / "labels"
            if not (classes_file.exists() and img_dir.exists() and lbl_dir.exists()):
                continue

            src_names = [l.strip() for l in classes_file.read_text().splitlines() if l.strip()]
            id_remap: Dict[int, int] = {}
            for src_idx, name in enumerate(src_names):
                if name in OBJECT_CLASS_TO_ID:
                    id_remap[src_idx] = OBJECT_CLASS_TO_ID[name]

            for img_path in sorted(img_dir.iterdir()):
                if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                    continue
                lbl_path = lbl_dir / f"{img_path.stem}.txt"
                if lbl_path.exists():
                    # Infer session prefix from filename (e.g. batch_1_00001.jpg -> taco_batch_1, or s0_0001.jpg -> s0)
                    parts_stem = img_path.stem.split('_')
                    sess_key = '_'.join(parts_stem[:2]) if len(parts_stem) >= 3 else parts_stem[0]
                    session_id = f"{ds_dir.name}_{sess_key}"
                    candidates.append((img_path, lbl_path, id_remap, session_id))

    dedup_pairs, dup_removed = deduplicate_by_dhash([(c[0], c[3]) for c in candidates])
    kept_set = {p for p, _ in dedup_pairs}
    filtered = [c for c in candidates if c[0] in kept_set]

    sess_map = split_sessions([c[3] for c in filtered]) if filtered else {}
    split_counts = {"train": 0, "val": 0, "test": 0}

    for idx, (img_path, lbl_path, id_remap, sess_id) in enumerate(filtered):
        im_check = cv2.imread(str(img_path))
        if im_check is None:
            corrupt_images += 1
            continue

        split = sess_map[sess_id]
        remapped_lines: List[str] = []
        image_classes_seen = set()

        for raw_line in lbl_path.read_text().splitlines():
            parts = raw_line.strip().split()
            if len(parts) < 5:
                empty_or_invalid_labels += 1
                continue
            try:
                src_cls = int(parts[0])
                coords = [float(x) for x in parts[1:]]
            except ValueError:
                empty_or_invalid_labels += 1
                continue

            if src_cls not in id_remap:
                continue
            if any(v < 0.0 or v > 1.0 for v in coords):
                empty_or_invalid_labels += 1
                continue

            is_bbox = len(parts) == 5
            is_poly = len(parts) >= 7 and len(coords) % 2 == 0
            if not (is_bbox or is_poly):
                empty_or_invalid_labels += 1
                continue

            # Do not silently mix incompatible bbox and segmentation polygon formats
            if label_mode == "seg" and is_bbox:
                skipped_format_mismatch += 1
                continue
            if label_mode == "bbox" and is_poly:
                # Explicitly convert polygon to tight bbox ONLY when label_mode == "bbox"
                xs = coords[0::2]
                ys = coords[1::2]
                x1, x2 = min(xs), max(xs)
                y1, y2 = min(ys), max(ys)
                coords = [(x1 + x2) / 2.0, (y1 + y2) / 2.0, x2 - x1, y2 - y1]
                is_bbox = True
                is_poly = False

            dst_cls = id_remap[src_cls]
            cls_name = OBJECT_CLASSES[dst_cls]
            instance_counts[cls_name] += 1
            image_classes_seen.add(cls_name)
            if is_bbox:
                bbox_count += 1
            else:
                seg_polygon_count += 1
            remapped_lines.append(f"{dst_cls} " + " ".join(f"{v:.6f}" for v in coords))

        if not remapped_lines:
            empty_or_invalid_labels += 1
            continue

        for cls_name in image_classes_seen:
            unique_image_counts[cls_name] += 1

        stem = f"{split}_{idx:06d}"
        shutil.copy2(img_path, out_dir / "images" / split / f"{stem}{img_path.suffix.lower()}")
        (out_dir / "labels" / split / f"{stem}.txt").write_text("\n".join(remapped_lines))
        split_counts[split] += 1

    yaml_path = out_dir / "data.yaml"
    names_block = "\n".join(f"  {i}: {name}" for i, name in enumerate(OBJECT_CLASSES))
    yaml_path.write_text(
        f"path: {out_dir.resolve()}\n"
        f"train: images/train\n"
        f"val: images/val\n"
        f"test: images/test\n"
        f"names:\n{names_block}\n"
    )

    return {
        "data_yaml": str(yaml_path),
        "label_mode": label_mode,
        "images_kept": sum(split_counts.values()),
        "duplicates_removed": dup_removed,
        "corrupt_images": corrupt_images,
        "empty_or_invalid_labels": empty_or_invalid_labels,
        "skipped_format_mismatch": skipped_format_mismatch,
        "splits": split_counts,
        "bbox_annotations": bbox_count,
        "seg_polygon_annotations": seg_polygon_count,
        "unique_image_counts": unique_image_counts,
        "instance_counts": instance_counts,
    }


def prepare_materials_dataset(raw_dir: Path, out_dir: Path) -> dict:
    """
    Prepares Stage 2 ImageFolder material dataset from session-grouped crops:
      raw_dir/<material_class>/<session_id>/*.jpg
    """
    for split in ("train", "val", "test"):
        for mat in MATERIAL_CLASSES:
            (out_dir / split / mat.replace("/", "_")).mkdir(parents=True, exist_ok=True)

    by_material: Dict[str, List[Tuple[Path, str]]] = defaultdict(list)
    if raw_dir.exists():
        for mat in MATERIAL_CLASSES:
            mat_dir = raw_dir / mat.replace("/", "_")
            if not mat_dir.is_dir():
                continue
            for img_path in sorted(mat_dir.rglob("*.jpg")) + sorted(mat_dir.rglob("*.png")):
                session_id = img_path.parent.name
                by_material[mat].append((img_path, session_id))

    summary_counts = {mat: 0 for mat in MATERIAL_CLASSES}
    split_counts = {"train": 0, "val": 0, "test": 0}
    total_dups = 0

    for mat, items in by_material.items():
        deduped, dups = deduplicate_by_dhash(items)
        total_dups += dups
        if not deduped:
            continue
        sess_map = split_sessions([s for _, s in deduped])
        for idx, (img_path, sess_id) in enumerate(deduped):
            split = sess_map[sess_id]
            dst = out_dir / split / mat.replace("/", "_") / f"{sess_id}_{idx:05d}{img_path.suffix.lower()}"
            shutil.copy2(img_path, dst)
            summary_counts[mat] += 1
            split_counts[split] += 1

    return {
        "out_dir": str(out_dir),
        "images_kept": sum(split_counts.values()),
        "duplicates_removed": total_dups,
        "splits": split_counts,
        "class_counts": summary_counts,
    }


def print_phase1_report() -> None:
    report = {
        "phase": "Phase 1 - Dataset Verification & Preparation",
        "object_classes_count": len(OBJECT_CLASSES),
        "object_classes": OBJECT_CLASSES,
        "material_classes_count": len(MATERIAL_CLASSES),
        "material_classes": MATERIAL_CLASSES,
        "public_sources": DATASET_SOURCES,
    }
    print(json.dumps(report, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="ScrapEase Phase 1 Dataset Preparation & Verification")
    parser.add_argument("--report", action="store_true", help="Print verified dataset source report")
    parser.add_argument("--prepare-objects", action="store_true", help="Prepare Stage 1 objects dataset")
    parser.add_argument("--label-mode", default="seg", choices=["seg", "bbox"], help="Enforce seg polygons or bbox format")
    parser.add_argument("--prepare-materials", action="store_true", help="Prepare Stage 2 materials dataset")
    parser.add_argument("--objects-raw", type=Path, default=DATASETS_ROOT / "raw_objects")
    parser.add_argument("--objects-out", type=Path, default=DATASETS_ROOT / "objects")
    parser.add_argument("--materials-raw", type=Path, default=DATASETS_ROOT / "raw_materials")
    parser.add_argument("--materials-out", type=Path, default=DATASETS_ROOT / "materials")
    args = parser.parse_args()

    if args.report:
        print_phase1_report()
    if args.prepare_objects:
        res = prepare_objects_dataset(args.objects_raw, args.objects_out, label_mode=args.label_mode)
        print("Stage 1 Objects Prepared:", json.dumps(res, indent=2))
    if args.prepare_materials:
        res = prepare_materials_dataset(args.materials_raw, args.materials_out)
        print("Stage 2 Materials Prepared:", json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
