"use client";

import { ChevronRight, Truck } from "lucide-react";
import Link from "next/link";

import { Card } from "@/components/ui/card";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Progress } from "@/components/ui/progress";
import { Stat } from "@/components/ui/stat";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { DashboardBudgetBlock } from "@/features/budgets";
import {
  auditEventLabel,
  getMyMembership,
  hasCapability,
  isExternalRole,
  useProject,
} from "@/features/projects";
import { formatDate, formatDay } from "@/lib/dates";

import { apiErrorMessage, type Dashboard } from "../api";
import { useDashboard } from "../hooks";

type RoomCounts = Dashboard["by_room"][number];

// The dashboard schema leaves these two lists untyped; only the fields used
// here are named.
interface UpcomingDelivery {
  id: string;
  order: string;
  order_reference: string;
  expected_on: string;
}
interface RecentEvent {
  id: string;
  event_type: string;
  created_at: string;
}

const linkClass =
  "after:absolute after:inset-0 after:content-[''] focus-visible:outline-none focus-visible:after:rounded-card focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint";
const moreClass =
  "inline-flex min-h-11 items-center text-secondary font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint";
const headingClass = "text-section-title font-[620] text-ink";

const Chevron = () => (
  <ChevronRight aria-hidden="true" className="h-5 w-5 text-slate" strokeWidth={1.75} />
);

function RoomProgress({ projectId, room }: { projectId: string; room: RoomCounts }) {
  const base = `/projects/${projectId}/rooms`;
  return (
    <ListRow
      className="relative hover:bg-plaster"
      title={
        <Link
          className={linkClass}
          href={room.room_id ? `${base}/${room.room_id}` : `${base}?unassigned=1`}
        >
          {room.room_id ? room.room_name : "No room"}
        </Link>
      }
      trailing={<Chevron />}
    >
      {room.total > 0 ? (
        <Progress className="mt-1" label="Chosen" value={room.decided} max={room.total} />
      ) : (
        <p className="mt-0.5 text-secondary text-slate">No items yet</p>
      )}
    </ListRow>
  );
}

/** Where the renovation stands: what is chosen, what is due, what changed. */
export function DashboardSummary({ projectId }: { projectId: string }) {
  const { data, isLoading, error } = useDashboard(projectId);
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  if (isLoading) return <LoadingState label="Loading overview…" />;
  if (error || !data)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the overview.")} />
    );

  const rooms = data.by_room;
  const sum = (key: "total" | "decided" | "needs_decision") =>
    rooms.reduce((total, room) => total + room[key], 0);
  const total = sum("total");
  const onTheWay =
    (data.by_status.ordered ?? 0) + (data.by_status.partially_delivered ?? 0);
  const deliveries = (data.upcoming_deliveries ?? []) as unknown as UpcomingDelivery[];
  const recent = (data.recent_audit_events ?? []) as unknown as RecentEvent[];

  return (
    <div className="space-y-6">
      <PageHeader
        title={project?.name ?? "Overview"}
        subtitle={[project?.address, project?.description].filter(Boolean).join(". ")}
      />
      {total > 0 ? (
        <Card className="grid grid-cols-3 gap-4">
          <Stat label="Chosen" value={`${sum("decided")} of ${total}`} />
          {isExternalRole(membership?.role) ? null : (
            <Stat label="Ready to choose" value={sum("needs_decision")} />
          )}
          <Stat label="On the way" value={onTheWay} />
        </Card>
      ) : null}

      <section aria-labelledby="overview-rooms" className="space-y-2">
        <h2 id="overview-rooms" className={headingClass}>
          Rooms
        </h2>
        {rooms.length === 0 ? (
          <p className="text-secondary text-slate">
            Nothing here yet.{" "}
            <Link href={`/projects/${projectId}/rooms`} className={moreClass}>
              Go to rooms
            </Link>
          </p>
        ) : (
          <RowGroup>
            {rooms.map((room) => (
              <RoomProgress
                key={room.room_id ?? "none"}
                projectId={projectId}
                room={room}
              />
            ))}
          </RowGroup>
        )}
      </section>

      <DashboardBudgetBlock
        projectId={projectId}
        enabled={hasCapability(membership, "budget.view")}
      />

      {deliveries.length > 0 ? (
        <section aria-labelledby="overview-deliveries" className="space-y-2">
          <h2 id="overview-deliveries" className={headingClass}>
            Upcoming deliveries
          </h2>
          <RowGroup>
            {deliveries.slice(0, 5).map((delivery) => (
              <ListRow
                key={delivery.id}
                className="relative hover:bg-plaster"
                leading={
                  <Truck
                    aria-hidden="true"
                    className="h-5 w-5 text-slate"
                    strokeWidth={1.75}
                  />
                }
                title={
                  <Link
                    className={linkClass}
                    href={`/projects/${projectId}/orders/${delivery.order}`}
                  >
                    {formatDate(delivery.expected_on)}
                  </Link>
                }
                subtitle={delivery.order_reference}
                trailing={<Chevron />}
              />
            ))}
          </RowGroup>
        </section>
      ) : null}

      {recent.length > 0 ? (
        <section aria-labelledby="overview-recent" className="space-y-2">
          <div className="flex items-center justify-between gap-4">
            <h2 id="overview-recent" className={headingClass}>
              Recent changes
            </h2>
            <Link href={`/projects/${projectId}/audit`} className={moreClass}>
              See all
            </Link>
          </div>
          <RowGroup>
            {recent.map((event) => (
              <ListRow
                key={event.id}
                title={auditEventLabel(event.event_type)}
                trailing={
                  <time
                    dateTime={event.created_at}
                    className="numeric text-secondary text-slate"
                  >
                    {formatDay(event.created_at)}
                  </time>
                }
              />
            ))}
          </RowGroup>
        </section>
      ) : null}
    </div>
  );
}
