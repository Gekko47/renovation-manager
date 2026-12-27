"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDate } from "@/lib/dates";

import { apiErrorMessage, type StoreOverview, type SupplierType } from "../api";
import { useStoreOverviews } from "../hooks";
import { storeTypeLabel, supplierTypes } from "../schemas";
import { StoreSheet } from "./store-form";

const STORES_ARE_INTERNAL =
  "Stores are only visible to the household and editors of this project.";

function storeSummary(store: StoreOverview): string {
  return [
    storeTypeLabel(store.supplier_type),
    store.product_count === 1 ? "1 alternative" : `${store.product_count} alternatives`,
    store.last_visited_on
      ? `last visit ${formatDate(store.last_visited_on)}`
      : "not visited yet",
  ].join(", ");
}

export function SuppliersList({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const [search, setSearch] = useState("");
  const [type, setType] = useState<SupplierType | "">("");
  const [archived, setArchived] = useState(false);
  const [adding, setAdding] = useState(false);
  const { data, isLoading, error } = useStoreOverviews(
    projectId,
    {
      search: search || undefined,
      supplier_type: type || undefined,
      archived: archived || undefined,
      ordering: "name",
      limit: 200,
    },
    canView,
  );

  if (!project) return <LoadingState label="Loading stores…" />;
  if (!canView) return <ForbiddenState message={STORES_ARE_INTERNAL} />;
  const filtered = Boolean(search || type || archived);
  const stores = data?.results ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stores"
        subtitle="Where you look, and what you found there."
        actions={
          canWrite ? (
            <Button onClick={() => setAdding(true)}>Add store</Button>
          ) : undefined
        }
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-[minmax(0,1fr)_14rem_auto] sm:items-end">
        <Field id="store-search" label="Search stores">
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </Field>
        <Field id="store-type-filter" label="Type">
          <Select
            value={type}
            onChange={(event) => setType(event.target.value as SupplierType | "")}
          >
            <option value="">Any type</option>
            {supplierTypes.map((value) => (
              <option key={value} value={value}>
                {storeTypeLabel(value)}
              </option>
            ))}
          </Select>
        </Field>
        <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
          <input
            type="checkbox"
            className="h-5 w-5 accent-blueprint"
            checked={archived}
            onChange={(event) => setArchived(event.target.checked)}
          />
          Show archived
        </label>
      </div>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the stores.")} />
      ) : isLoading ? (
        <LoadingState label="Loading stores…" />
      ) : stores.length === 0 ? (
        <EmptyState
          message={
            filtered
              ? "No stores match."
              : "No stores yet. Add the first store you want to visit."
          }
        />
      ) : (
        <RowGroup aria-label="Stores">
          {stores.map((store) => (
            <ListRow
              key={store.id}
              className="relative hover:bg-plaster"
              title={
                <Link
                  href={`/projects/${projectId}/suppliers/${store.id}`}
                  className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
                >
                  {store.name}
                </Link>
              }
              subtitle={storeSummary(store)}
              trailing={
                <ChevronRight
                  aria-hidden="true"
                  className="h-5 w-5 text-slate"
                  strokeWidth={1.75}
                />
              }
            />
          ))}
        </RowGroup>
      )}
      {data && data.count > stores.length ? (
        <p className="text-secondary text-slate">
          Showing {stores.length} of {data.count} stores. Search to find the others.
        </p>
      ) : null}
      {canWrite ? (
        <StoreSheet projectId={projectId} open={adding} onOpenChange={setAdding} />
      ) : null}
    </div>
  );
}
