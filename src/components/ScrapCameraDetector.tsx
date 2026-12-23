import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, Check, Loader2, RefreshCw, Sparkles, Upload, Video, VideoOff, X } from 'lucide-react';
import { CategoryIcon } from './SharedUI.tsx';
import { readImageFileAsDataUrl } from '../lib/api.ts';
import {
  detectScrapFromImage,
  detectScrapOnDevice,
  type ScrapDetection,
} from '../lib/scrapDetector.ts';
import type { Category } from '../shared/types.ts';

interface ScrapCameraDetectorProps {
  open: boolean;
  categories: Category[];
  onClose: () => void;
  onApply: (detectedWeights: Record<number, number>, capturedPhoto?: string) => void;
}

export function ScrapCameraDetector({ open, categories, onClose, onApply }: ScrapCameraDetectorProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [liveScan, setLiveScan] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [capturedUrl, setCapturedUrl] = useState<string | null>(null);
  const [provider, setProvider] = useState<'gemini' | 'on-device' | null>(null);
  const [detections, setDetections] = useState<ScrapDetection[]>([]);
  const [selectedIds, setSelectedIds] = useState<Record<number, boolean>>({});
  const [editableWeights, setEditableWeights] = useState<Record<number, number>>({});
  const [attachPhoto, setAttachPhoto] = useState(true);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraActive(false);
  }, []);

  const startCamera = useCallback(async () => {
    setCameraError(null);
    setCapturedUrl(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraError('Camera API is not supported in this browser. You can still upload a photo below.');
        return;
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraActive(true);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to access camera.';
      setCameraError(`Camera access unavailable (${msg}). Use "Upload / Take Photo" below instead.`);
      setCameraActive(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      startCamera();
    } else {
      stopCamera();
      setCapturedUrl(null);
      setDetections([]);
      setProvider(null);
      setCameraError(null);
    }
    return () => {
      stopCamera();
    };
  }, [open, startCamera, stopCamera]);

  const applyDetectionResults = useCallback((list: ScrapDetection[], sourceProvider: 'gemini' | 'on-device') => {
    setDetections(list);
    setProvider(sourceProvider);
    setSelectedIds((prev) => {
      const next: Record<number, boolean> = {};
      for (const d of list) {
        next[d.category_id] = prev[d.category_id] ?? true;
      }
      return next;
    });
    setEditableWeights((prev) => {
      const next = { ...prev };
      for (const d of list) {
        if (!next[d.category_id]) {
          next[d.category_id] = d.estimated_weight_kg;
        }
      }
      return next;
    });
  }, []);

  // Live continuous scan while camera is active and no snapshot is frozen
  useEffect(() => {
    if (!open || !cameraActive || !liveScan || capturedUrl || categories.length === 0) return;

    let cancelled = false;
    let running = false;

    const timer = window.setInterval(async () => {
      if (cancelled || running || !videoRef.current || videoRef.current.readyState < 2) return;
      running = true;
      try {
        const res = await detectScrapOnDevice(videoRef.current, categories);
        if (!cancelled && res.detections.length > 0) {
          applyDetectionResults(res.detections, 'on-device');
        }
      } catch {
        // Ignore transient frame errors during live preview
      } finally {
        running = false;
      }
    }, 1500);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [open, cameraActive, liveScan, capturedUrl, categories, applyDetectionResults]);

  const handleCaptureAndDetect = async () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || video.readyState < 2) return;

    setAnalyzing(true);
    setCameraError(null);
    try {
      const maxDim = 960;
      const scale = Math.min(1, maxDim / Math.max(video.videoWidth || 640, video.videoHeight || 480));
      canvas.width = Math.round((video.videoWidth || 640) * scale);
      canvas.height = Math.round((video.videoHeight || 480) * scale);
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

      const dataUrl = canvas.toDataURL('image/jpeg', 0.85);
      setCapturedUrl(dataUrl);
      stopCamera();

      const res = await detectScrapFromImage(dataUrl, canvas, categories);
      applyDetectionResults(res.detections, res.provider);
    } catch (err) {
      setCameraError(err instanceof Error ? err.message : 'Failed to analyze captured frame.');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAnalyzing(true);
    setCameraError(null);
    try {
      const dataUrl = await readImageFileAsDataUrl(file);
      setCapturedUrl(dataUrl);
      stopCamera();

      const img = new Image();
      await new Promise<void>((resolve, reject) => {
        img.onload = () => resolve();
        img.onerror = () => reject(new Error('Could not load selected image.'));
        img.src = dataUrl;
      });

      const res = await detectScrapFromImage(dataUrl, img, categories);
      applyDetectionResults(res.detections, res.provider);
    } catch (err) {
      setCameraError(err instanceof Error ? err.message : 'Failed to analyze uploaded image.');
    } finally {
      setAnalyzing(false);
      e.target.value = '';
    }
  };

  const handleApply = () => {
    const weightsToApply: Record<number, number> = {};
    for (const d of detections) {
      if (selectedIds[d.category_id]) {
        weightsToApply[d.category_id] = Math.max(0.5, Number(editableWeights[d.category_id] || d.estimated_weight_kg));
      }
    }
    onApply(weightsToApply, attachPhoto && capturedUrl ? capturedUrl : undefined);
    onClose();
  };

  if (!open) return null;

  const selectedCount = detections.filter((d) => selectedIds[d.category_id]).length;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white border border-slate-200 rounded-2xl max-w-2xl w-full max-h-[92vh] overflow-y-auto shadow-xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-emerald-50 text-emerald-700 flex items-center justify-center">
              <Camera className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">AI Scrap Camera Scanner</h3>
              <p className="text-xs text-slate-500">
                Detects Plastic, Metal, Paper & Cardboard, E-waste, Glass, Clothes, Batteries & Mixed items
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100"
            aria-label="Close scanner"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-5">
          {/* Camera / Snapshot Preview */}
          <div className="relative bg-slate-950 rounded-xl overflow-hidden aspect-video flex items-center justify-center">
            {capturedUrl ? (
              <img src={capturedUrl} alt="Captured scrap" className="w-full h-full object-contain" />
            ) : (
              <video
                ref={videoRef}
                playsInline
                muted
                className={`w-full h-full object-cover ${cameraActive ? 'block' : 'hidden'}`}
              />
            )}

            {!cameraActive && !capturedUrl && (
              <div className="text-center px-6 py-8 text-slate-300 space-y-2">
                <VideoOff className="w-10 h-10 mx-auto text-slate-500" />
                <p className="text-sm font-medium">{cameraError || 'Starting camera...'}</p>
              </div>
            )}

            {cameraActive && !capturedUrl && (
              <div className="absolute top-3 left-3 flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-900/75 text-emerald-300 border border-emerald-500/40">
                  <span className={`w-2 h-2 rounded-full ${liveScan ? 'bg-emerald-400 animate-pulse' : 'bg-slate-400'}`} />
                  {liveScan ? 'Live Detecting' : 'Camera Ready'}
                </span>
              </div>
            )}

            {analyzing && (
              <div className="absolute inset-0 bg-slate-900/70 flex flex-col items-center justify-center gap-2 text-white">
                <Loader2 className="w-7 h-7 animate-spin text-emerald-400" />
                <span className="text-sm font-medium">Identifying scrap categories...</span>
              </div>
            )}

            <canvas ref={canvasRef} className="hidden" />
          </div>

          {/* Camera Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {!capturedUrl ? (
                <>
                  <button
                    type="button"
                    disabled={!cameraActive || analyzing}
                    onClick={handleCaptureAndDetect}
                    className="px-4 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 rounded-lg inline-flex items-center gap-2"
                  >
                    <Camera className="w-4 h-4" />
                    <span>Capture & Detect</span>
                  </button>
                  {cameraActive && (
                    <button
                      type="button"
                      onClick={() => setLiveScan((v) => !v)}
                      className={`px-3 py-2 text-xs font-semibold rounded-lg border inline-flex items-center gap-1.5 ${
                        liveScan
                          ? 'border-emerald-700 bg-emerald-50 text-emerald-800'
                          : 'border-slate-300 bg-white text-slate-700'
                      }`}
                    >
                      <Video className="w-3.5 h-3.5" />
                      <span>Live Scan: {liveScan ? 'ON' : 'OFF'}</span>
                    </button>
                  )}
                </>
              ) : (
                <button
                  type="button"
                  onClick={startCamera}
                  className="px-4 py-2 text-sm font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-lg inline-flex items-center gap-2"
                >
                  <RefreshCw className="w-4 h-4" />
                  <span>Retake with Camera</span>
                </button>
              )}
            </div>

            <label className="px-3.5 py-2 text-xs font-semibold text-slate-700 border border-slate-300 hover:bg-slate-50 rounded-lg inline-flex items-center gap-1.5 cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              <span>Upload / Take Photo</span>
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                capture="environment"
                onChange={handleFileUpload}
                className="hidden"
              />
            </label>
          </div>

          {cameraError && capturedUrl && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {cameraError}
            </div>
          )}

          {/* Detected Categories */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Sparkles className="w-4 h-4 text-emerald-700" />
                <span>Detected Scrap Categories</span>
              </h4>
              {provider && (
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                  {provider === 'gemini' ? 'Gemini Vision AI' : 'On-Device Vision AI'}
                </span>
              )}
            </div>

            {detections.length === 0 ? (
              <div className="text-sm text-slate-500 border border-dashed border-slate-300 rounded-xl p-4 text-center">
                Point your camera at plastic bottles, metal cans, cardboard, e-waste, glass, clothes, or batteries — or upload a photo to detect categories automatically.
              </div>
            ) : (
              <div className="space-y-2.5">
                {detections.map((d) => {
                  const cat = categories.find((c) => c.id === d.category_id);
                  const checked = Boolean(selectedIds[d.category_id]);
                  const weight = editableWeights[d.category_id] ?? d.estimated_weight_kg;
                  return (
                    <div
                      key={d.category_id}
                      className={`border rounded-xl p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                        checked ? 'border-emerald-700 bg-emerald-50/40' : 'border-slate-200 bg-white opacity-75'
                      }`}
                    >
                      <label className="flex items-start gap-3 cursor-pointer flex-1">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) =>
                            setSelectedIds((prev) => ({ ...prev, [d.category_id]: e.target.checked }))
                          }
                          className="mt-1 rounded border-slate-300 text-emerald-700 focus:ring-emerald-700"
                        />
                        <CategoryIcon name={cat?.icon || 'Layers'} className="w-5 h-5 text-emerald-700 shrink-0 mt-0.5" />
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-slate-900">{d.category_name}</span>
                            <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800">
                              {Math.round(d.confidence * 100)}% match
                            </span>
                            {cat && (
                              <span className="text-xs font-mono text-emerald-700">₹{cat.rate_per_kg}/{cat.unit}</span>
                            )}
                          </div>
                          <div className="text-xs text-slate-500 mt-0.5">Detected: {d.detected_items}</div>
                        </div>
                      </label>

                      <div className="flex items-center gap-1.5 self-end sm:self-center">
                        <span className="text-xs text-slate-500">Est.</span>
                        <input
                          type="number"
                          min={0.5}
                          max={1000}
                          step={0.5}
                          value={weight}
                          onChange={(e) =>
                            setEditableWeights((prev) => ({
                              ...prev,
                              [d.category_id]: Math.max(0.5, Number(e.target.value) || 0.5),
                            }))
                          }
                          className="w-20 px-2 py-1 text-sm font-mono text-right border border-slate-300 rounded-lg bg-white"
                        />
                        <span className="text-xs font-mono text-slate-500">kg</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {capturedUrl && detections.length > 0 && (
              <label className="flex items-center gap-2 text-xs text-slate-600 pt-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={attachPhoto}
                  onChange={(e) => setAttachPhoto(e.target.checked)}
                  className="rounded border-slate-300 text-emerald-700 focus:ring-emerald-700"
                />
                <span>Attach this captured photo to my pickup request</span>
              </label>
            )}
          </div>
        </div>

        <div className="px-5 py-4 border-t border-slate-200 bg-slate-50 flex items-center justify-end gap-3 rounded-b-2xl">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-200/70 rounded-lg"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={selectedCount === 0}
            onClick={handleApply}
            className="px-5 py-2 text-sm font-semibold text-white bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 rounded-lg inline-flex items-center gap-2"
          >
            <Check className="w-4 h-4" />
            <span>Apply {selectedCount > 0 ? `${selectedCount} ` : ''}Detected</span>
          </button>
        </div>
      </div>
    </div>
  );
}
