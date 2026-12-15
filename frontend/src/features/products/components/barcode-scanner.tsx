"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** ADR 0026 MAJOR-4: product barcodes only — no QR/PDF payloads. */
export const SCAN_FORMATS = ["ean_8", "ean_13", "upc_a", "upc_e", "code_128"] as const;

interface DetectedBarcodeLike {
  rawValue?: string;
}

interface BarcodeDetectorLike {
  detect(source: CanvasImageSource): Promise<DetectedBarcodeLike[]>;
}

type BarcodeDetectorCtor = new (options?: { formats: string[] }) => BarcodeDetectorLike;

/**
 * Feature-detect native BarcodeDetector first; load the `barcode-detector`
 * fallback package only when the browser lacks it (lazy chunk, ADR 0026).
 */
export async function createBarcodeDetector(): Promise<BarcodeDetectorLike> {
  const native = (globalThis as unknown as { BarcodeDetector?: BarcodeDetectorCtor })
    .BarcodeDetector;
  if (typeof native === "function") {
    return new native({ formats: [...SCAN_FORMATS] });
  }
  const mod = await import("barcode-detector/ponyfill");
  const Polyfill = mod.BarcodeDetector as unknown as BarcodeDetectorCtor;
  return new Polyfill({ formats: [...SCAN_FORMATS] });
}

export function BarcodeField({
  id = "capture-barcode",
  value,
  onChange,
  error,
}: {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  error?: string;
}) {
  const [scanning, setScanning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const detectorRef = useRef<BarcodeDetectorLike | null>(null);
  const cancelledRef = useRef(false);
  const mountedRef = useRef(true);

  const stopScan = useCallback(() => {
    cancelledRef.current = true;
    const stream = streamRef.current;
    streamRef.current = null;
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
    }
    const video = videoRef.current;
    if (video) {
      video.srcObject = null;
    }
    detectorRef.current = null;
    setScanning(false);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelledRef.current = true;
      const stream = streamRef.current;
      streamRef.current = null;
      if (stream) {
        stream.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  async function startScan() {
    if (scanning) return;
    setMessage(null);
    cancelledRef.current = false;
    setScanning(true);
    let detector: BarcodeDetectorLike;
    try {
      detector = await createBarcodeDetector();
    } catch {
      if (!mountedRef.current) return;
      setScanning(false);
      setMessage("Barcode scanning is unavailable. Enter the barcode manually.");
      return;
    }
    if (!mountedRef.current || cancelledRef.current) return;
    detectorRef.current = detector;
    const mediaDevices = typeof navigator !== "undefined" ? navigator.mediaDevices : undefined;
    if (!mediaDevices || typeof mediaDevices.getUserMedia !== "function") {
      setScanning(false);
      setMessage("Camera is not available on this device. Enter the barcode manually.");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
        audio: false,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setScanning(false);
      const name = err instanceof DOMException ? err.name : "";
      if (name === "NotAllowedError" || name === "SecurityError") {
        setMessage("Camera permission was denied. You can still enter the barcode manually.");
      } else {
        setMessage("Camera is not available on this device. Enter the barcode manually.");
      }
      return;
    }
    if (!mountedRef.current || cancelledRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    streamRef.current = stream;
    const video = videoRef.current;
    if (video) {
      video.srcObject = stream;
      try {
        if (typeof video.play === "function") await video.play();
      } catch {
        // Autoplay refusal is harmless; the preview may still render.
      }
    }
    while (!cancelledRef.current && mountedRef.current) {
      const currentVideo = videoRef.current;
      const currentDetector = detectorRef.current;
      if (!currentVideo || !currentDetector) break;
      try {
        const results = await currentDetector.detect(currentVideo);
        const raw = results
          .map((result) => (result.rawValue ?? "").trim())
          .find((candidate) => candidate.length > 0);
        if (raw) {
          if (!mountedRef.current || cancelledRef.current) return;
          onChange(raw);
          stopScan();
          return;
        }
      } catch {
        // Transient detector failure: keep polling until the user stops.
      }
      await new Promise<void>((resolve) => {
        setTimeout(resolve, 200);
      });
    }
  }

  return (
    <div className="space-y-1">
      <Label htmlFor={id}>Barcode (optional)</Label>
      <div className="flex flex-wrap gap-2">
        <Input
          id={id}
          className="min-w-0 flex-1"
          maxLength={64}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            if (scanning) {
              stopScan();
            } else {
              void startScan();
            }
          }}
        >
          {scanning ? "Stop scanning" : "Scan barcode"}
        </Button>
      </div>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      {message ? (
        <p role="status" className="text-sm text-neutral-700">
          {message}
        </p>
      ) : null}
      <video
        ref={videoRef}
        muted
        playsInline
        aria-hidden="true"
        className={scanning ? "mt-2 h-40 w-full rounded bg-black object-cover" : "hidden"}
      />
      <p className="text-xs text-neutral-600">
        Scanning works only while you tap Scan; you can always edit the barcode by hand.
      </p>
    </div>
  );
}
