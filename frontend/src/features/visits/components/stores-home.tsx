"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { PendingUploads } from "@/features/capture";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useSuppliers } from "@/features/suppliers";
import { formatDate, todayIso } from "@/lib/dates";

import { apiErrorMessage } from "../api";
import { readVisitDraft, writeVisitDraft, type VisitDraft } from "../draft";
import { useVisits } from "../hooks";
import { StartVisitSheet } from "./start-visit";
import { VisitHistory, VisitRow } from "./visit-history";

const SHORTCUTS = 5;

export interface StartVisitRequest {
  supplierId?: string;
  requirementId?: string;
  optionId?: string;
}

function newDraft({ supplierId, requirementId, optionId }: StartVisitRequest): VisitDraft {
  return {
    step: supplierId ? "items" : "store",
    supplier: supplierId ?? "",
    branch: null,
    visitedOn: todayIso(),
    requirements: requirementId ? [requirementId] : [],
    options: optionId ? [optionId] : [],
  };
}

function StoresHomeContent({
  projectId,
  userId,
  canWrite,
  start,
}: {
  projectId: string;
  userId: string;
  canWrite: boolean;
  start?: StartVisitRequest;
}) {
  const router = useRouter();
  const { data: visits, isLoading, error } = useVisits(projectId, { limit: 200 });
  const { data: stores } = useSuppliers(projectId, { ordering: "name", limit: 200 });
  const [draft, setDraft] = useState<VisitDraft | null>(() =>
    canWrite
      ? (readVisitDraft(userId, projectId) ?? (start ? newDraft(start) : null))
      : null,
  );
  useEffect(() => writeVisitDraft(userId, projectId, draft), [draft, projectId, userId]);

  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load visits.")} />
    );
  if (isLoading || !visits) return <LoadingState label="Loading visits…" />;

  const today = visits.results.filter((visit) => visit.visited_on === todayIso());
  const lastVisits = new Map<string, string>();
  for (const visit of visits.results) {
    if (!lastVisits.has(visit.supplier)) lastVisits.set(visit.supplier, visit.visited_on);
  }
  const visitedToday = new Set(today.map((visit) => visit.supplier));
  // Recently visited stores first, then any other store in the project.
  const shortcuts = (stores?.results ?? [])
    .filter((store) => !visitedToday.has(store.id))
    .sort((a, b) =>
      (lastVisits.get(b.id) ?? "").localeCompare(lastVisits.get(a.id) ?? ""),
    )
    .slice(0, SHORTCUTS);
  const close = () => {
    setDraft(null);
    // Drop ?start so a reload does not open the sheet again.
    if (start) router.replace(`/projects/${projectId}/visits`);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Store visits"
        subtitle="Keep the products, prices and photos from each store together."
        actions={
          canWrite ? (
            <Button onClick={() => setDraft(newDraft({}))}>Start a store visit</Button>
          ) : undefined
        }
      />
      {canWrite ? <PendingUploads projectId={projectId} /> : null}
      {today.length > 0 ? (
        <section aria-labelledby="visits-today-title" className="space-y-2">
          <h2 id="visits-today-title" className="text-section-title font-[620] text-ink">
            Today
          </h2>
          <RowGroup>
            {today.map((visit) => (
              <VisitRow key={visit.id} projectId={projectId} visit={visit} />
            ))}
          </RowGroup>
        </section>
      ) : null}
      {canWrite && shortcuts.length > 0 ? (
        <section aria-labelledby="stores-title" className="space-y-2">
          <h2 id="stores-title" className="text-section-title font-[620] text-ink">
            Your stores
          </h2>
          <RowGroup>
            {shortcuts.map((store) => (
              <ListRow
                key={store.id}
                title={<span className="break-words">{store.name}</span>}
                subtitle={
                  lastVisits.has(store.id)
                    ? `Last visit ${formatDate(lastVisits.get(store.id) ?? "")}`
                    : "Not visited yet"
                }
                trailing={
                  <Button
                    variant="secondary"
                    size="compact"
                    aria-label={`I’m here: ${store.name}`}
                    onClick={() => setDraft(newDraft({ supplierId: store.id }))}
                  >
                    I’m here
                  </Button>
                }
              />
            ))}
          </RowGroup>
        </section>
      ) : null}
      <VisitHistory projectId={projectId} />
      {canWrite ? (
        <StartVisitSheet
          projectId={projectId}
          visits={visits.results}
          draft={draft}
          onDraftChange={setDraft}
          onClose={close}
          onStarted={(id) => {
            writeVisitDraft(userId, projectId, null);
            router.push(`/projects/${projectId}/visits/${id}?add=1`);
          }}
        />
      ) : null}
    </div>
  );
}

export function StoresHome({
  projectId,
  start,
}: {
  projectId: string;
  /** Open the start sheet with these already chosen. */
  start?: StartVisitRequest;
}) {
  const { data: me } = useMe();
  const { data: project } = useProject(projectId);
  if (!project || !me) return <LoadingState label="Loading visits…" />;
  const membership = getMyMembership(project);
  if (!hasCapability(membership, "internal.view"))
    return (
      <ForbiddenState message="Visits are only visible to internal project members. Your role does not include visit access." />
    );
  return (
    <StoresHomeContent
      projectId={projectId}
      userId={me.id}
      canWrite={hasCapability(membership, "catalog.write")}
      start={start}
    />
  );
}
