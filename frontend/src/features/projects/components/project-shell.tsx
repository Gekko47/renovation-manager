"use client";

import Link from "next/link";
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
  "inline-flex min-h-11 items-center rounded-md px-3 text-sm font-medium underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function ProjectNav({ project }: { project: ProjectDetail }) {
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
  const isExternal = membership?.role === "builder" || membership?.role === "viewer";
  return (
    <nav aria-label="Project" className="flex flex-wrap gap-1">
      <Link className={navLinkClass} href={`/projects/${project.id}`}>
        Overview
      </Link>
      {canManageMembers ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/members`}>
          Members
        </Link>
      ) : null}
      <Link className={navLinkClass} href={`/projects/${project.id}/rooms`}>
        Rooms
      </Link>
      <Link
        className={navLinkClass}
        href={`/projects/${project.id}/requirements`}
      >
        {isExternal ? "Approved selections" : "Requirements"}
      </Link>
      {canViewSuppliers ? (
        <Link
          className={navLinkClass}
          href={`/projects/${project.id}/suppliers`}
        >
          Suppliers
        </Link>
      ) : null}
      {canViewVisits ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/visits`}>
          Visits
        </Link>
      ) : null}
      {canViewOrders ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/orders`}>
          Orders
        </Link>
      ) : null}
      {canViewBudget ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/budget`}>
          Budget
        </Link>
      ) : null}
      {canViewSchedules ? (
        <Link
          className={navLinkClass}
          href={`/projects/${project.id}/schedules`}
        >
          Schedules
        </Link>
      ) : null}
      {canCatalog ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/capture`}>
          Capture
        </Link>
      ) : null}
      <Link className={navLinkClass} href={`/projects/${project.id}/files`}>
        Files
      </Link>
      {canManageProject ? (
        <Link
          className={navLinkClass}
          href={`/projects/${project.id}/settings`}
        >
          Settings
        </Link>
      ) : null}
      {canViewAudit ? (
        <Link className={navLinkClass} href={`/projects/${project.id}/audit`}>
          Audit log
        </Link>
      ) : null}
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

      <ProjectNav project={project} />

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
        <div className="flex flex-wrap gap-2">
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
            <Button variant="outline" onClick={() => setConfirmArchive(true)}>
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

      {children}
    </div>
  );
}
