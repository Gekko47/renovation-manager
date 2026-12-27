"use client";

import { ChevronRight, Images } from "lucide-react";
import Link from "next/link";

import { usePhotoSummary } from "../hooks";

/** Says that photos of this room still need an item, and leads to them. */
export function UnplacedBar({
  projectId,
  roomId,
}: {
  projectId: string;
  roomId: string;
}) {
  const { data } = usePhotoSummary(projectId);
  const count = data?.rooms.find((entry) => entry.room === roomId)?.unplaced ?? 0;
  if (count === 0) return null;
  return (
    <Link
      href={`/projects/${projectId}/files?room=${roomId}`}
      className="flex min-h-14 items-center gap-3 rounded-card bg-rust-tint px-4 font-semibold text-rust focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
    >
      <Images aria-hidden="true" className="h-5 w-5 shrink-0" strokeWidth={1.75} />
      <span className="flex-1">
        {count === 1 ? "1 photo" : `${count} photos`} without a place
      </span>
      <ChevronRight aria-hidden="true" className="h-5 w-5 shrink-0" strokeWidth={1.75} />
    </Link>
  );
}
