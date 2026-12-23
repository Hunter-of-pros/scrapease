"""
Local Webcam Data Capture Helper for ScrapEase Phase 1.

Collects real webcam images and short burst clips organized by:
  backend/datasets/custom/raw/<object_class>/<session_id>/

Controls (Interactive Mode):
  SPACE : Capture single still frame
  R     : Toggle continuous burst/clip capture (2 FPS)
  N     : Cycle to next object class
  M     : Cycle to next material class
  Q/ESC : Quit and save session manifest

Headless Test Mode (for automated verification without GUI):
  python backend/training/capture_helper.py --headless-test
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_config import MATERIAL_CLASSES, NEW_CLASS_COLLECTION_GUIDANCE, OBJECT_CLASSES  # noqa: E402

DEFAULT_RAW_DIR = Path(__file__).resolve().parent.parent / "datasets" / "custom" / "raw"


def save_capture(
    frame: np.ndarray,
    out_root: Path,
    object_class: str,
    material_class: str,
    session_id: str,
    frame_idx: int,
    lighting_note: str = "",
    is_hard_negative: bool = False,
    confused_with: str = "",
) -> Path:
    safe_obj = object_class.replace("/", "_").replace(" ", "_")
    session_dir = out_root / safe_obj / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    img_name = f"{safe_obj}_{session_id}_{frame_idx:04d}.jpg"
    img_path = session_dir / img_name
    cv2.imwrite(str(img_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])

    manifest_path = session_dir / "session_manifest.jsonl"
    record = {
        "file": img_name,
        "object_class": object_class,
        "material_class": material_class,
        "session_id": session_id,
        "lighting_note": lighting_note,
        "is_hard_negative": is_hard_negative,
        "confused_with": confused_with,
        "annotated": False,  # Raw capture only; must be bbox/polygon-annotated before training
        "width": int(frame.shape[1]),
        "height": int(frame.shape[0]),
        "captured_at": ts,
    }
    with manifest_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

    return img_path


def run_interactive_capture(
    out_root: Path,
    initial_object: str,
    initial_material: str,
    session_id: str,
    camera_index: int,
    lighting_note: str,
    burst_fps: float,
    is_hard_negative: bool = False,
    confused_with: str = "",
) -> None:
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open webcam at index {camera_index}.")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    obj_idx = OBJECT_CLASSES.index(initial_object)
    mat_idx = MATERIAL_CLASSES.index(initial_material)
    frame_idx = 1
    recording_burst = False
    last_burst_ts = 0.0
    burst_interval = 1.0 / max(0.5, burst_fps)

    print("ScrapEase Capture Helper started. Keys: [SPACE]=snap [R]=burst [N]=next object [M]=next material [Q]=quit")
    print("NOTE: Saving an image records a raw capture (annotated=False); annotate bboxes/polygons before training.")
    if initial_object in NEW_CLASS_COLLECTION_GUIDANCE:
        g = NEW_CLASS_COLLECTION_GUIDANCE[initial_object]
        print(f"Guidance for {initial_object} (target {g['target_initial_images']} imgs): {g['scenarios']}")
        print(f"Hard-negatives to also collect: {g['hard_negatives']}")
    if initial_object == "ID Card":
        print("PRIVACY WARNING: Use dummy/fictional ID cards ONLY. Never capture real personal identity documents.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            obj_name = OBJECT_CLASSES[obj_idx]
            mat_name = MATERIAL_CLASSES[mat_idx]

            now = time.time()
            if recording_burst and (now - last_burst_ts) >= burst_interval:
                saved = save_capture(
                    frame, out_root, obj_name, mat_name, session_id, frame_idx, lighting_note, is_hard_negative, confused_with
                )
                print(f"[BURST] Saved {saved.name}")
                frame_idx += 1
                last_burst_ts = now

            preview = frame.copy()
            cv2.rectangle(preview, (10, 10), (760, 95), (15, 23, 42), -1)
            status_txt = "RECORDING BURST" if recording_burst else "READY"
            cv2.putText(
                preview,
                f"Object: {obj_name} | Material: {mat_name} | Session: {session_id}",
                (22, 42),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (255, 255, 255),
                2,
            )
            cv2.putText(
                preview,
                f"Saved: {frame_idx - 1} | Status: {status_txt} | [SPACE] Snap [R] Burst [N/M] Class [Q] Quit",
                (22, 76),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (52, 211, 153) if recording_burst else (203, 213, 225),
                1,
            )
            cv2.imshow("ScrapEase Phase 1 Capture Helper", preview)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord(" "):
                saved = save_capture(
                    frame, out_root, obj_name, mat_name, session_id, frame_idx, lighting_note, is_hard_negative, confused_with
                )
                print(f"[SNAP] Saved {saved}")
                frame_idx += 1
            elif key in (ord("r"), ord("R")):
                recording_burst = not recording_burst
            elif key in (ord("n"), ord("N")):
                obj_idx = (obj_idx + 1) % len(OBJECT_CLASSES)
            elif key in (ord("m"), ord("M")):
                mat_idx = (mat_idx + 1) % len(MATERIAL_CLASSES)
    finally:
        cap.release()
        cv2.destroyAllWindows()


def run_headless_test(out_root: Path) -> None:
    """Verifies save_capture + manifest writing without requiring a physical camera GUI."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        dummy = np.full((480, 640, 3), 180, dtype=np.uint8)
        p = save_capture(dummy, tmp_path, "Bracelet", "Metal", "verify_session", 1, "indoor_test")
        manifest = p.parent / "session_manifest.jsonl"
        assert p.exists() and manifest.exists(), "Capture output or manifest missing"
        rec = json.loads(manifest.read_text().strip())
        assert rec["object_class"] == "Bracelet" and rec["material_class"] == "Metal"
        print("capture_helper headless self-test PASSED:", rec)


def main() -> None:
    parser = argparse.ArgumentParser(description="ScrapEase Phase 1 Webcam Data Capture Helper")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--object", default="Bracelet", choices=OBJECT_CLASSES)
    parser.add_argument("--material", default="Metal", choices=MATERIAL_CLASSES)
    parser.add_argument("--session", default=datetime.now().strftime("sess_%Y%m%d_%H%M"))
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--lighting", default="indoor_desk")
    parser.add_argument("--burst-fps", type=float, default=2.0)
    parser.add_argument("--hard-negative", action="store_true", help="Mark captures as hard-negative examples")
    parser.add_argument("--confused-with", default="", help="Target class this hard-negative resembles (e.g. Coin)")
    parser.add_argument("--headless-test", action="store_true")
    args = parser.parse_args()

    if args.headless_test:
        run_headless_test(args.out_dir)
        return

    run_interactive_capture(
        out_root=args.out_dir,
        initial_object=args.object,
        initial_material=args.material,
        session_id=args.session,
        camera_index=args.camera,
        lighting_note=args.lighting,
        burst_fps=args.burst_fps,
        is_hard_negative=args.hard_negative,
        confused_with=args.confused_with,
    )


if __name__ == "__main__":
    main()
