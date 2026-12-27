"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  archiveBranch,
  archiveSupplier,
  createBranch,
  createSupplier,
  getBranch,
  getSupplier,
  listBranches,
  listStoreOverviews,
  listStoreProducts,
  listSuppliers,
  restoreBranch,
  restoreSupplier,
  updateBranch,
  updateSupplier,
  type BranchListParams,
  type PatchedSupplier,
  type PatchedSupplierBranch,
  type SupplierBranchCreateBody,
  type SupplierCreateBody,
  type SupplierListParams,
} from "./api";

export const supplierKeys = {
  suppliers: (id: string, params: SupplierListParams) => ["projects", id, "suppliers", params] as const,
  overviews: (id: string, params: SupplierListParams) =>
    ["projects", id, "suppliers", "overviews", params] as const,
  products: (id: string, supplierId: string) =>
    ["projects", id, "suppliers", supplierId, "products"] as const,
  supplier: (id: string, supplierId: string) => ["projects", id, "suppliers", supplierId] as const,
  branches: (id: string, supplierId: string, params: BranchListParams) =>
    ["projects", id, "suppliers", supplierId, "branches", params] as const,
  branch: (id: string, supplierId: string, branchId: string) =>
    ["projects", id, "suppliers", supplierId, "branches", branchId] as const,
};

export function useSuppliers(projectId: string, params: SupplierListParams = {}, enabled = true) {
  return useQuery({
    queryKey: supplierKeys.suppliers(projectId, params),
    queryFn: () => listSuppliers(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useStoreOverviews(
  projectId: string,
  params: SupplierListParams = {},
  enabled = true,
) {
  return useQuery({
    queryKey: supplierKeys.overviews(projectId, params),
    queryFn: () => listStoreOverviews(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useStoreProducts(projectId: string, supplierId: string) {
  return useQuery({
    queryKey: supplierKeys.products(projectId, supplierId),
    queryFn: () => listStoreProducts(projectId, supplierId),
    enabled: Boolean(projectId && supplierId),
  });
}

export function useSupplier(projectId: string, supplierId: string, enabled = true) {
  return useQuery({
    queryKey: supplierKeys.supplier(projectId, supplierId),
    queryFn: () => getSupplier(projectId, supplierId),
    enabled: Boolean(projectId && supplierId) && enabled,
  });
}

export function useBranches(projectId: string, supplierId: string, params: BranchListParams = {}, enabled = true) {
  return useQuery({
    queryKey: supplierKeys.branches(projectId, supplierId, params),
    queryFn: () => listBranches(projectId, supplierId, params),
    enabled: Boolean(projectId && supplierId) && enabled,
  });
}

export function useBranch(projectId: string, supplierId: string, branchId: string, enabled = true) {
  return useQuery({
    queryKey: supplierKeys.branch(projectId, supplierId, branchId),
    queryFn: () => getBranch(projectId, supplierId, branchId),
    enabled: Boolean(projectId && supplierId && branchId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "suppliers"] });
    // L8: supplier archive/restore (and edits) change which supplier-linked
    // assets are visible, so refresh the assets prefix too.
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "assets"] });
  };
}

export function useCreateSupplier(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: SupplierCreateBody) => createSupplier(projectId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateSupplier(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedSupplier }) => updateSupplier(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveSupplier(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => archiveSupplier(projectId, id), onSuccess: invalidate });
}
export function useRestoreSupplier(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({ mutationFn: (id: string) => restoreSupplier(projectId, id), onSuccess: invalidate });
}
export function useCreateBranch(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ supplierId, body }: { supplierId: string; body: SupplierBranchCreateBody }) =>
      createBranch(projectId, supplierId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateBranch(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ supplierId, id, body }: { supplierId: string; id: string; body: PatchedSupplierBranch }) =>
      updateBranch(projectId, supplierId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveBranch(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ supplierId, id }: { supplierId: string; id: string }) => archiveBranch(projectId, supplierId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreBranch(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ supplierId, id }: { supplierId: string; id: string }) => restoreBranch(projectId, supplierId, id),
    onSuccess: invalidate,
  });
}
