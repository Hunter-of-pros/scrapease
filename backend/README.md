# ScrapEase Real-Time YOLO11 Waste Detection Backend

## 1. Architecture
- `app/main.py`: FastAPI server (`/health`, `/api/v1/detect`, `/api/v1/reset-smoother`).
- `app/detector.py`: Singleton `WasteDetector` (YOLO11 + OpenCV frame decoding/resizing + NMS + IoU-based `TemporalSmoother` + low-confidence `Other/Unknown` fallback).
- `app/config.py`: Target 8-class list, confidence/NMS thresholds, and honest fallback configuration.
- `training/prepare_and_train.py`: Dataset merging, class remapping, train/val/test splitting, augmentation, YOLO11 fine-tuning, and test-set mAP/precision/recall evaluation.

## 2. Dataset Investigation & Class Mapping
A standard COCO-pretrained YOLO11 model cannot accurately distinguish waste materials (e.g., plastic vs. glass bottles, cardboard vs. paper, or e-waste components like PCBs/chargers). Fine-tune `backend/models/best.pt` using real-world object detection datasets:

| Dataset | Task Type | Key Classes | Notes / Compatibility |
|---|---|---|---|
| **TACO** (Trash Annotations in Context) | Object Detection (COCO bbox/segm) | Plastic bottle, film, aluminium can, carton, paper, glass bottle, cigarette, etc. | Best real-world cluttered background detection dataset; map 60 TACO categories into our 8 target classes. |
| **TrashNet** | Image Classification (single object, white background) | `glass`, `paper`, `cardboard`, `plastic`, `metal`, `trash` | **Classification only** (no bounding boxes). Do not mix directly into YOLO detection without bounding-box annotation, or use only for pre-training/validation. |
| **Roboflow Universe Waste & E-Waste** | Object Detection (YOLO bbox) | `e-waste`, `pcb`, `battery`, `cable`, `organic`, `plastic`, `metal`, `cardboard` | Essential for **E-waste** and **Organic** classes missing from TACO/TrashNet. Verify license and inspect labels before merging. |

## 3. Model Selection (YOLO11n vs YOLO11s vs YOLO11m)
- **YOLO11s (default)**: Best balance of real-time webcam FPS and small-object accuracy (caps, cables, labels) on Apple Silicon MPS / GPU.
- **YOLO11n**: Fastest on CPU-only machines; lower recall on cluttered multi-object scenes.
- **YOLO11m**: Highest mAP on dense/overlapping waste; slower on CPU. Switch via `YOLO_VARIANT=yolo11n` or `yolo11m`.

## 4. Running Locally
```bash
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
