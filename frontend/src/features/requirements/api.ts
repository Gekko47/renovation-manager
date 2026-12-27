import { api, ifMatch, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type Category = components["schemas"]["Category"];
export type PatchedCategory = components["schemas"]["PatchedCategory"];
export type Room = components["schemas"]["Room"];
export type PatchedRoom = components["schemas"]["PatchedRoom"];
/** The name may be left out when adding; the server always sends one back. */
export type Requirement = components["schemas"]["Requirement"] & { name: string };
type Answer<T> = Promise<{ data?: T; error?: unknown; response: Response }>;
const unwrapNamed = <T>(answer: Answer<unknown>) => unwrap<T>(answer as Answer<T>);
export type PatchedRequirement = components["schemas"]["PatchedRequirement"];
export type TimelineItem = components["schemas"]["TimelineItem"];
/** @deprecated Unified timeline item (ADR 0021 B1); kept as an alias. */
export type RequirementStatusEvent = TimelineItem;
export type TransitionBody = components["schemas"]["Transition"];
export type Dashboard = components["schemas"]["Dashboard"];
export type DashboardRoom = components["schemas"]["DashboardRoom"];
export type RoomItem = components["schemas"]["RoomItem"];
export type RoomItemGroup = RoomItem["group"];
/** One room, the items that have no room yet, or everything in the project. */
export type RoomItemScope =
  | { room: string }
  | { unassigned: true }
  | { cancelled: boolean };

export interface RequirementListParams {
  room?: string;
  unassigned?: boolean;
  category?: string;
  status?: Requirement["status"];
  priority?: Requirement["priority"];
  archived?: boolean;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export async function getDashboard(projectId: string): Promise<Dashboard> {
  // Backend returns a plain object; schema types the list action as paginated.
  const data = await unwrap<unknown>(
    api.GET("/api/v1/projects/{project_id}/dashboard/", {
      params: { path: { project_id: projectId } },
    }) as unknown as Promise<{
      data?: unknown;
      error?: unknown;
      response: Response;
    }>,
  );
  return data as Dashboard;
}

export async function listCategories(projectId: string, archived = false): Promise<Paginated<Category>> {
  return unwrap<Paginated<Category>>(
    api.GET("/api/v1/projects/{project_id}/categories/", {
      params: { path: { project_id: projectId }, query: { archived } },
    }),
  );
}

export async function createCategory(projectId: string, body: Category): Promise<Category> {
  return unwrap<Category>(
    api.POST("/api/v1/projects/{project_id}/categories/", {
      params: { path: { project_id: projectId } },
      body,
    }),
  );
}

export async function updateCategory(projectId: string, id: string, body: PatchedCategory): Promise<Category> {
  return unwrap<Category>(
    api.PATCH("/api/v1/projects/{project_id}/categories/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function archiveCategory(projectId: string, id: string): Promise<Category> {
  return unwrap<Category>(
    api.POST("/api/v1/projects/{project_id}/categories/{id}/archive/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function restoreCategory(projectId: string, id: string): Promise<Category> {
  return unwrap<Category>(
    api.POST("/api/v1/projects/{project_id}/categories/{id}/restore/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function listRooms(projectId: string, archived = false): Promise<Paginated<Room>> {
  return unwrap<Paginated<Room>>(
    api.GET("/api/v1/projects/{project_id}/rooms/", {
      params: { path: { project_id: projectId }, query: { archived, limit: 200 } },
    }),
  );
}

export async function listRoomItems(projectId: string, scope: RoomItemScope): Promise<Paginated<RoomItem>> {
  const page = (offset: number) =>
    unwrap<Paginated<RoomItem>>(
      api.GET("/api/v1/projects/{project_id}/room-items/", {
        params: {
          path: { project_id: projectId },
          query: { ...scope, limit: 200, offset: offset || undefined },
        },
      }),
    );
  const list = await page(0);
  // Grouping needs every item, not only the first page.
  while (list.results.length < list.count) {
    const next = await page(list.results.length);
    if (next.results.length === 0) break;
    list.results = [...list.results, ...next.results];
  }
  return list;
}

export async function getRoom(projectId: string, id: string): Promise<Room> {
  return unwrap<Room>(
    api.GET("/api/v1/projects/{project_id}/rooms/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function createRoom(projectId: string, body: Room): Promise<Room> {
  return unwrap<Room>(
    api.POST("/api/v1/projects/{project_id}/rooms/", {
      params: { path: { project_id: projectId } },
      body,
    }),
  );
}

export async function updateRoom(projectId: string, id: string, body: PatchedRoom): Promise<Room> {
  return unwrap<Room>(
    api.PATCH("/api/v1/projects/{project_id}/rooms/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function archiveRoom(projectId: string, id: string): Promise<Room> {
  return unwrap<Room>(
    api.POST("/api/v1/projects/{project_id}/rooms/{id}/archive/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function restoreRoom(projectId: string, id: string): Promise<Room> {
  return unwrap<Room>(
    api.POST("/api/v1/projects/{project_id}/rooms/{id}/restore/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function listRequirements(
  projectId: string,
  params: RequirementListParams = {},
): Promise<Paginated<Requirement>> {
  return unwrapNamed<Paginated<Requirement>>(
    api.GET("/api/v1/projects/{project_id}/requirements/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export async function getRequirement(projectId: string, id: string): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.GET("/api/v1/projects/{project_id}/requirements/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

/** Without a name the server names the item after its type. */
export type NewRequirement = Pick<Requirement, "category" | "quantity"> & Partial<Requirement>;

export async function createRequirement(
  projectId: string,
  body: NewRequirement,
  idempotencyKey?: string,
): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.POST("/api/v1/projects/{project_id}/requirements/", {
      params: { path: { project_id: projectId } },
      body: body as Requirement,
      headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
    }),
  );
}

export async function updateRequirement(
  projectId: string,
  id: string,
  body: PatchedRequirement,
  /** `updated_at` of the version that was edited; the save fails if it changed since. */
  version?: string,
): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.PATCH("/api/v1/projects/{project_id}/requirements/{id}/", {
      params: { path: { project_id: projectId, id }, header: ifMatch(version) },
      body,
    }),
  );
}

export async function archiveRequirement(projectId: string, id: string): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.POST("/api/v1/projects/{project_id}/requirements/{id}/archive/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function restoreRequirement(projectId: string, id: string): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.POST("/api/v1/projects/{project_id}/requirements/{id}/restore/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function transitionRequirement(projectId: string, id: string, body: TransitionBody): Promise<Requirement> {
  return unwrapNamed<Requirement>(
    api.POST("/api/v1/projects/{project_id}/requirements/{id}/transition/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function getRequirementHistory(projectId: string, id: string): Promise<TimelineItem[]> {
  const data = await unwrap<unknown>(
    api.GET("/api/v1/projects/{project_id}/requirements/{id}/history/", {
      params: { path: { project_id: projectId, id } },
    }) as unknown as Promise<{
      data?: unknown;
      error?: unknown;
      response: Response;
    }>,
  );
  // Schema types history as paginated in some generators; accept both shapes.
  const maybe = data as { results?: TimelineItem[] };
  return Array.isArray(data) ? (data as TimelineItem[]) : (maybe.results ?? []);
}
