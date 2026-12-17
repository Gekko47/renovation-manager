"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api/client";

import {
  apiErrorMessage,
  getMyMembership,
  hasCapability,
  type ProjectDetail,
} from "../api";
import { useArchiveProject, useProject, useRestoreProject } from "../hooks";
import { ConfirmDialog } from "./confirm-dialog";
import { ErrorState, LoadingState, NotFoundState } from "./states";

const navLinkClass =
  "flex min-h-9 items-center rounded-sm border-l-2 border-transparent px-3 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-900 motion-reduce:transition-none";

export function ProjectNav({ project }: { project: ProjectDetail }) {
  const pathname = usePathname() ?? "";
  const membership = getMyMembership(project);
  const canManageMembers = hasCapability(membership, "members.manage");
  const canManageProject = hasCapability(membership, "project.manage");
  const canCatalog = hasCapability(membership, "catalog.write");
  const canViewAudit = hasCapability(membership, "audit.view");
  const canViewSuppliers = hasCapability(membership, "internal.view");
  const canViewVisits = hasCapability(membership, "internal.view");
  const canViewOrders = hasCapability(membership, "orders.view");
  const canViewBudget = hasCapability(membership, "budget.view");
  const canViewSchedules = hasCapability(membership, "schedules.view");
  // ADR 0025: external members (builder/viewer) get the builder portal nav:
  // no Members/Suppliers/Visits/Settings/Audit; requirements are labelled
  // "Approved selections" (backend restricts them to EXTERNAL_VISIBLE).
  const isExternal =
    membership?.role === "builder" || membership?.role === "viewer";
  const base = `/projects/${project.id}`;
  const active = (href: string) =>
    pathname === href || pathname.startsWith(`${href}/`);
  const itemClass = (href: string, exact = false) =>
    `${navLinkClass} ${
      (exact ? pathname === href : active(href))
        ? "border-emerald-900 bg-emerald-50/70 pl-2.5 text-emerald-950"
        : "text-neutral-700 hover:bg-stone-50 hover:text-neutral-950"
    }`;
  const link = (href: string, label: string, exact = false) => (
    <Link
      key={href}
      className={itemClass(href, exact)}
      href={href}
      aria-current={
        exact
          ? pathname === href
            ? "page"
            : undefined
          : active(href)
            ? "page"
            : undefined
      }
    >
      {label}
    </Link>
  );

  return (
    <nav aria-label="Project" className="space-y-6">
      <div className="space-y-1">
        <p className="px-3 text-xs font-medium text-neutral-500">Renovation</p>
        {link(`${base}/rooms`, "Rooms")}
        {link(
          `${base}/requirements`,
          isExternal ? "Approved selections" : "Renovation items",
        )}
        {canViewVisits ? link(`${base}/visits`, "Store visits") : null}
        {canCatalog ? link(`${base}/capture`, "Capture a product") : null}
      </div>
      <details className="group rounded-md border border-neutral-200 p-2">
        <summary className="flex min-h-10 cursor-pointer list-none items-center justify-between rounded px-2 text-sm font-medium text-neutral-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 [&::-webkit-details-marker]:hidden">
          Project tools
          <span
            aria-hidden="true"
            className="text-neutral-500 group-open:rotate-90"
          >
            ›
          </span>
        </summary>
        <div className="mt-1 space-y-1">
          {link(base, "Project overview", true)}
          {canViewSuppliers ? link(`${base}/suppliers`, "Suppliers") : null}
          {canViewBudget ? link(`${base}/budget`, "Budget") : null}
          {canViewOrders ? link(`${base}/orders`, "Orders") : null}
          {canViewSchedules ? link(`${base}/schedules`, "Schedules") : null}
          {link(`${base}/files`, "Files")}
          {canManageMembers ? link(`${base}/members`, "Members") : null}
          {canManageProject ? link(`${base}/settings`, "Settings") : null}
          {canViewAudit ? link(`${base}/audit`, "Audit log") : null}
          {link("/account", "Account settings", true)}
        </div>
      </details>
    </nav>
  );
}

