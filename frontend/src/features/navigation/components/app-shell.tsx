"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { useMe } from "@/components/auth-guard";
import { AddProvider } from "@/features/capture/add-context";
import { AddSheet } from "@/features/capture/components/add-sheet";
import { useSignOutGuard } from "@/features/capture/components/sign-out-guard";
import { CaptureQueueProvider } from "@/features/capture/queue";
import { usePhotoSummary } from "@/features/photos/hooks";
import { api, unwrap } from "@/lib/api/client";
import { getMyMembership, isExternalRole } from "@/lib/project-access";

import { fetchProjectDetail, navigationProjectKeys } from "../api";
import { projectIdFromPathname } from "../hooks";
import { tabForProjectPath } from "../landing";
import { buildNavGroups, canAdd, type NavMembership } from "../nav.config";
import { readPreferences, writePreferences, writeRememberedTab } from "../storage";
import { AppHeader } from "./app-header";
import { BottomTabs } from "./bottom-tabs";
import { LowStorageNotice } from "./low-storage-notice";
import { SideMenu } from "./side-menu";

/** Persistent app shell; also uploads what is still waiting on this device. */
export function AppShell({ children }: { children: ReactNode }) {
  const { data: me } = useMe();
  return (
    <CaptureQueueProvider userId={me?.id ?? null}>
      <Shell>{children}</Shell>
    </CaptureQueueProvider>
  );
}

/** Header, side drawer/sidebar, bottom tabs, one <main>. */
function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "/";
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const userId = me?.id ?? null;
  const projectId = projectIdFromPathname(pathname);
  const projectQuery = useQuery({
    queryKey: navigationProjectKeys.detail(projectId ?? ""),
    queryFn: () => fetchProjectDetail(projectId ?? ""),
    enabled: Boolean(projectId),
    staleTime: 30_000,
  });
  const project = projectQuery.data;
  const membership: NavMembership | null = getMyMembership(project);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(() =>
    Boolean(readPreferences(userId).sidebarCollapsed),
  );
  const menuButtonRef = useRef<HTMLButtonElement>(null);

  const openedProjectId = project && membership ? project.id : null;
  useEffect(() => {
    if (openedProjectId) {
      writePreferences(userId, { lastProjectId: openedProjectId });
    }
  }, [openedProjectId, userId]);

  useEffect(() => {
    if (!projectId || !membership) return;
    if (isExternalRole(membership.role)) return;
    const tab = tabForProjectPath(pathname, projectId);
    if (tab) writeRememberedTab(userId, projectId, tab);
  }, [membership, pathname, projectId, userId]);

  const { confirmSignOut, signOutDialog } = useSignOutGuard();

  async function signOut() {
    if (!(await confirmSignOut())) return;
    try {
      await unwrap(api.POST("/api/v1/auth/logout/"));
    } catch {
      // Session may already be gone; always return to login.
    }
    queryClient.clear();
    router.push("/login");
  }

  const { data: photoSummary } = usePhotoSummary(
    projectId ?? "",
    Boolean(membership) && !isExternalRole(membership?.role),
  );
  const badges = {
    photos: (photoSummary?.unplaced ?? 0) + (photoSummary?.several_rooms ?? 0),
  };

  const groups = buildNavGroups({
    membership,
    projectId,
    pathname,
  });

  function handleToggleCollapsed() {
    setCollapsed((current) => {
      const next = !current;
      writePreferences(userId, { sidebarCollapsed: next });
      return next;
    });
  }

  return (
    <AddProvider
      sheet={({ start, onClose }) =>
        projectId && canAdd(membership) ? (
          <AddSheet projectId={projectId} start={start} onClose={onClose} />
        ) : null
      }
    >
      <div className="min-h-screen bg-plaster">
        <AppHeader
          projectId={projectId}
          membership={membership}
          user={me}
          onOpenMenu={() => setDrawerOpen(true)}
          onSignOut={signOut}
          menuButtonRef={menuButtonRef}
        />
        <div className="flex">
          <SideMenu
            groups={groups}
            badges={badges}
            projectId={projectId}
            projectName={project?.name ?? null}
            collapsed={collapsed}
            onToggleCollapsed={handleToggleCollapsed}
            drawerOpen={drawerOpen}
            onDrawerOpenChange={setDrawerOpen}
            onSignOut={signOut}
            returnFocusRef={menuButtonRef}
          />
          <main
            id="main-content"
            tabIndex={-1}
            className="min-w-0 flex-1 focus:outline-none"
          >
            <div className="mx-auto w-full max-w-wide px-page py-6 pb-[calc(var(--spacing-tabbar)+env(safe-area-inset-bottom)+1.5rem)] md:px-page-md md:pb-6">
              <LowStorageNotice />
              {children}
            </div>
          </main>
        </div>
        {projectId ? (
          <BottomTabs
            projectId={projectId}
            membership={membership}
            pathname={pathname}
            badges={badges}
          />
        ) : null}
        {signOutDialog}
      </div>
    </AddProvider>
  );
}
