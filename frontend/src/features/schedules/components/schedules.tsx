"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  ForbiddenState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import {
  useCategories,
  useRequirements,
  useRooms,
} from "@/features/requirements";

import {
  apiErrorMessage,
  reportUrl,
  revisionCsvUrl,
  revisionPdfUrl,
  type ScheduleRevision,
} from "../api";
import { useIssueRevision, useRevision, useRevisions } from "../hooks";
import { issueRevisionSchema, type IssueRevisionValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function statusLabel(status: string): string {
  if (status === "ready") return "Ready";
  if (status === "failed") return "Failed";
  return "Generating…";
}

export function RevisionDownloads({
  projectId,
  revision,
}: {
  projectId: string;
  revision: ScheduleRevision;
}) {
  if (revision.status === "generating") {
    return (
      <p role="status" className="text-sm text-neutral-700">
        Generating files…
      </p>
    );
  }
  if (revision.status === "failed") {
    return (
      <p role="alert" className="text-sm text-red-700">
        Generation failed. Issue a new revision to retry.
      </p>
    );
  }
  return (
    <div className="flex flex-wrap gap-2">
      <a
        className="inline-flex min-h-11 items-center rounded-md bg-neutral-900 px-4 text-sm font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
        href={revisionPdfUrl(projectId, revision.id)}
      >
        Download PDF
      </a>
      <a
        className="inline-flex min-h-11 items-center rounded-md border border-neutral-300 px-4 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
        href={revisionCsvUrl(projectId, revision.id)}
      >
        Download CSV
      </a>
    </div>
  );
}

function IssueForm({ projectId }: { projectId: string }) {
  const issue = useIssueRevision(projectId);
  const rooms = useRooms(projectId);
  const categories = useCategories(projectId);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [pending, setPending] = useState<IssueRevisionValues | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const form = useForm<IssueRevisionValues>({
    resolver: zodResolver(issueRevisionSchema),
    defaultValues: {
      title: "",
      notes: "",
      room_id: "",
      category_id: "",
      include_prices: false,
      shared_with_external: false,
    },
  });

  async function doIssue(values: IssueRevisionValues) {
    setError(null);
    const scope_filter: Record<string, string[]> = {};
    if (values.room_id) scope_filter.room_ids = [values.room_id];
    if (values.category_id) scope_filter.category_ids = [values.category_id];
    try {
      await issue.mutateAsync({
        body: {
          title: values.title,
          notes: values.notes || "",
          scope_filter,
          include_prices: values.include_prices,
          shared_with_external: values.shared_with_external,
        },
        idempotencyKey,
      });
      form.reset();
      setConfirmOpen(false);
      setPending(null);
    } catch (err) {
      setError(apiErrorMessage(err, "Could not issue this revision."));
    }
  }

  return (
    <form
      className="space-y-3"
      onSubmit={form.handleSubmit((values) => {
        setPending(values);
        setIdempotencyKey(crypto.randomUUID());
        setConfirmOpen(true);
      })}
    >
      <div>
        <Label htmlFor="rev-title">Title</Label>
        <Input id="rev-title" {...form.register("title")} />
        {form.formState.errors.title ? (
          <p className="text-sm text-red-700">
            {form.formState.errors.title.message}
          </p>
        ) : null}
      </div>
      <div>
        <Label htmlFor="rev-notes">Notes (internal)</Label>
        <textarea
          id="rev-notes"
          className={textareaClass}
          {...form.register("notes")}
        />
      </div>
      <div>
        <Label htmlFor="rev-room">Room filter (optional)</Label>
        <select
          id="rev-room"
          className={selectClass}
          {...form.register("room_id")}
        >
          <option value="">All rooms</option>
          {(rooms.data?.results ?? []).map((room) => (
            <option key={room.id} value={room.id}>
              {room.name}
            </option>
          ))}
        </select>
      </div>
      <div>
        <Label htmlFor="rev-category">Category filter (optional)</Label>
        <select
          id="rev-category"
          className={selectClass}
          {...form.register("category_id")}
        >
          <option value="">All categories</option>
          {(categories.data?.results ?? []).map((category) => (
            <option key={category.id} value={category.id}>
              {category.name}
            </option>
          ))}
        </select>
      </div>
      <div className="flex items-center gap-2">
        <input
          id="rev-prices"
          type="checkbox"
          className="h-5 w-5"
          {...form.register("include_prices")}
        />
        <Label htmlFor="rev-prices">Include prices</Label>
      </div>
      <div className="flex items-center gap-2">
        <input
          id="rev-shared"
          type="checkbox"
          className="h-5 w-5"
          {...form.register("shared_with_external")}
        />
        <Label htmlFor="rev-shared">Share with builder/viewer</Label>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <Button type="submit" disabled={issue.isPending}>
        Issue revision
      </Button>
      <ConfirmDialog
        open={confirmOpen}
        title="Issue this schedule revision?"
        description="This freezes the current approved selections into an immutable numbered revision and generates PDF and CSV files. Corrections require a new revision."
        confirmLabel="Issue revision"
        pending={issue.isPending}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => {
          if (pending) void doIssue(pending);
        }}
      />
    </form>
  );
}

