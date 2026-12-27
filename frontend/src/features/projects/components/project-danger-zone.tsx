"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import {
  apiErrorMessage,
  getMyMembership,
  hasCapability,
  type ProjectDetail,
} from "../api";
import { useArchiveProject, useRestoreProject } from "../hooks";
import { ConfirmDialog } from "./confirm-dialog";

/**
 * Archive or restore the project, for project managers only.
 */
export function ProjectDangerZone({ project }: { project: ProjectDetail }) {
  const membership = getMyMembership(project);
  const canManageProject = hasCapability(membership, "project.manage");
  const archive = useArchiveProject(project.id);
  const restore = useRestoreProject(project.id);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (!canManageProject) return null;
  const isArchived = project.status === "archived";

  return (
    <Card>
      <section aria-labelledby="archive-heading">
        <h2
          id="archive-heading"
          className="text-section-title font-[620] [font-stretch:106%] text-ink"
        >
          {isArchived ? "Restore project" : "Archive project"}
        </h2>
        <p className="mt-1 max-w-[68ch] text-secondary text-slate">
          {isArchived
            ? "This project is archived and cannot be changed. Builders and viewers cannot open it. Restore it to continue, and they get their access back."
            : "Finished? Owners and editors can still read an archived project, but nobody can change it. Builders and viewers lose access. Nothing is deleted, and you can restore it."}
        </p>
        {actionError ? (
          <p role="alert" className="mt-3 text-secondary text-danger">
            {actionError}
          </p>
        ) : null}
        <div className="mt-4">
          {isArchived ? (
            <Button
              variant="secondary"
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
            <Button variant="secondary" onClick={() => setConfirmArchive(true)}>
              Archive project
            </Button>
          )}
        </div>
      </section>

      <ConfirmDialog
        open={confirmArchive}
        title="Archive this project?"
        description="Nobody can change it, and builders and viewers cannot open it, until you restore it. Nothing is deleted."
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
    </Card>
  );
}