export function ProjectShell({
  projectId,
  children,
}: {
  projectId: string;
  children?: ReactNode;
}) {
  const { data: project, isLoading, error } = useProject(projectId);
  const archive = useArchiveProject(projectId);
  const restore = useRestoreProject(projectId);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <LoadingState label="Loading project…" />;
  if (error) {
    if (
      error instanceof ApiError &&
      (error.status === 404 || error.status === 403)
    ) {
      return <NotFoundState />;
    }
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this project.")}
      />
    );
  }
  if (!project) return <NotFoundState />;

  const membership = getMyMembership(project);
  const canManageProject = hasCapability(membership, "project.manage");
  const isArchived = project.status === "archived";

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm">
          <Link
            className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href="/projects"
          >
            All projects
          </Link>
        </p>
        <h1 className="mt-1 text-2xl font-semibold">{project.name}</h1>
        <p className="mt-1 text-sm text-neutral-600">
          Status:{" "}
          <span className="font-medium text-neutral-900">{project.status}</span>
          {membership?.role ? (
            <>
              {" · Your role: "}
              <span className="font-medium text-neutral-900">
                {membership.role}
              </span>
            </>
          ) : null}
          {membership?.role === "builder" || membership?.role === "viewer" ? (
            <>
              {" · "}
              <span className="font-medium text-neutral-900">
                Shared with you
              </span>
            </>
          ) : null}
          {project.currency ? (
            <>
              {" · Currency: "}
              <span className="font-medium text-neutral-900">
                {project.currency}
              </span>
            </>
          ) : null}
          {project.price_basis ? (
            <>
              {" · Prices: "}
              <span className="font-medium text-neutral-900">
                {project.price_basis === "inclusive" ? "inc. tax" : "ex. tax"}
              </span>
            </>
          ) : null}
        </p>
        {project.description ? (
          <p className="mt-2 text-sm text-neutral-700">{project.description}</p>
        ) : null}
        {project.address ? (
          <p className="mt-1 text-sm text-neutral-700">{project.address}</p>
        ) : null}
      </div>

      <div className="lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:items-start lg:gap-8">
        <details className="mb-4 rounded-md border border-neutral-200 bg-white p-3 lg:hidden">
          <summary className="flex min-h-11 cursor-pointer items-center justify-between px-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-900">
            Project menu <span aria-hidden="true">⌄</span>
          </summary>
          <div className="mt-2 border-t border-neutral-200 pt-3">
            <ProjectNav project={project} />
          </div>
        </details>
        <aside className="sticky top-4 hidden self-start rounded-md border border-neutral-200 bg-white p-4 lg:block">
          <ProjectNav project={project} />
          {canManageProject ? (
            <div className="mt-4 border-t border-neutral-200 pt-3">
              {isArchived ? (
                <Button
                  variant="outline"
                  disabled={restore.isPending}
                  onClick={async () => {
                    setActionError(null);
                    try {
                      await restore.mutateAsync();
                    } catch (err) {
                      setActionError(
                        apiErrorMessage(err, "Could not restore this project."),
                      );
                    }
                  }}
                >
                  Restore project
                </Button>
              ) : (
                <Button
                  variant="outline"
                  onClick={() => setConfirmArchive(true)}
                >
                  Archive project
                </Button>
              )}
            </div>
          ) : null}
        </aside>

        <div className="min-w-0 space-y-4">
          {isArchived ? (
            <p
              role="status"
              className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
            >
              This project is archived. You can still view it, but changes are
              blocked until it is restored.
            </p>
          ) : null}
          {canManageProject ? (
            <div className="lg:hidden">
              {isArchived ? (
                <Button
                  variant="outline"
                  disabled={restore.isPending}
                  onClick={async () => {
                    setActionError(null);
                    try {
                      await restore.mutateAsync();
                    } catch (err) {
                      setActionError(
                        apiErrorMessage(err, "Could not restore this project."),
                      );
                    }
                  }}
                >
                  Restore project
                </Button>
              ) : (
                <Button
                  variant="outline"
                  onClick={() => setConfirmArchive(true)}
                >
                  Archive project
                </Button>
              )}
            </div>
          ) : null}
          {actionError ? (
            <p role="alert" className="text-sm text-red-700">
              {actionError}
            </p>
          ) : null}

          {children}
        </div>
      </div>

      <ConfirmDialog
        open={confirmArchive}
        title="Archive this project?"
        description="Archiving makes this project read-only: it stays in your project lists, but writes are blocked until it is restored. Members keep their access when it is restored. This does not delete any data."
        confirmLabel="Archive project"
        pending={archive.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archive.mutateAsync();
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(
              apiErrorMessage(err, "Could not archive this project."),
            );
          }
        }}
      />
    </div>
  );
}