function ReportsSection({ projectId }: { projectId: string }) {
  const requirements = useRequirements(projectId);
  const [requirementId, setRequirementId] = useState("");
  const linkClass =
    "inline-flex min-h-11 items-center rounded-md border border-neutral-300 px-4 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
  return (
    <section aria-label="Reports" className="space-y-3">
      <h2 className="text-lg font-semibold">Reports</h2>
      <div className="flex flex-wrap gap-2">
        <a className={linkClass} href={reportUrl(projectId, "budget-summary")}>
          Budget summary CSV
        </a>
        <a className={linkClass} href={reportUrl(projectId, "requirements")}>
          Requirements CSV
        </a>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div>
          <Label htmlFor="report-requirement">Requirement for comparison</Label>
          <select
            id="report-requirement"
            className={selectClass}
            value={requirementId}
            onChange={(e) => setRequirementId(e.target.value)}
          >
            <option value="">Choose a requirement</option>
            {(requirements.data?.results ?? []).map((req) => (
              <option key={req.id} value={req.id}>
                {req.name}
              </option>
            ))}
          </select>
        </div>
        {requirementId ? (
          <a
            className={linkClass}
            href={reportUrl(projectId, "comparison", requirementId)}
          >
            Comparison CSV
          </a>
        ) : null}
      </div>
    </section>
  );
}

export function SchedulesPage({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "schedules.view");
  const canIssue = hasCapability(membership, "schedules.issue");
  const canReport = hasCapability(membership, "reports.export");
  const revisions = useRevisions(projectId, {}, canView);

  if (!canView) return <ForbiddenState />;
  if (revisions.isLoading)
    return <LoadingState label="Loading schedule revisions…" />;
  if (revisions.error) {
    return (
      <ErrorState
        message={apiErrorMessage(
          revisions.error,
          "Could not load schedule revisions.",
        )}
      />
    );
  }
  const results = revisions.data?.results ?? [];
  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Schedule revisions</h2>
      {canReport ? <ReportsSection projectId={projectId} /> : null}
      {canIssue ? (
        <Card className="p-4">
          <h3 className="mb-3 text-base font-semibold">Issue a new revision</h3>
          <IssueForm projectId={projectId} />
        </Card>
      ) : null}
      {results.length === 0 ? (
        <EmptyState message="No schedule revisions yet. Issue the first revision to freeze the current approved selections." />
      ) : (
        <ul className="space-y-3">
          {results.map((revision) => (
            <li key={revision.id}>
              <Card className="p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <Link
                    className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                    href={`/projects/${projectId}/schedules/${revision.id}`}
                  >
                    Revision {revision.number}: {revision.title}
                  </Link>
                  <span className="text-sm text-neutral-600">
                    {statusLabel(revision.status)}
                  </span>
                </div>
                <p className="mt-1 text-sm text-neutral-600">
                  Issued {revision.issued_at.slice(0, 10)} by{" "}
                  {revision.issued_by_name}
                  {revision.include_prices
                    ? " · includes prices"
                    : " · no prices"}
                  {revision.shared_with_external ? " · shared" : ""}
                </p>
                <div className="mt-3">
                  <RevisionDownloads
                    projectId={projectId}
                    revision={revision}
                  />
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ScheduleDetail({
  projectId,
  revisionId,
}: {
  projectId: string;
  revisionId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "schedules.view");
  const revision = useRevision(projectId, revisionId, canView);

  if (!canView) return <ForbiddenState />;
  if (revision.isLoading) return <LoadingState label="Loading revision…" />;
  if (revision.error) {
    return (
      <ErrorState
        message={apiErrorMessage(
          revision.error,
          "Could not load this revision.",
        )}
      />
    );
  }
  if (!revision.data) return <LoadingState label="Loading revision…" />;
  const data = revision.data;
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">
        Revision {data.number}: {data.title}
      </h2>
      <p className="text-sm text-neutral-600">
        Status: {statusLabel(data.status)} · Issued{" "}
        {data.issued_at.slice(0, 10)} by {data.issued_by_name}
        {data.include_prices ? " · includes prices" : " · no prices"}
        {data.shared_with_external ? " · shared with builder/viewer" : ""}
      </p>
      {data.notes ? <p className="text-sm">{data.notes}</p> : null}
      <RevisionDownloads projectId={projectId} revision={data} />
      <p>
        <Link
          className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
          href={`/projects/${projectId}/schedules`}
        >
          Back to schedule revisions
        </Link>
      </p>
    </div>
  );
}
