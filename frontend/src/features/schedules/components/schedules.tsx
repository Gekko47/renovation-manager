"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronRight, Download, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useCategories, useRooms } from "@/features/requirements";
import { formatDay } from "@/lib/dates";

import {
  apiErrorMessage,
  reportUrl,
  revisionCsvUrl,
  type ScheduleRevision,
} from "../api";
import { useIssueRevision, useRevision, useRevisions } from "../hooks";
import { issueRevisionSchema, type IssueRevisionValues } from "../schemas";

const downloadClass =
  "relative inline-flex min-h-11 items-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint";
const checkboxClass = "h-5 w-5 shrink-0 accent-blueprint";

function DownloadLink({ href, children }: { href: string; children: string }) {
  return (
    <a className={downloadClass} href={href}>
      <Download aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
      {children}
    </a>
  );
}

export function RevisionDownloads({
  projectId,
  revision,
}: {
  projectId: string;
  revision: ScheduleRevision;
}) {
  if (revision.status === "generating")
    return (
      <p role="status" className="text-secondary text-slate">
        Making the file…
      </p>
    );
  if (revision.status === "failed")
    return (
      <p role="alert" className="text-secondary font-medium text-danger">
        The file could not be made. Create a new schedule to try again.
      </p>
    );
  return (
    <DownloadLink href={revisionCsvUrl(projectId, revision.id)}>
      Download CSV
    </DownloadLink>
  );
}

const issuedLine = (revision: ScheduleRevision) =>
  `Created ${formatDay(revision.issued_at)} by ${revision.issued_by_name}`;

function RevisionBadges({ revision }: { revision: ScheduleRevision }) {
  return (
    <div className="flex flex-wrap gap-2">
      <Badge>{revision.include_prices ? "With prices" : "Without prices"}</Badge>
      {revision.shared_with_external ? (
        <Badge variant="blueprint">Shared with builders and viewers</Badge>
      ) : null}
    </div>
  );
}

