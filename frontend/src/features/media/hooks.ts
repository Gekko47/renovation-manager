"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createAssetLink,
  deleteAsset,
  deleteAssetLink,
  listAssets,
  shareAsset,
  unshareAsset,
  updateAsset,
  uploadAssetXhr,
  type AssetLinkCreate,
  type AssetListParams,
  type MediaAsset,
  type PatchedMediaAsset,
  type UploadFields,
} from "./api";

export const mediaKeys = {
  assets: (id: string, params: AssetListParams) => ["projects", id, "assets", params] as const,
};

export function useAssets(projectId: string, params: AssetListParams = {}, enabled = true) {
  return useQuery({
    queryKey: mediaKeys.assets(projectId, params),
    queryFn: () => listAssets(projectId, params),
    enabled: Boolean(projectId) && enabled,
    // Poll while anything is still being scanned/processed (ADR 0017 M6).
    refetchInterval: (query) => {
      const results = (query.state.data as { results?: MediaAsset[] } | undefined)?.results ?? [];
      return results.some((a) => a.status === "pending_scan") ? 2000 : false;
    },
  });
}

export function useAssetsForTarget(projectId: string, targetType: string, targetId: string, enabled = true) {
  const query = useAssets(projectId, { limit: 200 }, enabled);
  const assets = (query.data?.results ?? []).filter((a) =>
    (a.links ?? []).some((l) => l.target_type === targetType && l.target_id === targetId),
  );
  return { ...query, assets };
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "assets"] });
  };
}

export function useUploadAsset(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ file, fields, onProgress }: { file: File; fields: UploadFields; onProgress?: (p: number) => void }) =>
      uploadAssetXhr(projectId, file, fields, onProgress),
    onSuccess: invalidate,
  });
}

export function useUpdateAsset(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedMediaAsset }) => updateAsset(projectId, id, body),
    onSuccess: invalidate,
  });
}

export function useShareAsset(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => shareAsset(projectId, id), onSuccess: invalidate });
}

export function useUnshareAsset(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => unshareAsset(projectId, id), onSuccess: invalidate });
}

export function useCreateAssetLink(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ assetId, body }: { assetId: string; body: AssetLinkCreate }) => createAssetLink(projectId, assetId, body),
    onSuccess: invalidate,
  });
}

export function useDeleteAssetLink(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ assetId, linkId }: { assetId: string; linkId: string }) => deleteAssetLink(projectId, assetId, linkId),
    onSuccess: invalidate,
  });
}

export function useDeleteAsset(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => deleteAsset(projectId, id), onSuccess: invalidate });
}
