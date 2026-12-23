import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Cpu,
  Layers,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Square,
  Upload,
  Video,
  VideoOff,
  X,
} from 'lucide-react';

export type WasteCategory =
  | 'Plastic'
  | 'Metal'
  | 'E-waste'
  | 'Paper'
  | 'Cardboard'
  | 'Glass'
  | 'Organic'
  | 'Mixed Material'
  | 'Other/Unknown';

export interface YoloDetection {
  track_id?: number;
  bbox: [number, number, number, number]; // normalized [x1, y1, x2, y2]
  raw_label: string;
  object_name?: string;
  category: WasteCategory;
  confidence: number;
  message?: string | null;
}

interface DetectResponse {
  detections: YoloDetection[];
  total_objects: number;
  category_counts: Record<WasteCategory, number>;
  inference_ms: number;
  model_variant: string;
  model_trained: boolean;
  device: string;
}

interface HealthResponse {
  status: string;
  model_loaded: boolean;
  model_variant?: string;
  model_trained?: boolean;
  model_path?: string;
  device?: string;
  confidence_threshold?: number;
  warning?: string | null;
}

const YOLO_API_BASE =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_YOLO_API_URL || '/yolo-api';

const ALL_CATEGORIES: WasteCategory[] = [
  'Plastic',
  'Metal',
  'E-waste',
  'Paper',
  'Cardboard',
  'Glass',
  'Organic',
];

const REMOVED_AI_CATEGORIES = new Set<string>(['Mixed Material', 'Other/Unknown', 'Other', 'Unknown']);

function formatUserCategory(cat: WasteCategory): string {
  return REMOVED_AI_CATEGORIES.has(cat) ? 'Unclassified' : cat.toUpperCase();
}

const CATEGORY_STYLE: Record<
  WasteCategory,
  { stroke: string; fill: string; badgeBg: string; badgeText: string; dot: string }
> = {
  Plastic: {
    stroke: '#0284c7',
    fill: 'rgba(2, 132, 199, 0.14)',
    badgeBg: 'bg-sky-100 border-sky-300',
    badgeText: 'text-sky-900',
    dot: 'bg-sky-600',
  },
  Metal: {
    stroke: '#475569',
    fill: 'rgba(71, 85, 105, 0.14)',
    badgeBg: 'bg-slate-200 border-slate-400',
    badgeText: 'text-slate-900',
    dot: 'bg-slate-600',
  },
  'E-waste': {
    stroke: '#7c3aed',
    fill: 'rgba(124, 58, 237, 0.14)',
    badgeBg: 'bg-violet-100 border-violet-300',
    badgeText: 'text-violet-900',
    dot: 'bg-violet-600',
  },
  Paper: {
    stroke: '#2563eb',
    fill: 'rgba(37, 99, 235, 0.14)',
    badgeBg: 'bg-blue-100 border-blue-300',
    badgeText: 'text-blue-900',
    dot: 'bg-blue-600',
  },
  Cardboard: {
    stroke: '#b45309',
    fill: 'rgba(180, 83, 9, 0.14)',
    badgeBg: 'bg-amber-100 border-amber-300',
    badgeText: 'text-amber-900',
    dot: 'bg-amber-700',
  },
  Glass: {
    stroke: '#0d9488',
    fill: 'rgba(13, 148, 136, 0.14)',
    badgeBg: 'bg-teal-100 border-teal-300',
    badgeText: 'text-teal-900',
    dot: 'bg-teal-600',
  },
  Organic: {
    stroke: '#15803d',
    fill: 'rgba(21, 128, 61, 0.14)',
    badgeBg: 'bg-emerald-100 border-emerald-300',
    badgeText: 'text-emerald-900',
    dot: 'bg-emerald-700',
  },
  'Mixed Material': {
    stroke: '#9333ea',
    fill: 'rgba(147, 51, 234, 0.14)',
    badgeBg: 'bg-purple-100 border-purple-300',
    badgeText: 'text-purple-900',
    dot: 'bg-purple-600',
  },
  'Other/Unknown': {
    stroke: '#e11d48',
    fill: 'rgba(225, 29, 72, 0.12)',
    badgeBg: 'bg-rose-100 border-rose-300',
    badgeText: 'text-rose-900',
    dot: 'bg-rose-600',
  },
};

