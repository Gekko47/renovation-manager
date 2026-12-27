"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useOptions } from "@/features/products";
import { useRequirements } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";
import { formatDate } from "@/lib/dates";

import { apiErrorMessage, type SupplierVisit, type VisitListParams } from "../api";
import { useVisits } from "../hooks";

export function VisitRow({
  projectId,
  visit,
}: {
  projectId: string;
  visit: SupplierVisit;
}) {
  const products = visit.options?.length ?? 0;
  return (
    <ListRow
      className="relative hover:bg-plaster"
      title={
        <Link
          href={`/projects/${projectId}/visits/${visit.id}`}
          className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
        >
          {visit.supplier_name}
        </Link>
      }
      subtitle={[
        formatDate(visit.visited_on),
        visit.branch_name,
        products > 0
          ? products === 1
            ? "1 alternative"
            : `${products} alternatives`
          : null,
        visit.archived_at ? "Archived" : null,
      ]
        .filter(Boolean)
        .join(", ")}
      trailing={
        <ChevronRight
          aria-hidden="true"
          className="h-5 w-5 text-slate"
          strokeWidth={1.75}
        />
      }
    />
  );
}

const month = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

function Filters({
  projectId,
  value,
  onChange,
}: {
  projectId: string;
  value: VisitListParams;
  onChange: (value: VisitListParams) => void;
}) {
  const query = { ordering: "name", limit: 200 };
  const { data: stores } = useSuppliers(projectId, query);
  const { data: items } = useRequirements(projectId, query);
  const { data: products } = useOptions(projectId, query);
  const set = (patch: VisitListParams) => onChange({ ...value, ...patch });
  const pickers = [
    { key: "supplier", label: "Store", any: "Any store", rows: stores?.results },
    { key: "requirement", label: "Item", any: "Any item", rows: items?.results },
    {
      key: "option",
      label: "Alternative",
      any: "Any alternative",
      rows: products?.results,
    },
  ] as const;
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {pickers.map(({ key, label, any, rows }) => (
        <Field key={key} id={`visit-filter-${key}`} label={label}>
          <Select
            value={value[key] ?? ""}
            onChange={(event) => set({ [key]: event.target.value || undefined })}
          >
            <option value="">{any}</option>
            {(rows ?? []).map((row) => (
              <option key={row.id} value={row.id}>
                {row.name}
              </option>
            ))}
          </Select>
        </Field>
      ))}
      <label className="flex min-h-11 items-center gap-2 self-end text-secondary text-ink">
        <input
          type="checkbox"
          className="h-5 w-5 accent-blueprint"
          checked={Boolean(value.archived)}
          onChange={(event) => set({ archived: event.target.checked || undefined })}
        />
        Show archived visits
      </label>
      <Field id="visit-filter-from" label="From">
        <Input
          type="date"
          value={value.visited_from ?? ""}
          onChange={(event) => set({ visited_from: event.target.value || undefined })}
        />
      </Field>
      <Field id="visit-filter-to" label="Until">
        <Input
          type="date"
          value={value.visited_to ?? ""}
          onChange={(event) => set({ visited_to: event.target.value || undefined })}
        />
      </Field>
    </div>
  );
}

/** Earlier visits by month, with filters one tap away. */
export function VisitHistory({ projectId }: { projectId: string }) {
  const [filters, setFilters] = useState<VisitListParams>({});
  const { data, isLoading, error } = useVisits(projectId, { limit: 200, ...filters });
  const active = Object.values(filters).filter(Boolean).length;
  const months = new Map<string, SupplierVisit[]>();
  for (const visit of data?.results ?? []) {
    const label = month(visit.visited_on);
    months.set(label, [...(months.get(label) ?? []), visit]);
  }
  return (
    <section aria-labelledby="visit-history-title" className="space-y-3">
      <h2 id="visit-history-title" className="text-section-title font-[620] text-ink">
        All visits
      </h2>
      <Disclosure title="Filter" count={active || undefined}>
        <Filters projectId={projectId} value={filters} onChange={setFilters} />
      </Disclosure>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load visits.")} />
      ) : isLoading ? (
        <LoadingState label="Loading visits…" />
      ) : months.size === 0 ? (
        <EmptyState
          message={
            active ? "No visits match these filters." : "Visits you make are kept here."
          }
        />
      ) : (
        [...months].map(([label, visits]) => (
          <div key={label} className="space-y-2">
            <h3 className="text-secondary font-medium text-slate">{label}</h3>
            <RowGroup>
              {visits.map((visit) => (
                <VisitRow key={visit.id} projectId={projectId} visit={visit} />
              ))}
            </RowGroup>
          </div>
        ))
      )}
      {data && data.count > data.results.length ? (
        <p className="text-secondary text-slate">
          Showing the latest {data.results.length} of {data.count} visits. Filter to see
          older ones.
        </p>
      ) : null}
    </section>
  );
}
