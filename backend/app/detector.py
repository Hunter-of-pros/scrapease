from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
from ultralytics import YOLO, YOLOE

from .config import (
    CONFIDENCE_THRESHOLD,
    CUSTOM_MODEL_PATH,
    IGNORED_COCO_CLASSES,
    INFERENCE_IMAGE_SIZE,
    IOU_NMS_THRESHOLD,
    OBJECT_DETECTION_CLASSES,
    OBJECT_MATERIAL_HINTS,
    SMOOTHING_IOU_MATCH,
    SMOOTHING_MAX_AGE_SECONDS,
    SMOOTHING_WINDOW_FRAMES,
    UNKNOWN_MESSAGE,
    WASTE_CATEGORIES,
    YOLOE_PROPOSAL_FLOOR,
    YOLOE_VARIANT,
    YOLO_PROPOSAL_FLOOR,
    YOLO_PROPOSAL_VARIANT,
    YOLO_VARIANT,
)
from .material_classifier import ClipMaterialClassifier


def compute_iou(box_a: Tuple[float, float, float, float], box_b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def normalize_lighting_if_needed(frame_bgr: np.ndarray) -> np.ndarray:
    """Applies gentle CLAHE on luminance channel under low/uneven lighting."""
    lab = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    mean_l = float(np.mean(l_chan))
    if mean_l < 95.0 or float(np.std(l_chan)) < 32.0:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l_chan = clahe.apply(l_chan)
        return cv2.cvtColor(cv2.merge((l_chan, a_chan, b_chan)), cv2.COLOR_LAB2BGR)
    return frame_bgr


def format_object_name(raw_label: str, category: str) -> str:
    clean = raw_label.strip().lower()
    if clean in {"mobile phone", "cell phone", "smartphone"}:
        return "Mobile Phone"
    if clean == "bottle":
        if category == "Plastic":
            return "Plastic Bottle"
        if category == "Glass":
            return "Glass Bottle"
        if category == "Metal":
            return "Metal Bottle"
        return "Bottle"
    if clean in {"can", "metal can", "tin can"}:
        return "Metal Can"
    if clean == "usb cable":
        return "USB Cable"
    if clean == "id card":
        return "ID Card"
    return raw_label.strip().title()


@dataclass
class TrackedBox:
    track_id: int
    box: Tuple[float, float, float, float]
    history_objects: deque = field(default_factory=lambda: deque(maxlen=SMOOTHING_WINDOW_FRAMES))
    history_categories: deque = field(default_factory=lambda: deque(maxlen=SMOOTHING_WINDOW_FRAMES))
    history_confs: deque = field(default_factory=lambda: deque(maxlen=SMOOTHING_WINDOW_FRAMES))
    last_seen: float = field(default_factory=time.time)


class TemporalSmoother:
    """Confidence-weighted temporal smoothing & persistent ID tracking across frames."""

    def __init__(self) -> None:
        self._sessions: Dict[str, List[TrackedBox]] = {}
        self._next_ids: Dict[str, int] = {}
        self._lock = threading.Lock()

    def reset(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
            self._next_ids.pop(session_id, None)

    def smooth(self, session_id: str, raw_detections: List[dict]) -> List[dict]:
        now = time.time()
        with self._lock:
            tracks = self._sessions.get(session_id, [])
            tracks = [t for t in tracks if (now - t.last_seen) <= SMOOTHING_MAX_AGE_SECONDS]
            next_id = self._next_ids.get(session_id, 1)

            used_track_indices = set()
            smoothed_results = []

            for det in raw_detections:
                box = tuple(det["bbox"])
                best_idx = -1
                best_iou = SMOOTHING_IOU_MATCH

                for idx, trk in enumerate(tracks):
                    if idx in used_track_indices:
                        continue
                    iou = compute_iou(box, trk.box)
                    if iou >= best_iou:
                        best_iou = iou
                        best_idx = idx

                if best_idx >= 0:
                    trk = tracks[best_idx]
                    used_track_indices.add(best_idx)
                    alpha = 0.65
                    trk.box = tuple(
                        alpha * b + (1.0 - alpha) * prev for b, prev in zip(box, trk.box)
                    )  # type: ignore[assignment]
                    trk.history_objects.append(det["raw_label"])
                    trk.history_categories.append(det["category"])
                    trk.history_confs.append(det["confidence"])
                    trk.last_seen = now
                else:
                    trk = TrackedBox(track_id=next_id, box=box, last_seen=now)
                    next_id += 1
                    trk.history_objects.append(det["raw_label"])
                    trk.history_categories.append(det["category"])
                    trk.history_confs.append(det["confidence"])
                    tracks.append(trk)
                    used_track_indices.add(len(tracks) - 1)

                obj_scores: Dict[str, float] = defaultdict(float)
                cat_scores: Dict[str, float] = defaultdict(float)
                for obj, cat, c in zip(trk.history_objects, trk.history_categories, trk.history_confs):
                    obj_scores[obj] += float(c)
                    cat_scores[cat] += float(c)

                stable_raw_obj = max(obj_scores.items(), key=lambda kv: kv[1])[0]
                stable_category = max(cat_scores.items(), key=lambda kv: kv[1])[0]
                cat_confs = [
                    c for cat, c in zip(trk.history_categories, trk.history_confs) if cat == stable_category
                ]
                avg_conf = sum(cat_confs) / len(cat_confs) if cat_confs else det["confidence"]

                out = dict(det)
                out["track_id"] = trk.track_id
                out["bbox"] = [round(v, 4) for v in trk.box]
                out["raw_label"] = stable_raw_obj
                out["object_name"] = format_object_name(stable_raw_obj, stable_category)
                out["category"] = stable_category
                out["confidence"] = round(avg_conf, 4)
                out["message"] = UNKNOWN_MESSAGE if stable_category == "Other/Unknown" else None
                smoothed_results.append(out)

            self._sessions[session_id] = tracks
            self._next_ids[session_id] = next_id
            return smoothed_results


class WasteDetector:
    """
    Hybrid Dual-Proposal + OpenCLIP Verification Engine:
      Stage 1a: YOLOE-11s open-vocabulary proposals (bracelet, key, id card, wallet, coin, pen, etc.)
      Stage 1b: YOLO11m high-recall spatial proposals (bottles, phones, cans, etc.)
      Stage 2:  OpenCLIP ViT-B-32 single-pass object verification + material classification per crop.
    """

    def __init__(self) -> None:
        self.device = self._select_device()
        self.model_trained = CUSTOM_MODEL_PATH.exists()
        self.model_variant = YOLO_VARIANT

        if self.model_trained:
            self.model_path = str(CUSTOM_MODEL_PATH)
            self.model = YOLO(self.model_path)
            self.proposal_model: Optional[YOLO] = None
            self.clip_classifier: Optional[ClipMaterialClassifier] = None
            self.pipeline_mode = "fine_tuned_yolo11"
        else:
            self.model_path = YOLOE_VARIANT
            self.model = YOLOE(self.model_path)
            self.model.set_classes(
                OBJECT_DETECTION_CLASSES,
                self.model.get_text_pe(OBJECT_DETECTION_CLASSES),
            )
            self.proposal_model = YOLO(YOLO_PROPOSAL_VARIANT)
            self.clip_classifier = ClipMaterialClassifier(device=self.device)
            self.pipeline_mode = "yoloe11_plus_yolo11m_plus_openclip"

        self.smoother = TemporalSmoother()
        self._infer_lock = threading.Lock()

        dummy = np.zeros((320, 320, 3), dtype=np.uint8)
        self.model.predict(dummy, device=self.device, imgsz=320, conf=YOLOE_PROPOSAL_FLOOR, verbose=False)
        if self.proposal_model is not None:
            self.proposal_model.predict(dummy, device=self.device, imgsz=320, conf=YOLO_PROPOSAL_FLOOR, verbose=False)
        if self.clip_classifier is not None:
            self.clip_classifier.classify_crops([dummy], ["bottle"])

    @staticmethod
    def _select_device() -> str:
        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"

    def detect_frame(
        self,
        image_bytes: bytes,
        session_id: str = "default",
        conf_threshold: float = CONFIDENCE_THRESHOLD,
    ) -> dict:
        t0 = time.perf_counter()

        np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("Invalid image frame; failed to decode JPEG/PNG.")

        orig_h, orig_w = frame.shape[:2]
        max_dim = max(orig_h, orig_w)
        if max_dim > INFERENCE_IMAGE_SIZE:
            scale = INFERENCE_IMAGE_SIZE / max_dim
            frame = cv2.resize(
                frame,
                (int(orig_w * scale), int(orig_h * scale)),
                interpolation=cv2.INTER_AREA,
            )

        frame = normalize_lighting_if_needed(frame)
        proc_h, proc_w = frame.shape[:2]

        with self._infer_lock:
            yoloe_res = self.model.predict(
                frame,
                device=self.device,
                imgsz=INFERENCE_IMAGE_SIZE,
                conf=YOLOE_PROPOSAL_FLOOR,
                iou=IOU_NMS_THRESHOLD,
                agnostic_nms=True,
                max_det=25,
                verbose=False,
            )
            coco_res = (
                self.proposal_model.predict(
                    frame,
                    device=self.device,
                    imgsz=INFERENCE_IMAGE_SIZE,
                    conf=YOLO_PROPOSAL_FLOOR,
                    iou=IOU_NMS_THRESHOLD,
                    agnostic_nms=True,
                    max_det=25,
                    verbose=False,
                )
                if self.proposal_model is not None
                else None
            )

        # Collect and merge proposals via IoU deduplication
        raw_proposals: List[dict] = []

        def collect_from_result(res_list, source_tag: str, ignore_coco: bool) -> None:
            if not res_list:
                return
            res = res_list[0]
            names = res.names or {}
            boxes = res.boxes
            if boxes is None or len(boxes) == 0:
                return
            xyxy = boxes.xyxy.cpu().numpy()
            confs = boxes.conf.cpu().numpy()
            clss = boxes.cls.cpu().numpy()

            for (x1, y1, x2, y2), conf, cls_id in zip(xyxy, confs, clss):
                raw_label = str(names.get(int(cls_id), "object"))
                if ignore_coco and raw_label.lower().strip() in IGNORED_COCO_CLASSES:
                    continue
                ix1, iy1 = max(0, int(x1)), max(0, int(y1))
                ix2, iy2 = min(proc_w, int(x2)), min(proc_h, int(y2))
                if ix2 - ix1 < 12 or iy2 - iy1 < 12:
                    continue

                norm_box = (
                    max(0.0, min(1.0, float(x1) / proc_w)),
                    max(0.0, min(1.0, float(y1) / proc_h)),
                    max(0.0, min(1.0, float(x2) / proc_w)),
                    max(0.0, min(1.0, float(y2) / proc_h)),
                )
                raw_proposals.append(
                    {
                        "norm_box": norm_box,
                        "px_box": (ix1, iy1, ix2, iy2),
                        "raw_label": raw_label,
                        "conf": float(conf),
                        "source": source_tag,
                    }
                )

        collect_from_result(yoloe_res, "yoloe", ignore_coco=False)
        collect_from_result(coco_res, "yolo11m", ignore_coco=True)

        # Deduplicate overlapping boxes between YOLOE and YOLO11m,
        # but preserve any overlapping YOLOE open-vocab label hint so YOLO11m's
        # generic COCO classes (e.g. 'cup', 'bowl', 'clock') don't erase 'coin'/'key'/'wallet'
        merged_proposals: List[dict] = []
        for prop in sorted(raw_proposals, key=lambda p: p["conf"], reverse=True):
            overlapping = next(
                (kept for kept in merged_proposals if compute_iou(prop["norm_box"], kept["norm_box"]) >= 0.50),
                None,
            )
            if overlapping is not None:
                if prop["source"] == "yoloe" and overlapping["source"] == "yolo11m":
                    overlapping["yoloe_hint"] = prop["raw_label"]
                    overlapping["yoloe_hint_conf"] = prop["conf"]
                continue
            merged_proposals.append(prop)

        candidates: List[dict] = []
        crops_for_clip: List[np.ndarray] = []
        crop_labels: List[str] = []
        crop_sources: List[str] = []
        crop_candidate_indices: List[int] = []

        for prop in merged_proposals:
            ix1, iy1, ix2, iy2 = prop["px_box"]
            norm_box = list(prop["norm_box"])
            raw_label = prop["raw_label"]
            yolo_conf = prop["conf"]

            if self.model_trained:
                normalized = raw_label.strip()
                if yolo_conf < conf_threshold or normalized not in WASTE_CATEGORIES:
                    cat, msg = "Other/Unknown", UNKNOWN_MESSAGE
                elif normalized == "Other/Unknown":
                    cat, msg = "Other/Unknown", UNKNOWN_MESSAGE
                else:
                    cat, msg = normalized, None
                candidates.append(
                    {
                        "bbox": norm_box,
                        "raw_label": raw_label,
                        "object_confidence": round(yolo_conf, 4),
                        "category": cat,
                        "confidence": round(yolo_conf, 4),
                        "message": msg,
                    }
                )
            else:
                pad_x = int((ix2 - ix1) * 0.1)
                pad_y = int((iy2 - iy1) * 0.1)
                cx1, cy1 = max(0, ix1 - pad_x), max(0, iy1 - pad_y)
                cx2, cy2 = min(proc_w, ix2 + pad_x), min(proc_h, iy2 + pad_y)
                crop = frame[cy1:cy2, cx1:cx2]

                idx = len(candidates)
                candidates.append(
                    {
                        "bbox": norm_box,
                        "raw_label": raw_label,
                        "object_confidence": round(yolo_conf, 4),
                        "category": "Other/Unknown",
                        "confidence": round(yolo_conf, 4),
                        "message": UNKNOWN_MESSAGE,
                    }
                )
                crops_for_clip.append(crop)
                crop_labels.append(raw_label)
                crop_sources.append(prop["source"])
                crop_candidate_indices.append(idx)

        filtered_candidates: List[dict] = []
        if self.clip_classifier is not None and crops_for_clip:
            with self._infer_lock:
                clip_results = self.clip_classifier.classify_crops(crops_for_clip, crop_labels)

            for cand_idx, (clip_cat, clip_prob, clip_msg, clip_obj, clip_obj_prob) in zip(
                crop_candidate_indices, clip_results
            ):
                cand = candidates[cand_idx]
                src = crop_sources[crop_candidate_indices.index(cand_idx)]
                obj_conf = cand["object_confidence"]

                # Reject background/body-part false positives predicted by OpenCLIP
                is_bg_or_body = clip_obj in {
                    "background clutter or unidentifiable object",
                    "human hand, wrist, arm, or face",
                    "empty desk, table, wall, or clothing background",
                }
                if is_bg_or_body and clip_obj_prob >= 0.18:
                    continue
                if src == "yoloe" and obj_conf < 0.22 and clip_obj_prob < 0.20:
                    continue

                # Preserve high-confidence unambiguous COCO labels (bottle, cell phone, laptop, etc.),
                # but allow OpenCLIP / YOLOE hint to override ambiguous COCO shapes like cup/bowl/clock/frisbee
                # (which COCO frequently predicts on coins, lids, keys, and cans).
                strict_coco_objects = {
                    "bottle", "cell phone", "laptop", "keyboard", "mouse",
                    "book", "scissors", "apple", "banana", "orange", "broccoli", "carrot",
                }
                yoloe_hint = next(
                    (p.get("yoloe_hint") for p in merged_proposals if list(p["norm_box"]) == cand["bbox"]),
                    None,
                )
                raw_lower_init = cand["raw_label"].lower().strip()
                if src == "yolo11m" and raw_lower_init not in strict_coco_objects:
                    if yoloe_hint and clip_obj == yoloe_hint and clip_obj_prob >= 0.22:
                        cand["raw_label"] = yoloe_hint
                        cand["object_confidence"] = round(max(obj_conf * 0.7, clip_obj_prob), 4)
                    elif not is_bg_or_body and clip_obj_prob >= 0.28:
                        cand["raw_label"] = clip_obj
                        cand["object_confidence"] = round(max(obj_conf * 0.7, clip_obj_prob), 4)
                    else:
                        # Ambiguous COCO shape with no confident OpenCLIP object match -> drop noise
                        continue
                elif src == "yoloe" and not is_bg_or_body and obj_conf < 0.24 and clip_obj_prob >= 0.35:
                    cand["raw_label"] = clip_obj
                    cand["object_confidence"] = round(clip_obj_prob, 4)

                raw_lower = cand["raw_label"].lower().strip()
                hint_cat = OBJECT_MATERIAL_HINTS.get(raw_lower)
                effective_obj_conf = cand["object_confidence"]

                if clip_cat != "Other/Unknown":
                    combined_conf = min(0.99, 0.40 * effective_obj_conf + 0.60 * clip_prob)
                    if combined_conf < conf_threshold:
                        cand["category"] = "Other/Unknown"
                        cand["confidence"] = round(combined_conf, 4)
                        cand["message"] = UNKNOWN_MESSAGE
                    else:
                        cand["category"] = clip_cat
                        cand["confidence"] = round(combined_conf, 4)
                        cand["message"] = clip_msg
                elif hint_cat and effective_obj_conf >= conf_threshold:
                    cand["category"] = hint_cat
                    cand["confidence"] = round(effective_obj_conf * 0.85, 4)
                    cand["message"] = None
                else:
                    cand["category"] = "Other/Unknown"
                    cand["confidence"] = round(min(effective_obj_conf, clip_prob), 4)
                    cand["message"] = UNKNOWN_MESSAGE

                filtered_candidates.append(cand)
        else:
            filtered_candidates = candidates

        detections = self.smoother.smooth(session_id, filtered_candidates)

        category_counts = {cat: 0 for cat in WASTE_CATEGORIES}
        for d in detections:
            cat = d["category"]
            if cat in category_counts:
                category_counts[cat] += 1
            else:
                category_counts["Other/Unknown"] += 1

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        return {
            "detections": detections,
            "total_objects": len(detections),
            "category_counts": category_counts,
            "inference_ms": elapsed_ms,
            "model_variant": self.model_variant,
            "model_trained": self.model_trained,
            "pipeline_mode": self.pipeline_mode,
            "device": self.device,
        }
