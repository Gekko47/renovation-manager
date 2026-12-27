import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type Supplier = components["schemas"]["Supplier"];
export type PatchedSupplier = components["schemas"]["PatchedSupplier"];
export type SupplierBranch = components["schemas"]["SupplierBranch"];
export type StoreOverview = components["schemas"]["SupplierOverview"];
export type StoreProduct = components["schemas"]["SupplierProduct"];
export type PatchedSupplierBranch = components["schemas"]["PatchedSupplierBranch"];
export type SupplierType = components["schemas"]["SupplierTypeEnum"];

export interface SupplierListParams {
  supplier_type?: SupplierType;
  archived?: boolean;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export interface BranchListParams {
  archived?: boolean;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export async function listSuppliers(projectId: string, params: SupplierListParams = {}): Promise<Paginated<Supplier>> {
  return unwrap<Paginated<Supplier>>(
    api.GET("/api/v1/projects/{project_id}/suppliers/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

/** The store list: last visit and product count per store. */
export async function listStoreOverviews(
  projectId: string,
  params: SupplierListParams = {},
): Promise<Paginated<StoreOverview>> {
  return unwrap<Paginated<StoreOverview>>(
    api.GET("/api/v1/projects/{project_id}/supplier-overviews/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

/** Products offered or seen at one store, sorted by room. */
export async function listStoreProducts(
  projectId: string,
  supplierId: string,
): Promise<Paginated<StoreProduct>> {
  return unwrap<Paginated<StoreProduct>>(
    api.GET("/api/v1/projects/{project_id}/suppliers/{supplier_id}/products/", {
      params: {
        path: { project_id: projectId, supplier_id: supplierId },
        query: { limit: 200 },
      },
    }),
  );
}

export async function getSupplier(projectId: string, id: string): Promise<Supplier> {
  return unwrap<Supplier>(
    api.GET("/api/v1/projects/{project_id}/suppliers/{id}/", { params: { path: { project_id: projectId, id } } }),
  );
}

/** Create bodies use the generated partial (Patched*) types: server-owned
 * fields (id/project/archived_*) are read-only in the schema and must not be
 * sent. The single cast at this API boundary satisfies openapi-fetch's
 * generated request-body type (which reuses the full response schema). */
export type SupplierCreateBody = PatchedSupplier;
export type SupplierBranchCreateBody = PatchedSupplierBranch;

export async function createSupplier(projectId: string, body: SupplierCreateBody): Promise<Supplier> {
  return unwrap<Supplier>(
    api.POST("/api/v1/projects/{project_id}/suppliers/", {
      params: { path: { project_id: projectId } },
      body: body as Supplier,
    }),
  );
}

export async function updateSupplier(projectId: string, id: string, body: PatchedSupplier): Promise<Supplier> {
  return unwrap<Supplier>(
    api.PATCH("/api/v1/projects/{project_id}/suppliers/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function archiveSupplier(projectId: string, id: string): Promise<Supplier> {
  return unwrap<Supplier>(
    api.POST("/api/v1/projects/{project_id}/suppliers/{id}/archive/", { params: { path: { project_id: projectId, id } } }),
  );
}

export async function restoreSupplier(projectId: string, id: string): Promise<Supplier> {
  return unwrap<Supplier>(
    api.POST("/api/v1/projects/{project_id}/suppliers/{id}/restore/", { params: { path: { project_id: projectId, id } } }),
  );
}

export async function listBranches(
  projectId: string,
  supplierId: string,
  params: BranchListParams = {},
): Promise<Paginated<SupplierBranch>> {
  return unwrap<Paginated<SupplierBranch>>(
    api.GET("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/", {
      params: { path: { project_id: projectId, supplier_id: supplierId }, query: params },
    }),
  );
}

export async function getBranch(projectId: string, supplierId: string, id: string): Promise<SupplierBranch> {
  return unwrap<SupplierBranch>(
    api.GET("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/", {
      params: { path: { project_id: projectId, supplier_id: supplierId, id } },
    }),
  );
}

export async function createBranch(
  projectId: string,
  supplierId: string,
  body: SupplierBranchCreateBody,
): Promise<SupplierBranch> {
  return unwrap<SupplierBranch>(
    api.POST("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/", {
      params: { path: { project_id: projectId, supplier_id: supplierId } },
      body: body as SupplierBranch,
    }),
  );
}

export async function updateBranch(
  projectId: string,
  supplierId: string,
  id: string,
  body: PatchedSupplierBranch,
): Promise<SupplierBranch> {
  return unwrap<SupplierBranch>(
    api.PATCH("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/", {
      params: { path: { project_id: projectId, supplier_id: supplierId, id } },
      body,
    }),
  );
}

export async function archiveBranch(projectId: string, supplierId: string, id: string): Promise<SupplierBranch> {
  return unwrap<SupplierBranch>(
    api.POST("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/archive/", {
      params: { path: { project_id: projectId, supplier_id: supplierId, id } },
    }),
  );
}

export async function restoreBranch(projectId: string, supplierId: string, id: string): Promise<SupplierBranch> {
  return unwrap<SupplierBranch>(
    api.POST("/api/v1/projects/{project_id}/suppliers/{supplier_id}/branches/{id}/restore/", {
      params: { path: { project_id: projectId, supplier_id: supplierId, id } },
    }),
  );
}
