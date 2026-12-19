"use client";

import Link from "next/link";
import type { MouseEvent, ReactNode } from "react";

import { useMe } from "@/components/auth-guard";
import { getMyMembership } from "@/lib/project-access";

import {
  useOpenProject,
  useProjectDetail,
  useViewportWidth,
} from "../hooks";
import { defaultProjectLanding } from "../landing";
import { readRememberedTab } from "../storage";

/**
 * Project-list/project-switcher link to a project's default landing:
 * external members → Approved selections; phone/internal → Stores (`/visits`)
 * or Rooms; desktop → Rooms. Membership comes from cached detail only; if it
 * is not cached yet, one project detail request runs on click (never per row).
 */
export function ProjectEntryLink({
  projectId,
  className,
  children,
}: {
  projectId: string;
  className?: string;
  children: ReactNode;
}) {
  const { data: me } = useMe();
  const viewportWidth = useViewportWidth();
  const detailQuery = useProjectDetail(projectId);
  const openProject = useOpenProject(me?.id ?? null);
  const rememberedTab = readRememberedTab(me?.id, projectId);

  const href = defaultProjectLanding({
    projectId,
    viewportWidth,
    membership: getMyMembership(detailQuery.data),
    rememberedTab,
  });

  async function onClick(event: MouseEvent<HTMLAnchorElement>) {
    if (
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey ||
      event.button !== 0
    ) {
      return;
    }
    event.preventDefault();
    await openProject(projectId);
  }

  return (
    <Link href={href} className={className} onClick={onClick}>
      {children}
    </Link>
  );
}
