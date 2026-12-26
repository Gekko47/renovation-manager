"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { getMyMembership } from "@/lib/project-access";
import { matchRoute } from "@/lib/route-params";

import {
  fetchProjectDetail,
  navigationProjectKeys,
  type ProjectDetail,
} from "./api";
import {
  buildBreadcrumbs,
  type BreadcrumbItem,
  type BreadcrumbNames,
} from "./breadcrumbs";
import { defaultProjectLanding } from "./landing";
import { readRememberedTab } from "./storage";

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return value as Record<string, unknown>;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function findProjectRecord(
  queryClient: ReturnType<typeof useQueryClient>,
  projectId: string,
): Record<string, unknown> | null {
  for (const query of queryClient.getQueryCache().getAll()) {
    const key = query.queryKey;
    if (key[0] === "projects" && key[1] === projectId && key.length === 2) {
      const record = asRecord(query.state.data);
      if (record && asString(record.name)) return record;
    }
  }
  return null;
}

function findProjectRecordById(
  queryClient: ReturnType<typeof useQueryClient>,
  projectId: string,
  section: string,
  id: string | null | undefined,
): Record<string, unknown> | null {
  if (!id) return null;
  for (const query of queryClient.getQueryCache().getAll()) {
    const key = query.queryKey;
    if (key[0] !== "projects" || key[1] !== projectId || key[2] !== section) {
      continue;
    }
    const record = asRecord(query.state.data);
    if (!record) continue;
    if (key[3] === id) {
      const direct = asRecord(record);
      if (direct && asString(direct.id) === id) return direct;
    }
    const directId = asString(record.id);
    if (directId === id) return record;
    const results = record.results;
    if (Array.isArray(results)) {
      for (const item of results) {
        const itemRecord = asRecord(item);
        if (itemRecord && asString(itemRecord.id) === id) return itemRecord;
      }
    }
  }
  return null;
}

function findComparisonRecord(
  queryClient: ReturnType<typeof useQueryClient>,
  projectId: string,
  requirementId: string | null | undefined,
): Record<string, unknown> | null {
  if (!requirementId) return null;
  for (const query of queryClient.getQueryCache().getAll()) {
    const key = query.queryKey;
    if (
      key[0] !== "projects" ||
      key[1] !== projectId ||
      key[2] !== "requirements" ||
      key[3] !== requirementId
    ) {
      continue;
    }
    const record = asRecord(query.state.data);
    if (record && asString(record.requirement_name)) return record;
  }
  return null;
}

