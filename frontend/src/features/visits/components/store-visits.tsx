"use client";

import { RowGroup } from "@/components/ui/list-row";

import { useVisits } from "../hooks";
import { VisitRow } from "./visit-history";

const SHOWN = 10;

/** The latest visits to one store. */
export function StoreVisits({
  projectId,
  supplierId,
}: {
  projectId: string;
  supplierId: string;
}) {
  const { data } = useVisits(projectId, { supplier: supplierId, limit: SHOWN });
  if (!data || data.results.length === 0) return null;
  return (
    <section aria-labelledby="store-visits-title" className="space-y-2">
      <h2 id="store-visits-title" className="text-section-title font-[620] text-ink">
        Visits
      </h2>
      <RowGroup>
        {data.results.map((visit) => (
          <VisitRow key={visit.id} projectId={projectId} visit={visit} />
        ))}
      </RowGroup>
      {data.count > data.results.length ? (
        <p className="text-secondary text-slate">
          Showing the latest {data.results.length} of {data.count} visits. Filter the
          Store visits page by this store to see all of them.
        </p>
      ) : null}
    </section>
  );
}