function IssueForm({ projectId, onDone }: { projectId: string; onDone: () => void }) {
  const issue = useIssueRevision(projectId);
  const rooms = useRooms(projectId);
  const types = useCategories(projectId);
  const { error, submit } = useSubmit("Could not create the schedule.");
  // Sending the same form twice creates one schedule; changing it starts anew.
  const [sent, setSent] = useState({ body: "", key: "" });
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<IssueRevisionValues>({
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

  const save = (values: IssueRevisionValues) =>
    submit(async () => {
      const scope_filter: Record<string, string[]> = {};
      if (values.room_id) scope_filter.room_ids = [values.room_id];
      if (values.category_id) scope_filter.category_ids = [values.category_id];
      const body = {
        title: values.title,
        notes: values.notes || "",
        scope_filter,
        include_prices: values.include_prices,
        shared_with_external: values.shared_with_external,
      };
      const text = JSON.stringify(body);
      const key = sent.body === text ? sent.key : crypto.randomUUID();
      setSent({ body: text, key });
      await issue.mutateAsync({ body, idempotencyKey: key });
      onDone();
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="rev-title" label="Title" error={errors.title?.message}>
        <Input placeholder="For the tiler" {...register("title")} />
      </Field>
      <Field id="rev-room" label="Room">
        <Select {...register("room_id")}>
          <option value="">All rooms</option>
          {(rooms.data?.results ?? []).map((room) => (
            <option key={room.id} value={room.id}>
              {room.name}
            </option>
          ))}
        </Select>
      </Field>
      <Field id="rev-category" label="Type">
        <Select {...register("category_id")}>
          <option value="">All types</option>
          {(types.data?.results ?? []).map((type) => (
            <option key={type.id} value={type.id}>
              {type.name}
            </option>
          ))}
        </Select>
      </Field>
      <div>
        <label className="flex min-h-11 items-center gap-3 text-secondary text-ink">
          <input
            type="checkbox"
            className={checkboxClass}
            {...register("include_prices")}
          />
          Include prices
        </label>
        <label className="flex min-h-11 items-center gap-3 text-secondary text-ink">
          <input
            type="checkbox"
            className={checkboxClass}
            {...register("shared_with_external")}
          />
          Share with builders and viewers
        </label>
      </div>
      <Field
        id="rev-notes"
        label="Notes (optional)"
        hint="Builders and viewers never see these."
      >
        <Textarea rows={3} {...register("notes")} />
      </Field>
      <FormFooter error={error} label="Create schedule" pending={isSubmitting} />
    </form>
  );
}

export function SchedulesPage({ projectId }: { projectId: string }) {
  const [creating, setCreating] = useState(false);
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "schedules.view");
  const canIssue = hasCapability(membership, "schedules.issue");
  const canReport = hasCapability(membership, "reports.export");
  const revisions = useRevisions(projectId, {}, canView);

  if (!project) return <LoadingState label="Loading schedules…" />;
  if (!canView)
    return <ForbiddenState message="Schedules have not been shared with you." />;
  const results = revisions.data?.results ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Schedules"
        subtitle="A schedule is a fixed list of what is chosen, to hand to a builder."
        actions={
          canIssue ? (
            <Button onClick={() => setCreating(true)}>
              <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              New schedule
            </Button>
          ) : undefined
        }
      />
      {revisions.error ? (
        <ErrorState
          message={apiErrorMessage(revisions.error, "Could not load the schedules.")}
        />
      ) : revisions.isLoading ? (
        <LoadingState label="Loading schedules…" />
      ) : results.length === 0 ? (
        <EmptyState message="No schedules yet." />
      ) : (
        <RowGroup>
          {results.map((revision) => (
            <ListRow
              key={revision.id}
              className="relative hover:bg-plaster"
              title={
                <Link
                  className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
                  href={`/projects/${projectId}/schedules/${revision.id}`}
                >
                  {revision.number}. {revision.title}
                </Link>
              }
              subtitle={issuedLine(revision)}
              trailing={
                <ChevronRight
                  aria-hidden="true"
                  className="h-5 w-5 text-slate"
                  strokeWidth={1.75}
                />
              }
            >
              <div className="mt-2 space-y-3">
                <RevisionBadges revision={revision} />
                <RevisionDownloads projectId={projectId} revision={revision} />
              </div>
            </ListRow>
          ))}
        </RowGroup>
      )}
      {canReport ? (
        <Disclosure title="Download current data">
          <p className="text-secondary text-slate">
            Spreadsheets of the project as it is now, for your own use.
          </p>
          <div className="flex flex-wrap gap-2">
            <DownloadLink href={reportUrl(projectId, "requirements")}>
              All items (CSV)
            </DownloadLink>
            <DownloadLink href={reportUrl(projectId, "budget-summary")}>
              Budget (CSV)
            </DownloadLink>
          </div>
        </Disclosure>
      ) : null}
      <Sheet
        open={creating}
        onOpenChange={setCreating}
        title="New schedule"
        description="Saves a fixed copy of what is chosen so far. It cannot be changed; create a new one when something changes."
      >
        <IssueForm projectId={projectId} onDone={() => setCreating(false)} />
      </Sheet>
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
  const canView = hasCapability(getMyMembership(project), "schedules.view");
  const { data: revision, error } = useRevision(projectId, revisionId, canView);

  if (project && !canView)
    return <ForbiddenState message="Schedules have not been shared with you." />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load this schedule.")} />
    );
  if (!revision) return <LoadingState label="Loading schedule…" />;
  return (
    <div className="space-y-4">
      <PageHeader
        title={`${revision.number}. ${revision.title}`}
        subtitle={issuedLine(revision)}
      />
      <RevisionBadges revision={revision} />
      {revision.notes ? (
        <p className="max-w-[68ch] whitespace-pre-line text-body text-ink">
          {revision.notes}
        </p>
      ) : null}
      <RevisionDownloads projectId={projectId} revision={revision} />
    </div>
  );
}
