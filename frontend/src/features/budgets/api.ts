import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import {
  apiErrorMessage,
  hasCapability,
  type Paginated,
} from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type BudgetSummary = components["schemas"]["BudgetSummary"];
export type BudgetSummaryRow = components["schemas"]["BudgetSummaryRow"];
export type BudgetAllocation = components["schemas"]["BudgetAllocation"];
export type PatchedBudgetAllocation =
  components["schemas"]["PatchedBudgetAllocationPatch"];

export type AllocationCreateBody = components["schemas"]["BudgetAllocationCreate"];

export interface AllocationListParams {
  limit?: number;
  offset?: number;
}

export async function getBudgetSummary(
  projectId: string,
): Promise<BudgetSummary> {
  return unwrap<BudgetSummary>(
    api.GET("/api/v1/projects/{project_id}/budget/", {
      params: { path: { project_id: projectId } },
    }),
  );
}

export async function listAllocations(
  projectId: string,
  params: AllocationListParams = {},
): Promise<Paginated<BudgetAllocation>> {
  return unwrap<Paginated<BudgetAllocation>>(
    api.GET("/api/v1/projects/{project_id}/budget/allocations/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export async function createAllocation(
  projectId: string,
  body: AllocationCreateBody,
): Promise<BudgetAllocation> {
  return unwrap<BudgetAllocation>(
    api.POST("/api/v1/projects/{project_id}/budget/allocations/", {
      params: { path: { project_id: projectId } },
      body,
    }),
  );
}

export async function updateAllocation(
  projectId: string,
  id: string,
  body: PatchedBudgetAllocation,
): Promise<BudgetAllocation> {
  return unwrap<BudgetAllocation>(
    api.PATCH("/api/v1/projects/{project_id}/budget/allocations/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}