function formatVisitDate(value: unknown): string | null {
  const raw = asString(value);
  if (!raw) return null;
  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
  if (!parts) return raw;
  const date = new Date(`${raw}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function breadcrumbNamesFromCache(
  queryClient: ReturnType<typeof useQueryClient>,
  pathname: string,
): BreadcrumbNames {
  const match = matchRoute(pathname);
  if (!match || !match.pattern.startsWith("/projects/{id}")) return {};
  const projectId = match.params.id;
  if (!projectId) return {};
  const params = match.params;
  const names: BreadcrumbNames = {};

  const project = findProjectRecord(queryClient, projectId);
  if (project) {
    names.projectName = asString(project.name);
    const membership = asRecord(project.my_membership);
    const role = asString(membership?.role);
    names.isExternal = role === "builder" || role === "viewer";
  }

  const roomId = params.roomId;
  if (roomId) {
    const room = findProjectRecordById(
      queryClient,
      projectId,
      "rooms",
      roomId,
    );
    names.roomName = asString(room?.name);
  }

  const reqId = params.reqId;
  if (reqId) {
    const requirement = findProjectRecordById(
      queryClient,
      projectId,
      "requirements",
      reqId,
    );
    const comparison = findComparisonRecord(queryClient, projectId, reqId);
    names.requirementId = reqId;
    names.requirementName =
      asString(requirement?.name) ?? asString(comparison?.requirement_name);
    const requirementRoomId = asString(requirement?.room);
    if (requirementRoomId) {
      names.requirementRoomId = requirementRoomId;
      const room = findProjectRecordById(
        queryClient,
        projectId,
        "rooms",
        requirementRoomId,
      );
      names.requirementRoomName = asString(room?.name);
    }
  }

  const optId = params.optId;
  if (optId) {
    const option = findProjectRecordById(
      queryClient,
      projectId,
      "options",
      optId,
    );
    names.optionName = asString(option?.name);
    const optionRequirementId = asString(option?.requirement);
    if (optionRequirementId) {
      names.requirementId = optionRequirementId;
      const requirement = findProjectRecordById(
        queryClient,
        projectId,
        "requirements",
        optionRequirementId,
      );
      if (requirement) {
        names.requirementName = asString(requirement.name);
        const requirementRoomId = asString(requirement.room);
        if (requirementRoomId) {
          names.requirementRoomId = requirementRoomId;
          const room = findProjectRecordById(
            queryClient,
            projectId,
            "rooms",
            requirementRoomId,
          );
          names.requirementRoomName = asString(room?.name);
        }
      }
    }
  }

  const sid = params.sid;
  if (sid) {
    const supplier = findProjectRecordById(
      queryClient,
      projectId,
      "suppliers",
      sid,
    );
    names.supplierName = asString(supplier?.name);
  }

  const vid = params.vid;
  if (vid) {
    const visit = findProjectRecordById(queryClient, projectId, "visits", vid);
    names.visitSupplierName = asString(visit?.supplier_name);
    names.visitDate = formatVisitDate(visit?.visited_on);
    const visitSupplierId = asString(visit?.supplier);
    if (!names.visitSupplierName && visitSupplierId) {
      const supplier = findProjectRecordById(
        queryClient,
        projectId,
        "suppliers",
        visitSupplierId,
      );
      names.visitSupplierName = asString(supplier?.name);
    }
  }

  const oid = params.oid;
  if (oid) {
    const order = findProjectRecordById(
      queryClient,
      projectId,
      "purchase-orders",
      oid,
    );
    names.orderReference = asString(order?.reference);
  }

  const revId = params.revId;
  if (revId) {
    const revision = findProjectRecordById(
      queryClient,
      projectId,
      "schedule-revisions",
      revId,
    );
    const number = revision?.number;
    const title = asString(revision?.title);
    if (typeof number === "number" && title) {
      names.revisionName = `Revision ${number}: ${title}`;
    } else if (title) {
      names.revisionName = title;
    }
  }

  return names;
}

/** Breadcrumb trail from route metadata + already-cached query data only. */
export function useBreadcrumbs(): BreadcrumbItem[] {
  const pathname = usePathname() ?? "/";
  const queryClient = useQueryClient();
  const [, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    let scheduled = false;
    const unsubscribe = queryClient.getQueryCache().subscribe(() => {
      if (scheduled) return;
      scheduled = true;
      queueMicrotask(() => {
        scheduled = false;
        if (active) setVersion((value) => value + 1);
      });
    });
    return () => {
      active = false;
      unsubscribe();
    };
  }, [queryClient]);

  const match = matchRoute(pathname);
  if (!match) return [];
  const names = breadcrumbNamesFromCache(queryClient, pathname);
  return buildBreadcrumbs(pathname, match.params, names);
}

/** Current viewport width, defaulting to desktop during SSR/static export. */
export function useViewportWidth(): number {
  const [width, setWidth] = useState(1024);
  useEffect(() => {
    const update = () => setWidth(window.innerWidth);
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);
  return width;
}

export function useIsPhone(): boolean {
  return useViewportWidth() < 768;
}

export function projectIdFromPathname(pathname: string | null | undefined): string | null {
  const match = matchRoute(pathname ?? "/");
  if (!match || !match.pattern.startsWith("/projects/{id}")) return null;
  return match.params.id ?? null;
}

/** Navigate to a project's viewport/capability-aware default landing. */
export function useOpenProject(
  userId?: string | null,
  { replace = false }: { replace?: boolean } = {},
) {
  const router = useRouter();
  const queryClient = useQueryClient();
  return useCallback(
    async (projectId: string): Promise<void> => {
      const go = (href: string) =>
        replace ? router.replace(href) : router.push(href);
      let detail = queryClient.getQueryData<ProjectDetail>(
        navigationProjectKeys.detail(projectId),
      );
      if (!detail) {
        try {
          detail = await queryClient.fetchQuery({
            queryKey: navigationProjectKeys.detail(projectId),
            queryFn: () => fetchProjectDetail(projectId),
            staleTime: 30_000,
          });
        } catch {
          go(`/projects/${projectId}/rooms`);
          return;
        }
      }
      const target = defaultProjectLanding({
        projectId,
        viewportWidth:
          typeof window === "undefined" ? 1024 : window.innerWidth,
        membership: getMyMembership(detail),
        rememberedTab: readRememberedTab(userId, projectId),
      });
      go(target);
    },
    [queryClient, replace, router, userId],
  );
}

/** Cached (no new fetch) project detail for shell navigation. */
export function useProjectDetail(projectId: string | null | undefined) {
  return useQuery<ProjectDetail>({
    queryKey: navigationProjectKeys.detail(projectId ?? ""),
    queryFn: () => fetchProjectDetail(projectId ?? ""),
    enabled: false,
    staleTime: 30_000,
  });
}
