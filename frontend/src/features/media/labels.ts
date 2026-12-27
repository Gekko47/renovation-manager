import type { MediaAsset } from "./api";

export function assetKindLabel(kind: string | null | undefined): string {
  const text = (kind ?? "other").replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function rejectText(asset: MediaAsset): string {
  switch (asset.reject_reason) {
    case "malware":
      return "Rejected: malware detected.";
    case "scan_unavailable":
      return "Rejected: the virus scanner was not available. Upload it again later.";
    case "invalid_image":
      return "Rejected: this is not a readable image.";
    case "stale_pending":
      return "Rejected: processing took too long. Upload it again.";
    case "processing_failed":
      return "Rejected: image processing failed after retries.";
    default:
      return "Rejected.";
  }
}
