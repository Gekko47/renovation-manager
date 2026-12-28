import { deleteAsset, uploadAssetXhr, type MediaAsset } from "@/features/media";
import { api, ApiError, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type OcrJob = components["schemas"]["OcrJob"];
export type OcrTarget = components["schemas"]["OcrJobCreate"]["target"];
export type OcrSuggestion = components["schemas"]["OcrSuggestion"];

const POLL_MS = 2_000;
// A slow server needs 40 seconds a photo, and may be busy with another one first.
const PATIENCE_MS = 240_000;

async function waitFor<T>(
  ask: () => Promise<T>,
  settled: (value: T) => boolean,
): Promise<T> {
  const until = Date.now() + PATIENCE_MS;
  for (;;) {
    const value = await ask();
    if (settled(value)) return value;
    if (Date.now() > until) throw new Error("The server took too long.");
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
}

function getAsset(projectId: string, id: string): Promise<MediaAsset> {
  return unwrap<MediaAsset>(
    api.GET("/api/v1/projects/{project_id}/assets/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

/**
 * Has the server read a photo. The uploaded copy exists only for this: it is
 * deleted afterwards, which also clears the text the server kept with it.
 * Saving the form uploads the photo in the usual way.
 */
export async function readPhoto(
  projectId: string,
  photo: Blob,
  target: OcrTarget,
): Promise<OcrSuggestion[]> {
  const extension = { "image/png": "png", "image/webp": "webp" }[photo.type] ?? "jpg";
  const uploaded = await uploadAssetXhr(
    projectId,
    new File([photo], `label.${extension}`, { type: photo.type }),
    { kind: "photo", label: "Photo to read", visibility: "internal" },
  );
  try {
    if (uploaded.status !== "ready") {
      const asset = await waitFor(
        () => getAsset(projectId, uploaded.id),
        ({ status }) => status !== "pending_scan",
      );
      if (asset.status !== "ready") throw new Error("This photo cannot be used.");
    }
    const started = await unwrap<OcrJob>(
      api.POST("/api/v1/projects/{project_id}/ocr-jobs/", {
        params: { path: { project_id: projectId } },
        body: { asset: uploaded.id, target },
      }),
    );
    const isDone = ({ status }: OcrJob) => status === "succeeded" || status === "failed";
    const job = isDone(started)
      ? started
      : await waitFor(
          () =>
            unwrap<OcrJob>(
              api.GET("/api/v1/projects/{project_id}/ocr-jobs/{id}/", {
                params: { path: { project_id: projectId, id: started.id } },
              }),
            ),
          isDone,
        );
    if (job.status === "failed") throw new Error(job.error_code);
    return job.suggestions;
  } finally {
    // Not worth an error message: an unlinked photo can be deleted under Files.
    await deleteAsset(projectId, uploaded.id).catch(() => undefined);
  }
}

export function isSlowDown(error: unknown): boolean {
  return error instanceof ApiError && error.status === 429;
}
