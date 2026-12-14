"use client";

import { Card } from "@/components/ui/card";
import { ApiError } from "@/lib/api/client";

import { apiErrorMessage, getMyMembership, hasCapability, type ProjectDetail } from "../api";
import { useAuditEvents } from "../hooks";
import { EmptyState, ErrorState, ForbiddenState, LoadingState } from "./states";

export function AuditEventList({ project }: { project: ProjectDetail }) {
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "audit.view");
  const { data, isLoading, error } = useAuditEvents(project.id);

  if (!canView) {
    return <ForbiddenState message="The audit log is only available to the project owner." />;
  }
  if (isLoading) return <LoadingState label="Loading audit log…" />;
  if (error) {
    if (error instanceof ApiError && error.status === 403) {
      return <ForbiddenState message="The audit log is only available to the project owner." />;
    }
    return <ErrorState message={apiErrorMessage(error, "Could not load the audit log.")} />;
  }
  if (!data || data.results.length === 0) {
    return <EmptyState message="No audit events yet." />;
  }

  return (
    <ul className="space-y-3">
      {data.results.map((event) => (
        <li key={event.id}>
          <Card>
            <p className="text-sm">
              <span className="font-medium">{event.event_type}</span>
              {" — "}
              {event.actor_email || "System"}
            </p>
            <p className="mt-1 text-sm text-neutral-600">
              {new Date(event.created_at).toLocaleString()} · Target: {event.target_type}
              {event.target_id ? ` (${event.target_id})` : ""}
            </p>
          </Card>
        </li>
      ))}
    </ul>
  );
}
