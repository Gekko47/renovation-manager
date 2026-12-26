"use client";

import Link from "next/link";

import { ListRow, RowGroup } from "@/components/ui/list-row";

import { useVisits } from "../hooks";

/** Store visits where this renovation item was looked at (internal members). */
export function SeenAt({
  projectId,
  requirementId,
}: {
  projectId: string;
  requirementId: string;
}) {
  const { data } = useVisits(projectId, { requirement: requirementId });
  const visits = data?.results ?? [];
  if (visits.length === 0) return null;
  return (
    <section aria-labelledby="seen-at-heading" className="space-y-3">
      <h2 id="seen-at-heading" className="text-section-title font-[620] text-ink">
        Seen at
      </h2>
      <RowGroup aria-labelledby="seen-at-heading">
        {visits.map((visit) => (
          <ListRow
            key={visit.id}
            className="relative hover:bg-plaster"
            title={
              <Link
                href={`/projects/${projectId}/visits/${visit.id}`}
                className="after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
              >
                {visit.supplier_name}
              </Link>
            }
            subtitle={new Date(`${visit.visited_on}T00:00:00Z`).toLocaleDateString(
              "en-GB",
              { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" },
            )}
          />
        ))}
      </RowGroup>
    </section>
  );
}
