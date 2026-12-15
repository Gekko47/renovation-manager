"use client";

import { Card } from "@/components/ui/card";
import { DashboardBudgetBlock } from "@/features/budgets";
import {
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import {
  ErrorState,
  LoadingState,
} from "@/features/projects/components/states";
import { formatMoney } from "@/lib/money";

import { apiErrorMessage } from "../api";
import { useDashboard } from "../hooks";
import { requirementStatuses } from "../schemas";

export function DashboardSummary({ projectId }: { projectId: string }) {
  const { data, isLoading, error } = useDashboard(projectId);
  const { data: project } = useProject(projectId);
  const canViewBudget = hasCapability(getMyMembership(project), "budget.view");
  if (isLoading) return <LoadingState label="Loading dashboard…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load the dashboard.")}
      />
    );
  if (!data) return <ErrorState message="Could not load the dashboard." />;

  const byRoom = (data.by_room ?? []) as Array<{
    room_id?: string | null;
    room_name?: string;
    count?: number;
  }>;
  const recent = (data.recent_audit_events ?? []) as Array<
    Record<string, unknown>
  >;

  return (
    <div className="space-y-4">
      <Card>
        <h2 className="font-semibold">Dashboard</h2>
        <h3 className="mt-3 text-sm font-medium">Requirements by status</h3>
        <ul className="mt-2 grid grid-cols-1 gap-1 text-sm sm:grid-cols-2">
          {requirementStatuses.map((status) => (
            <li
              key={status}
              className="flex justify-between rounded-md bg-neutral-50 px-3 py-2"
            >
              <span>{status.replaceAll("_", " ")}</span>
              <span className="font-medium">
                {data.by_status?.[status] ?? 0}
              </span>
            </li>
          ))}
        </ul>
        <h3 className="mt-4 text-sm font-medium">Requirements by room</h3>
        {byRoom.length === 0 ? (
          <p className="mt-2 text-sm text-neutral-600">No requirements yet.</p>
        ) : (
          <ul className="mt-2 space-y-1 text-sm">
            {byRoom.map((row, i) => (
              <li
                key={row.room_id ?? `none-${i}`}
                className="flex justify-between"
              >
                <span>{row.room_name ?? "No room"}</span>
                <span className="font-medium">{row.count ?? 0}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <DashboardBudgetBlock projectId={projectId} enabled={canViewBudget} />
      {data.recent_audit_events ? (
        <Card>
          <h3 className="text-sm font-medium">Recent activity</h3>
          {recent.length === 0 ? (
            <p className="mt-2 text-sm text-neutral-600">No recent activity.</p>
          ) : (
            <ul className="mt-2 space-y-1 text-sm">
              {recent.map((event, i) => (
                <li key={String(event.id ?? i)}>
                  {String(event.event_type ?? "event")}
                  {event.created_at ? (
                    <span className="text-neutral-500">
                      {" "}
                      · {String(event.created_at)}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          <p className="sr-only">{formatMoney("0")}</p>
        </Card>
      ) : null}
    </div>
  );
}
