"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import type { DashboardRoom, Room } from "../api";

function RoomLink({
  href,
  label,
  progress,
  count,
  current,
}: {
  href: string;
  label: string;
  progress?: DashboardRoom;
  count?: number;
  current: boolean;
}) {
  const ref = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    // Keep the chosen room visible in the sideways-scrolling strip.
    if (current) ref.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [current]);

  return (
    <Link
      ref={ref}
      href={href}
      aria-current={current ? "page" : undefined}
      className={cn(
        "inline-flex min-h-11 items-center gap-2 whitespace-nowrap rounded-chip border px-3 text-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blueprint",
        current
          ? "border-blueprint bg-blueprint-tint font-medium text-blueprint"
          : "border-edge bg-surface text-ink hover:bg-plaster",
      )}
    >
      <span className="max-w-48 truncate">{label}</span>
      {progress && progress.total > 0 ? (
        <>
          <span aria-hidden="true" className="numeric text-caption">
            {progress.decided}/{progress.total}
          </span>
          <span className="sr-only">
            {progress.decided} of {progress.total} decided
          </span>
        </>
      ) : null}
      {count !== undefined ? (
        <>
          <span aria-hidden="true" className="numeric text-caption">
            {count}
          </span>
          <span className="sr-only">
            {count} {count === 1 ? "item" : "items"}
          </span>
        </>
      ) : null}
    </Link>
  );
}

/** One tap between rooms. Real links, so refresh, back and sharing all work. */
export function RoomSwitcher({
  projectId,
  rooms,
  progress,
  currentRoomId,
  onAdd,
}: {
  projectId: string;
  rooms: Room[];
  progress: DashboardRoom[];
  /** null marks the "No room" list as current. */
  currentRoomId: string | null;
  onAdd?: () => void;
}) {
  const byRoom = new Map(progress.map((row) => [row.room_id, row]));
  const unassigned = byRoom.get(null)?.total ?? 0;
  const base = `/projects/${projectId}/rooms`;
  return (
    <nav aria-label="Choose a room">
      <ul className="flex items-center gap-2 overflow-x-auto py-1">
        {rooms.map((room) => (
          <li key={room.id} className="shrink-0">
            <RoomLink
              href={`${base}/${room.id}`}
              label={room.name}
              progress={byRoom.get(room.id)}
              current={room.id === currentRoomId}
            />
          </li>
        ))}
        {unassigned > 0 || currentRoomId === null ? (
          <li className="shrink-0">
            <RoomLink
              href={`${base}?unassigned=1`}
              label="No room"
              count={unassigned}
              current={currentRoomId === null}
            />
          </li>
        ) : null}
        {onAdd ? (
          <li className="shrink-0">
            <Button variant="add" iconOnly aria-label="Add room" onClick={onAdd}>
              <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            </Button>
          </li>
        ) : null}
      </ul>
    </nav>
  );
}
