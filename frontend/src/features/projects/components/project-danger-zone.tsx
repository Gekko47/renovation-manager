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
 * Project Archive/Restore moved from the old shell into Project settings
 * (Danger zone). Only project managers see the controls; existing confirm
 * copy/consequences and API semantics are unchanged.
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
      <section aria-labelledby="danger-zone-heading">
        <h2
          id="danger-zone-heading"
          className="text-section-title font-[620] [font-stretch:106%] text-ink"
        >
          Danger zone
        </h2>
        <p className="mt-1 max-w-[68ch] text-secondary text-slate">
          Archiving makes this project read-only without deleting any data.
          Restore it at any time.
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
            <Button
              variant="secondary"
              onClick={() => setConfirmArchive(true)}
            >
              Archive project
            </Button>
          )}
        </div>
      </section>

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
    </Card>
  );
}
