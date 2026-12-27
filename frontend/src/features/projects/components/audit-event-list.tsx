"use client";

import { ListRow, RowGroup } from "@/components/ui/list-row";
import { ApiError } from "@/lib/api/client";

import {
  apiErrorMessage,
  getMyMembership,
  hasCapability,
  type AuditEvent,
  type ProjectDetail,
} from "../api";
import { useAuditEvents } from "../hooks";
import { auditEventLabel } from "../labels";
import { EmptyState, ErrorState, ForbiddenState, LoadingState } from "./states";

const OWNER_ONLY = "The audit log is only available to the project owner.";

/** What happened in the project, newest first, day by day. Read-only. */
export function AuditEventList({ project }: { project: ProjectDetail }) {
  const canView = hasCapability(getMyMembership(project), "audit.view");
  const { data, isLoading, error } = useAuditEvents(project.id, canView);

  if (!canView || (error instanceof ApiError && error.status === 403))
    return <ForbiddenState message={OWNER_ONLY} />;
  if (isLoading) return <LoadingState label="Loading audit log…" />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the audit log.")} />;
  if (!data || data.results.length === 0)
    return <EmptyState message="Nothing has been recorded yet." />;

  const days = new Map<string, AuditEvent[]>();
  for (const event of data.results) {
    const day = new Date(event.created_at).toLocaleDateString("en-GB", { dateStyle: "full" });
    days.set(day, [...(days.get(day) ?? []), event]);
  }
  return (
    <div className="space-y-6">
      {[...days].map(([day, events]) => (
        <section key={day} aria-label={day} className="space-y-2">
          <h2 className="text-secondary font-medium text-slate">{day}</h2>
          <RowGroup>
            {events.map((event) => (
              <ListRow
                key={event.id}
                title={auditEventLabel(event.event_type)}
                subtitle={
                  <span className="break-all">{event.actor_email || "System"}</span>
                }
                trailing={
                  <time
                    dateTime={event.created_at}
                    className="numeric text-secondary text-slate"
                  >
                    {new Date(event.created_at).toLocaleTimeString("en-GB", {
                      timeStyle: "short",
                    })}
                  </time>
                }
              />
            ))}
          </RowGroup>
        </section>
      ))}
      {data.count > data.results.length ? (
        <p className="text-secondary text-slate">
          Showing the latest {data.results.length} of {data.count} events.
        </p>
      ) : null}
    </div>
  );
}