const EMPTY_COUNTS: Record<WasteCategory, number> = {
  Plastic: 0,
  Metal: 0,
  'E-waste': 0,
  Paper: 0,
  Cardboard: 0,
  Glass: 0,
  Organic: 0,
  'Mixed Material': 0,
  'Other/Unknown': 0,
};

export function WebcamDetection() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const uploadedImgRef = useRef<HTMLImageElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const inFlightRef = useRef(false);
  const sessionIdRef = useRef(`cam_${Math.random().toString(36).slice(2, 10)}`);

  const [isDetecting, setIsDetecting] = useState(false);
  const [uploadedImageUrl, setUploadedImageUrl] = useState<string | null>(null);
  const [uploadingImage, setUploadingImage] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [cameraError, setCameraError] = useState<string | null>(null);

  const [detections, setDetections] = useState<YoloDetection[]>([]);
  const [totalObjects, setTotalObjects] = useState(0);
  const [categoryCounts, setCategoryCounts] = useState<Record<WasteCategory, number>>(EMPTY_COUNTS);
  const [inferenceMs, setInferenceMs] = useState<number | null>(null);
  const [confThreshold, setConfThreshold] = useState<number>(0.45);
  const [fpsLimit, setFpsLimit] = useState<number>(5);

  const checkBackendHealth = useCallback(async () => {
    try {
      const res = await fetch(`${YOLO_API_BASE}/health`);
      if (!res.ok) throw new Error(`Backend responded with HTTP ${res.status}`);
      const data = (await res.json()) as HealthResponse;
      setHealth(data);
      setBackendError(null);
    } catch (err) {
      setHealth(null);
      setBackendError(
        err instanceof Error
          ? `AI Backend unreachable (${err.message}). Start FastAPI on port 8000.`
          : 'AI Backend unreachable. Start FastAPI on port 8000.'
      );
    }
  }, []);

  useEffect(() => {
    checkBackendHealth();
  }, [checkBackendHealth]);

  const drawOverlayBoxes = useCallback((items: YoloDetection[]) => {
    const video = videoRef.current;
    const imgEl = uploadedImgRef.current;
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;

    const rect = canvas.getBoundingClientRect();
    const containerW = rect.width || video?.clientWidth || imgEl?.clientWidth || 640;
    const containerH = rect.height || video?.clientHeight || imgEl?.clientHeight || 480;
    const dpr = window.devicePixelRatio || 1;
    const targetW = Math.round(containerW * dpr);
    const targetH = Math.round(containerH * dpr);

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, containerW, containerH);

    if (!items.length) return;

    // Compute exact rendered media rectangle inside object-contain container
    const mediaW =
      (uploadedImageUrl && imgEl?.naturalWidth) || video?.videoWidth || containerW;
    const mediaH =
      (uploadedImageUrl && imgEl?.naturalHeight) || video?.videoHeight || containerH;
    const scale = Math.min(containerW / mediaW, containerH / mediaH);
    const drawW = mediaW * scale;
    const drawH = mediaH * scale;
    const offsetX = (containerW - drawW) / 2;
    const offsetY = (containerH - drawH) / 2;

    for (const det of items) {
      const [nx1, ny1, nx2, ny2] = det.bbox;
      const x = offsetX + nx1 * drawW;
      const y = offsetY + ny1 * drawH;
      const w = Math.max(2, (nx2 - nx1) * drawW);
      const h = Math.max(2, (ny2 - ny1) * drawH);

      const style = CATEGORY_STYLE[det.category] || CATEGORY_STYLE['Other/Unknown'];

      ctx.fillStyle = style.fill;
      ctx.fillRect(x, y, w, h);

      ctx.lineWidth = 2.5;
      ctx.strokeStyle = style.stroke;
      ctx.strokeRect(x, y, w, h);

      const pct = Math.round(det.confidence * 100);
      const objName = det.object_name || det.raw_label;
      const isRemoved = REMOVED_AI_CATEGORIES.has(det.category);
      const label = isRemoved
        ? `[${objName}] – ${pct}%`
        : `[${objName}] – ${formatUserCategory(det.category)} – ${pct}%`;

      ctx.font = '600 12px ui-sans-serif, system-ui, sans-serif';
      const textWidth = ctx.measureText(label).width;
      const padX = 7;
      const boxH = 22;
      const labelY = y >= boxH + 4 ? y - boxH - 2 : y + 2;

      ctx.fillStyle = style.stroke;
      ctx.fillRect(x, labelY, textWidth + padX * 2, boxH);

      ctx.fillStyle = '#ffffff';
      ctx.fillText(label, x + padX, labelY + 15);
    }
  }, [uploadedImageUrl]);

  const clearUploadedImage = useCallback(() => {
    if (uploadedImageUrl) {
      URL.revokeObjectURL(uploadedImageUrl);
    }
    setUploadedImageUrl(null);
    setDetections([]);
    setTotalObjects(0);
    setCategoryCounts(EMPTY_COUNTS);
    setInferenceMs(null);
    const canvas = overlayCanvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx?.clearRect(0, 0, canvas.width, canvas.height);
    }
  }, [uploadedImageUrl]);

  const stopDetection = useCallback(() => {
    setIsDetecting(false);
    inFlightRef.current = false;

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    const canvas = overlayCanvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx?.clearRect(0, 0, canvas.width, canvas.height);
    }

    const form = new FormData();
    form.append('session_id', sessionIdRef.current);
    fetch(`${YOLO_API_BASE}/api/v1/reset-smoother`, { method: 'POST', body: form }).catch(() => {});
  }, []);

  const startDetection = useCallback(async () => {
    clearUploadedImage();
    setCameraError(null);
    await checkBackendHealth();

    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraError('Webcam API is not supported in this browser.');
        return;
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setDetections([]);
      setTotalObjects(0);
      setCategoryCounts(EMPTY_COUNTS);
      setIsDetecting(true);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Permission denied';
      setCameraError(`Unable to access webcam (${msg}). Please grant camera permission and try again.`);
      stopDetection();
    }
  }, [checkBackendHealth, stopDetection]);

  useEffect(() => {
    if (isDetecting || uploadedImageUrl) {
      drawOverlayBoxes(detections);
    }
  }, [detections, isDetecting, uploadedImageUrl, drawOverlayBoxes]);

  useEffect(() => {
    const canvas = overlayCanvasRef.current;
    if (!canvas || typeof ResizeObserver === 'undefined') return;
    const obs = new ResizeObserver(() => {
      if (isDetecting || uploadedImageUrl) drawOverlayBoxes(detections);
    });
    obs.observe(canvas);
    return () => obs.disconnect();
  }, [detections, isDetecting, uploadedImageUrl, drawOverlayBoxes]);

  const handleImageUpload = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (!file) return;

      if (isDetecting) {
        stopDetection();
      }
      if (uploadedImageUrl) {
        URL.revokeObjectURL(uploadedImageUrl);
      }

      setCameraError(null);
      setBackendError(null);
      setUploadingImage(true);
      setDetections([]);
      setTotalObjects(0);
      setCategoryCounts(EMPTY_COUNTS);

      const objectUrl = URL.createObjectURL(file);
      setUploadedImageUrl(objectUrl);

      try {
        const img = new Image();
        await new Promise<void>((resolve, reject) => {
          img.onload = () => resolve();
          img.onerror = () => reject(new Error('Failed to load selected image.'));
          img.src = objectUrl;
        });

        const canvas = captureCanvasRef.current;
        if (!canvas) throw new Error('Canvas unavailable.');
        const maxDim = 960;
        const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight));
        canvas.width = Math.round(img.naturalWidth * scale);
        canvas.height = Math.round(img.naturalHeight * scale);
        const ctx = canvas.getContext('2d');
        if (!ctx) throw new Error('Canvas context unavailable.');
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

        const blob = await new Promise<Blob | null>((resolve) =>
          canvas.toBlob(resolve, 'image/jpeg', 0.9)
        );
        if (!blob) throw new Error('Failed to encode image.');

        const uploadSession = `upload_${Date.now()}`;
        const form = new FormData();
        form.append('frame', blob, file.name || 'upload.jpg');
        form.append('session_id', uploadSession);
        form.append('conf_threshold', String(confThreshold));

        const res = await fetch(`${YOLO_API_BASE}/api/v1/detect`, {
          method: 'POST',
          body: form,
        });
        if (!res.ok) {
          const text = await res.text();
          throw new Error(text || `HTTP ${res.status}`);
        }
        const data = (await res.json()) as DetectResponse;
        setDetections(data.detections);
        setTotalObjects(data.total_objects);
        setCategoryCounts(data.category_counts);
        setInferenceMs(data.inference_ms);
        requestAnimationFrame(() => drawOverlayBoxes(data.detections));
      } catch (err) {
        setBackendError(
          err instanceof Error ? `Image detection failed: ${err.message}` : 'Image detection failed.'
        );
      } finally {
        setUploadingImage(false);
      }
    },
    [confThreshold, drawOverlayBoxes, isDetecting, stopDetection, uploadedImageUrl]
  );

  useEffect(() => {
    return () => {
      stopDetection();
    };
  }, [stopDetection]);

  // Controlled-FPS inference loop with in-flight lock so UI never freezes
  useEffect(() => {
    if (!isDetecting) return;

    let cancelled = false;
    const intervalMs = Math.max(100, Math.round(1000 / fpsLimit));

    const sendFrame = async () => {
      if (cancelled || inFlightRef.current) return;
      const video = videoRef.current;
      const captureCanvas = captureCanvasRef.current;
      if (!video || !captureCanvas || video.readyState < 2 || video.videoWidth === 0) return;

      inFlightRef.current = true;
      try {
        const targetW = 640;
        const scale = Math.min(1, targetW / video.videoWidth);
        captureCanvas.width = Math.round(video.videoWidth * scale);
        captureCanvas.height = Math.round(video.videoHeight * scale);

        const ctx = captureCanvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(video, 0, 0, captureCanvas.width, captureCanvas.height);

        const blob = await new Promise<Blob | null>((resolve) =>
          captureCanvas.toBlob(resolve, 'image/jpeg', 0.8)
        );
        if (!blob || cancelled) return;

        const form = new FormData();
        form.append('frame', blob, 'frame.jpg');
        form.append('session_id', sessionIdRef.current);
        form.append('conf_threshold', String(confThreshold));

        const res = await fetch(`${YOLO_API_BASE}/api/v1/detect`, {
          method: 'POST',
          body: form,
        });

        if (!res.ok) {
          const text = await res.text();
          throw new Error(text || `HTTP ${res.status}`);
        }

        const data = (await res.json()) as DetectResponse;
        if (cancelled) return;

        setBackendError(null);
        setDetections(data.detections);
        setTotalObjects(data.total_objects);
        setCategoryCounts(data.category_counts);
        setInferenceMs(data.inference_ms);
        drawOverlayBoxes(data.detections);
      } catch (err) {
        if (!cancelled) {
          setBackendError(
            err instanceof Error
              ? `Inference error: ${err.message}`
              : 'Failed to communicate with YOLO backend.'
          );
        }
      } finally {
        inFlightRef.current = false;
      }
    };

    const timer = window.setInterval(sendFrame, intervalMs);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [isDetecting, fpsLimit, confThreshold, drawOverlayBoxes]);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold mb-2">
            <Cpu className="w-3.5 h-3.5" />
            <span>Real-Time YOLO11 + OpenCV + FastAPI</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">
            Live Webcam Waste Material Detection
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            Continuously detects Plastic, Metal, E-waste, Paper, Cardboard, Glass, and Organic items.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {!isDetecting ? (
            <button
              type="button"
              onClick={startDetection}
              className="px-5 py-2.5 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 rounded-lg inline-flex items-center gap-2 shadow-xs"
            >
              <Video className="w-4 h-4" />
              <span>Start Detection</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={stopDetection}
              className="px-5 py-2.5 text-sm font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-lg inline-flex items-center gap-2 shadow-xs"
            >
              <Square className="w-4 h-4 fill-current" />
              <span>Stop Detection</span>
            </button>
          )}
          <label className="px-4 py-2.5 text-sm font-semibold text-emerald-800 bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 rounded-lg inline-flex items-center gap-2 cursor-pointer shadow-xs">
            <Upload className="w-4 h-4 text-emerald-700" />
            <span>{uploadingImage ? 'Analyzing...' : 'Upload Image'}</span>
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={handleImageUpload}
              className="hidden"
            />
          </label>
          {uploadedImageUrl && (
            <button
              type="button"
              onClick={clearUploadedImage}
              className="px-3.5 py-2.5 text-sm font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-lg inline-flex items-center gap-1.5"
            >
              <X className="w-4 h-4" />
              <span>Clear Image</span>
            </button>
          )}
          <button
            type="button"
            onClick={checkBackendHealth}
            className="px-3.5 py-2.5 text-sm font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-lg inline-flex items-center gap-1.5"
          >
            <RefreshCw className="w-4 h-4" />
            <span>Check AI Server</span>
          </button>
        </div>
      </div>

      {/* Honest Model / Dataset Status Banner */}
      {health && !health.model_trained && (
        <div className="bg-amber-50 border border-amber-300 rounded-xl p-4 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
          <div className="text-sm text-amber-950 space-y-1">
            <div className="font-semibold">
              Two-Stage YOLO11m + OpenCLIP ViT-B-32 Active ({health.device?.toUpperCase()})
            </div>
            <p className="text-xs text-amber-900 leading-relaxed">
              {health.warning || (
                <>
                  No fine-tuned waste weights were found at{' '}
                  <code className="font-mono bg-amber-100 px-1 rounded">backend/models/best.pt</code>.
                  Objects are localized with YOLO11m and classified per-crop using OpenCLIP; low-confidence or ambiguous items are left unclassified
                  (&ldquo;Unable to confidently identify this material.&rdquo;).
                </>
              )}
            </p>
          </div>
        </div>
      )}

      {health && health.model_trained && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-xl px-4 py-3 flex items-center gap-2.5 text-sm text-emerald-900">
          <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0" />
          <span>
            Fine-tuned YOLO11 waste model loaded (<code className="font-mono text-xs">{health.model_path}</code>) on{' '}
            <strong>{health.device?.toUpperCase()}</strong>.
          </span>
        </div>
      )}

      {(backendError || cameraError) && (
        <div className="bg-rose-50 border border-rose-200 rounded-xl p-4 flex items-start gap-3 text-sm text-rose-900">
          <ShieldAlert className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
          <div className="space-y-1">
            {cameraError && <div>{cameraError}</div>}
            {backendError && <div>{backendError}</div>}
          </div>
        </div>
      )}

      {/* Main Grid: Video Feed + Live Analytics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Columns: Webcam Feed & Canvas Overlay */}
        <div className="lg:col-span-2 space-y-4">
          <div className="relative bg-slate-950 rounded-2xl overflow-hidden border border-slate-200 aspect-video flex items-center justify-center shadow-sm">
            <video
              ref={videoRef}
              playsInline
              muted
              className={`w-full h-full object-contain ${isDetecting && !uploadedImageUrl ? 'opacity-100' : 'opacity-0 pointer-events-none'}`}
            />
            {uploadedImageUrl && (
              <img
                ref={uploadedImgRef}
                src={uploadedImageUrl}
                alt="Uploaded scrap inspection"
                onLoad={() => drawOverlayBoxes(detections)}
                className="absolute inset-0 w-full h-full object-contain"
              />
            )}
            <canvas
              ref={overlayCanvasRef}
              className="absolute inset-0 z-10 w-full h-full pointer-events-none"
            />
            <canvas ref={captureCanvasRef} className="hidden" />

            {uploadingImage && (
              <div className="absolute inset-0 z-20 bg-slate-900/65 flex flex-col items-center justify-center gap-2 text-white">
                <Loader2 className="w-7 h-7 animate-spin text-emerald-400" />
                <span className="text-sm font-medium">Detecting objects & materials...</span>
              </div>
            )}

            {!isDetecting && !uploadedImageUrl && (
              <div className="text-center px-6 py-12 text-slate-300 space-y-3">
                <VideoOff className="w-12 h-12 mx-auto text-slate-500" />
                <div className="text-base font-semibold text-white">Webcam Detection Idle</div>
                <p className="text-xs text-slate-400 max-w-md mx-auto">
                  Click <strong>Start Detection</strong> for live webcam scanning or <strong>Upload Image</strong> to detect objects in a photo.
                </p>
              </div>
            )}

            {isDetecting && (
              <div className="absolute top-3 left-3 flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-900/80 text-emerald-300 border border-emerald-500/40">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  Live YOLO11 ({fpsLimit} FPS)
                </span>
                {inferenceMs !== null && (
                  <span className="px-2.5 py-1 rounded-full text-xs font-mono bg-slate-900/80 text-slate-200 border border-slate-700">
                    {inferenceMs} ms
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Controls Bar */}
          <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <label className="text-xs font-medium text-slate-700">
                Confidence Threshold: <span className="font-mono font-semibold">{Math.round(confThreshold * 100)}%</span>
              </label>
              <input
                type="range"
                min={0.25}
                max={0.85}
                step={0.05}
                value={confThreshold}
                onChange={(e) => setConfThreshold(Number(e.target.value))}
                className="w-32 accent-emerald-700"
              />
            </div>

            <div className="flex items-center gap-3">
              <label className="text-xs font-medium text-slate-700">
                Inference Rate: <span className="font-mono font-semibold">{fpsLimit} FPS</span>
              </label>
              <input
                type="range"
                min={2}
                max={10}
                step={1}
                value={fpsLimit}
                onChange={(e) => setFpsLimit(Number(e.target.value))}
                className="w-28 accent-emerald-700"
              />
            </div>
          </div>
        </div>

        {/* Right Column: Stats & Live Detections */}
        <div className="space-y-4">
          {/* Total Objects Card */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 flex items-center justify-between">
            <div>
              <div className="text-xs font-medium text-slate-500 uppercase tracking-wider">
                Total Detected Objects
              </div>
              <div className="text-3xl font-bold font-mono text-slate-900 mt-1">{totalObjects}</div>
            </div>
            <div className="w-11 h-11 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <Layers className="w-6 h-6" />
            </div>
          </div>

          {/* Category-wise Counts */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-900">Category-Wise Count</h2>
            <div className="grid grid-cols-2 gap-2">
              {ALL_CATEGORIES.map((cat) => {
                const style = CATEGORY_STYLE[cat];
                const count = categoryCounts[cat] ?? 0;
                return (
                  <div
                    key={cat}
                    className={`border rounded-lg px-3 py-2 flex items-center justify-between ${
                      count > 0 ? style.badgeBg : 'bg-slate-50 border-slate-200'
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${style.dot}`} />
                      <span className={`text-xs font-semibold truncate ${count > 0 ? style.badgeText : 'text-slate-600'}`}>
                        {cat}
                      </span>
                    </div>
                    <span className="text-xs font-mono font-bold text-slate-900 ml-2">{count}</span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Detected Objects List */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Camera className="w-4 h-4 text-emerald-700" />
              <span>Detected Materials in Frame</span>
            </h2>

            {detections.length === 0 ? (
              <p className="text-xs text-slate-500 py-4 text-center border border-dashed border-slate-200 rounded-lg">
                {isDetecting
                  ? 'No objects detected above minimum floor.'
                  : 'Start detection to see live material classifications.'}
              </p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                {detections.map((d, idx) => {
                  const style = CATEGORY_STYLE[d.category] || CATEGORY_STYLE['Other/Unknown'];
                  const pct = Math.round(d.confidence * 100);
                  const objName = d.object_name || d.raw_label;
                  const isRemoved = REMOVED_AI_CATEGORIES.has(d.category);
                  return (
                    <div
                      key={`${d.track_id ?? idx}-${d.category}`}
                      className={`border rounded-lg p-2.5 space-y-1 ${style.badgeBg}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-xs font-bold ${style.badgeText}`}>
                          {isRemoved
                            ? `[${objName}] – ${pct}%`
                            : `[${objName}] – ${formatUserCategory(d.category)} – ${pct}%`}
                        </span>
                        {d.track_id !== undefined && (
                          <span className="text-[10px] font-mono text-slate-500">ID #{d.track_id}</span>
                        )}
                      </div>
                      {(d.message || isRemoved) && (
                        <div className="text-[11px] text-rose-800 font-medium">
                          {d.message || 'Unable to confidently identify this material.'}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
