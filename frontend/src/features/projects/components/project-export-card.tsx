"use client";

import { Download } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { formatBytes } from "@/lib/bytes";
import { formatDay } from "@/lib/dates";

import {
  apiErrorMessage,
  exportDownloadUrl,
  getMyMembership,
  hasCapability,
  type ProjectDetail,
  type ProjectExport,
} from "../api";
import { useCreateExport, useLatestExport } from "../hooks";

const FAILURES: Record<string, string> = {
  not_enough_space: "The server does not have enough free space to make the download.",
};

function Latest({ projectId, latest }: { projectId: string; latest: ProjectExport }) {
  if (latest.status === "generating") {
    return (
      <p role="status" className="text-secondary text-ink">
        Collecting everything. This can take a few minutes with many photos; you can leave
        this page.
      </p>
    );
  }
  if (latest.status === "failed") {
    return (
      <p role="alert" className="text-secondary font-medium text-danger">
        {FAILURES[latest.error_code] ?? "The download could not be made. Try again."}
      </p>
    );
  }
  if (latest.status === "expired" || !latest.ready_at || !latest.expires_at) {
    return (
      <p className="text-secondary text-slate">
        The last download was removed after a week. Make a new one.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <a
        className="relative inline-flex min-h-11 items-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
        href={exportDownloadUrl(projectId, latest.id)}
        download
      >
        <Download aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
        Download zip ({formatBytes(latest.size_bytes)})
      </a>
      <p className="text-secondary text-slate">
        Made {formatDay(latest.ready_at)}, available until {formatDay(latest.expires_at)}.
      </p>
    </div>
  );
}

/** Everything in the project as spreadsheets and photos, for owners only. */
export function ProjectExportCard({ project }: { project: ProjectDetail }) {
  if (!hasCapability(getMyMembership(project), "project.manage")) return null;
  return <ExportCard projectId={project.id} />;
}

function ExportCard({ projectId }: { projectId: string }) {
  const { data: latest, isLoading, error: loadError } = useLatestExport(projectId);
  const create = useCreateExport(projectId);
  const [error, setError] = useState<string | null>(null);
  const generating = latest?.status === "generating";

  return (
    <Card>
      <section aria-labelledby="export-heading" className="space-y-4">
        <div>
          <h2
            id="export-heading"
            className="text-section-title font-[620] [font-stretch:106%] text-ink"
          >
            Download everything
          </h2>
          <p className="mt-1 max-w-[68ch] text-secondary text-slate">
            One zip file with spreadsheets of the rooms, items, alternatives, prices and
            decisions, and all photos. It includes prices and internal notes, so take care
            who you give it to.
          </p>
        </div>
        {latest ? <Latest projectId={projectId} latest={latest} /> : null}
        {error || loadError ? (
          <p role="alert" className="text-secondary font-medium text-danger">
            {error ?? apiErrorMessage(loadError, "Could not load the last download.")}
          </p>
        ) : null}
        {generating ? null : (
          <Button
            variant="secondary"
            disabled={create.isPending || isLoading}
            onClick={async () => {
              setError(null);
              try {
                await create.mutateAsync();
              } catch (err) {
                setError(apiErrorMessage(err, "Could not start the download."));
              }
            }}
          >
            {latest ? "Make a new download" : "Prepare download"}
          </Button>
        )}
      </section>
    </Card>
  );
}
