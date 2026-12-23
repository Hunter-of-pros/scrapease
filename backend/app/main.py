from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .config import (
    CONFIDENCE_THRESHOLD,
    CUSTOM_MODEL_PATH,
    WASTE_CATEGORIES,
    YOLO_VARIANT,
)
from .detector import WasteDetector

logger = logging.getLogger("scrapease.yolo")
detector: Optional[WasteDetector] = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global detector
    logger.info("Loading YOLO11 detector (variant=%s)...", YOLO_VARIANT)
    detector = WasteDetector()
    logger.info(
        "YOLO11 ready on device=%s (trained_model=%s)",
        detector.device,
        detector.model_trained,
    )
    yield
    detector = None


app = FastAPI(
    title="ScrapEase Real-Time YOLO11 Waste Detection API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    if detector is None:
        return {"status": "starting", "model_loaded": False}
    return {
        "status": "ok",
        "model_loaded": True,
        "model_variant": detector.model_variant,
        "model_trained": detector.model_trained,
        "pipeline_mode": detector.pipeline_mode,
        "model_path": str(CUSTOM_MODEL_PATH) if detector.model_trained else f"{detector.model_path} + OpenCLIP ViT-B-32",
        "device": detector.device,
        "categories": WASTE_CATEGORIES,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
        "warning": (
            None
            if detector.model_trained
            else (
                "Custom fine-tuned weights (backend/models/best.pt) not found. "
                "Running Two-Stage Open-Vocabulary YOLOE-11 (object recognition) + "
                "OpenCLIP ViT-B-32 (crop-level material classification); "
                "visually ambiguous items are marked Other/Unknown."
            )
        ),
    }


@app.post("/api/v1/detect")
async def detect(
    frame: UploadFile = File(...),
    session_id: str = Form("default"),
    conf_threshold: float = Form(CONFIDENCE_THRESHOLD),
):
    if detector is None:
        raise HTTPException(status_code=503, detail="YOLO11 model is still initializing.")

    image_bytes = await frame.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty frame uploaded.")

    clamped_conf = max(0.15, min(0.95, float(conf_threshold)))
    try:
        result = detector.detect_frame(
            image_bytes=image_bytes,
            session_id=session_id,
            conf_threshold=clamped_conf,
        )
        return result
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    except Exception as err:
        logger.exception("Inference error")
        raise HTTPException(status_code=500, detail=f"Inference failed: {err}") from err


@app.post("/api/v1/reset-smoother")
def reset_smoother(session_id: str = Form("default")):
    if detector is not None:
        detector.smoother.reset(session_id)
    return {"reset": True, "session_id": session_id}
