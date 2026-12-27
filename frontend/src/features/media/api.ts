import { api, ApiError, getCsrfTokenFromCookie, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type MediaAsset = components["schemas"]["MediaAsset"];
export type PatchedMediaAsset = components["schemas"]["PatchedMediaAsset"];
export type AssetLink = components["schemas"]["AssetLink"];
export type AssetLinkCreate = components["schemas"]["AssetLinkCreate"];
export type AssetKind = components["schemas"]["MediaAssetKindEnum"];
export type AssetVisibility = components["schemas"]["VisibilityEnum"];
export type AssetTargetType = components["schemas"]["TargetTypeEnum"];

export interface AssetListParams {
  kind?: AssetKind;
  status?: MediaAsset["status"];
  visibility?: AssetVisibility;
  unassigned?: boolean;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export function contentUrl(
  projectId: string,
  assetId: string,
  variant: "original" | "display" | "thumb" = "original",
  download = false,
): string {
  const base = `/api/v1/projects/${projectId}/assets/${assetId}/content/?variant=${variant}`;
  return download ? `${base}&download=1` : base;
}

export async function listAssets(projectId: string, params: AssetListParams = {}): Promise<Paginated<MediaAsset>> {
  return unwrap<Paginated<MediaAsset>>(
    api.GET("/api/v1/projects/{project_id}/assets/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export interface UploadFields {
  kind: string;
  label: string;
  caption?: string;
  visibility?: string;
  link_type?: string;
  link_id?: string;
  /** Taken in this room, but the item is not chosen yet. */
  needs_place?: boolean;
}

/**
 * Multipart upload via XMLHttpRequest for progress events (ADR 0017 M6).
 * CSRF token comes from the existing cookie helper; credentials included.
 */
export function uploadAssetXhr(
  projectId: string,
  file: File,
  fields: UploadFields,
  onProgress?: (percent: number) => void,
  idempotencyKey?: string,
): Promise<MediaAsset> {
  return new Promise((resolve, reject) => {
    const attempt = (token: string | null) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/v1/projects/${projectId}/assets/`);
      xhr.withCredentials = true;
      if (token) xhr.setRequestHeader("X-CSRFToken", token);
      if (idempotencyKey) xhr.setRequestHeader("Idempotency-Key", idempotencyKey);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };
      xhr.onload = () => {
        let body: unknown = null;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          body = null;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(body as MediaAsset);
        } else {
          reject(ApiError.fromBody(xhr.status, body));
        }
      };
      xhr.onerror = () => reject(new Error("Upload failed. Check your connection and try again."));
      const form = new FormData();
      form.append("file", file);
      form.append("kind", fields.kind);
      form.append("label", fields.label);
      if (fields.caption) form.append("caption", fields.caption);
      if (fields.visibility) form.append("visibility", fields.visibility);
      if (fields.link_type && fields.link_id) {
        form.append("link_type", fields.link_type);
        form.append("link_id", fields.link_id);
        if (fields.needs_place) form.append("needs_place", "true");
      }
      xhr.send(form);
    };
    const token = typeof document === "undefined" ? null : getCsrfTokenFromCookie(document.cookie);
    if (token) {
      attempt(token);
    } else {
      void fetch("/api/v1/auth/csrf/", { credentials: "include" }).finally(() => {
        attempt(typeof document === "undefined" ? null : getCsrfTokenFromCookie(document.cookie));
      });
    }
  });
}

export async function getAsset(projectId: string, id: string): Promise<MediaAsset> {
  return unwrap<MediaAsset>(
    api.GET("/api/v1/projects/{project_id}/assets/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function updateAsset(projectId: string, id: string, body: PatchedMediaAsset): Promise<MediaAsset> {
  return unwrap<MediaAsset>(
    api.PATCH("/api/v1/projects/{project_id}/assets/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function shareAsset(projectId: string, id: string): Promise<MediaAsset> {
  return unwrap<MediaAsset>(
    api.POST("/api/v1/projects/{project_id}/assets/{id}/share/", { params: { path: { project_id: projectId, id } } }),
  );
}

export async function unshareAsset(projectId: string, id: string): Promise<MediaAsset> {
  return unwrap<MediaAsset>(
    api.POST("/api/v1/projects/{project_id}/assets/{id}/unshare/", { params: { path: { project_id: projectId, id } } }),
  );
}

export async function createAssetLink(projectId: string, assetId: string, body: AssetLinkCreate): Promise<AssetLink> {
  return unwrap<AssetLink>(
    api.POST("/api/v1/projects/{project_id}/assets/{id}/links/", {
      params: { path: { project_id: projectId, id: assetId } },
      body,
    }),
  );
}

export async function deleteAssetLink(projectId: string, assetId: string, linkId: string): Promise<void> {
  await unwrap<unknown>(
    api.DELETE("/api/v1/projects/{project_id}/assets/{id}/links/{link_id}/", {
      params: { path: { project_id: projectId, id: assetId, link_id: linkId } },
    }) as unknown as Promise<{ data?: unknown; error?: unknown; response: Response }>,
  );
}

export async function deleteAsset(projectId: string, id: string): Promise<void> {
  await unwrap<unknown>(
    api.DELETE("/api/v1/projects/{project_id}/assets/{id}/", {
      params: { path: { project_id: projectId, id } },
    }) as unknown as Promise<{ data?: unknown; error?: unknown; response: Response }>,
  );
}

export function isImageAsset(asset: MediaAsset): boolean {
  return (asset.content_type ?? "").startsWith("image/");
}

export function assetLinksForTarget(asset: MediaAsset, targetType: string, targetId: string): AssetLink[] {
  return (asset.links ?? []).filter((l) => l.target_type === targetType && l.target_id === targetId);
}
