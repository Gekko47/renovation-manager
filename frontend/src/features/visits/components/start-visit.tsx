"use client";

import { ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { ChipGroup } from "@/components/ui/chip-group";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { RowGroup } from "@/components/ui/list-row";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState, LoadingState } from "@/components/ui/states";
import { Stepper } from "@/components/ui/stepper";
import {
  useRequirements,
  useRooms,
  useUpdateRequirement,
} from "@/features/requirements";
import { StoreSheet, useBranches, useSuppliers } from "@/features/suppliers";
import { formatDate } from "@/lib/dates";

import type { SupplierVisit } from "../api";
import type { VisitDraft } from "../draft";
import { useCreateVisit } from "../hooks";
import { ItemPicker } from "./item-picker";

const STEPS = [
  { id: "store", label: "Store" },
  { id: "items", label: "Items" },
  { id: "rooms", label: "Rooms" },
];

function StoreStep({
  projectId,
  visits,
  onPick,
}: {
  projectId: string;
  visits: SupplierVisit[];
  onPick: (supplierId: string) => void;
}) {
  const { data } = useSuppliers(projectId, { ordering: "name", limit: 200 });
  const [search, setSearch] = useState("");
  const [adding, setAdding] = useState(false);
  if (!data) return <LoadingState label="Loading stores…" />;
  const lastVisit = (id: string) =>
    visits.find((visit) => visit.supplier === id)?.visited_on ?? "";
  const stores = data.results
    .filter((store) => store.name.toLowerCase().includes(search.trim().toLowerCase()))
    // Most recently visited first; the list arrives sorted by name.
    .sort((a, b) => lastVisit(b.id).localeCompare(lastVisit(a.id)));
  return (
    <div className="space-y-4">
      {data.results.length > 6 ? (
        <Field id="visit-store-search" label="Search stores">
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </Field>
      ) : null}
      {stores.length === 0 ? (
        <EmptyState message={search ? "No stores match." : "No stores yet."} />
      ) : (
        <RowGroup aria-label="Stores">
          {stores.map((store) => (
            <li key={store.id}>
              <button
                type="button"
                onClick={() => onPick(store.id)}
                className="flex min-h-14 w-full items-center gap-3 px-4 py-3 text-left hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blueprint"
              >
                <span className="min-w-0 flex-1">
                  <span className="block break-words text-row-title font-semibold text-ink">
                    {store.name}
                  </span>
                  {lastVisit(store.id) ? (
                    <span className="block text-secondary text-slate">
                      Last visit {formatDate(lastVisit(store.id))}
                    </span>
                  ) : null}
                </span>
                <ChevronRight
                  aria-hidden="true"
                  className="h-5 w-5 text-slate"
                  strokeWidth={1.75}
                />
              </button>
            </li>
          ))}
        </RowGroup>
      )}
      <Button variant="secondary" onClick={() => setAdding(true)}>
        Add store
      </Button>
      <StoreSheet
        projectId={projectId}
        open={adding}
        onOpenChange={setAdding}
        onSaved={(store) => onPick(store.id)}
      />
    </div>
  );
}

/** One tap per item gives it a room. Optional. */
function RoomsStep({ projectId, itemIds }: { projectId: string; itemIds: string[] }) {
  const { data: items } = useRequirements(projectId, { ordering: "name", limit: 200 });
  const { data: rooms } = useRooms(projectId);
  const updateItem = useUpdateRequirement(projectId);
  const { error, submit } = useSubmit("Could not set the room.");
  return (
    <div className="space-y-4">
      <p className="text-secondary text-slate">
        These items have no room yet. Choose one, or leave them for later.
      </p>
      {(items?.results ?? [])
        .filter((item) => itemIds.includes(item.id))
        .map((item) => (
          <ChipGroup
            key={item.id}
            label={item.name}
            options={(rooms?.results ?? []).map((room) => ({
              value: room.id,
              label: room.name,
            }))}
            value={item.room ?? ""}
            onChange={(room) =>
              void submit(async () => {
                await updateItem.mutateAsync({ id: item.id, body: { room } });
              })
            }
          />
        ))}
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function StartVisitSteps({
  projectId,
  visits,
  draft,
  onDraftChange,
  onStarted,
}: {
  projectId: string;
  visits: SupplierVisit[];
  draft: VisitDraft;
  onDraftChange: (draft: VisitDraft) => void;
  onStarted: (visitId: string) => void;
}) {
  const createVisit = useCreateVisit(projectId);
  const { error, submit } = useSubmit("Could not start the visit.");
  const { data: stores } = useSuppliers(projectId, { ordering: "name", limit: 200 });
  const { data: items } = useRequirements(projectId, { ordering: "name", limit: 200 });
  const { data: rooms } = useRooms(projectId);
  const { data: branches } = useBranches(
    projectId,
    draft.supplier,
    { ordering: "name", limit: 200 },
    Boolean(draft.supplier),
  );
  // Fixed when the step opens, so items do not vanish as rooms are chosen.
  const [roomless, setRoomless] = useState<string[]>(() =>
    draft.step === "rooms" ? draft.requirements : [],
  );
  const headingRef = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) firstRender.current = false;
    else headingRef.current?.focus();
  }, [draft.step]);

  const last = visits.find((visit) => visit.supplier === draft.supplier);
  const usualBranch = branches?.results.some((branch) => branch.id === last?.branch)
    ? (last?.branch ?? "")
    : "";
  const branch = draft.branch ?? usualBranch;
  const store = stores?.results.find((entry) => entry.id === draft.supplier);
  const withoutRoom = (items?.results ?? [])
    .filter((item) => draft.requirements.includes(item.id) && !item.room)
    .map((item) => item.id);
  const askRooms = withoutRoom.length > 0 && (rooms?.results.length ?? 0) > 0;
  const set = (patch: Partial<VisitDraft>) => onDraftChange({ ...draft, ...patch });

  const start = () =>
    submit(async () => {
      const visit = await createVisit.mutateAsync({
        supplier: draft.supplier,
        branch: branch || null,
        visited_on: draft.visitedOn,
        requirements: draft.requirements,
        options: draft.options,
      });
      onStarted(visit.id);
    });

  const headings: Record<VisitDraft["step"], string> = {
    store: "Which store?",
    items: `What are you looking for${store ? ` at ${store.name}` : ""}?`,
    rooms: "Where do these go?",
  };

  return (
    <div className="space-y-4">
      <Stepper steps={STEPS} current={draft.step} />
      <h3
        ref={headingRef}
        tabIndex={-1}
        className="break-words text-row-title font-semibold text-ink focus:outline-none"
      >
        {headings[draft.step]}
      </h3>
      {draft.step === "store" ? (
        <StoreStep
          projectId={projectId}
          visits={visits}
          onPick={(supplier) => set({ supplier, branch: null, step: "items" })}
        />
      ) : null}
      {draft.step === "items" ? (
        <>
          <ItemPicker
            projectId={projectId}
            selected={draft.requirements}
            suggested={last?.requirements}
            onChange={(requirements) => set({ requirements })}
          />
          <details>
            <summary className="flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
              Date and branch
            </summary>
            <div className="grid grid-cols-1 gap-4 pt-2 sm:grid-cols-2">
              <Field id="visit-date" label="Visited on">
                <Input
                  type="date"
                  value={draft.visitedOn}
                  onChange={(event) => set({ visitedOn: event.target.value })}
                />
              </Field>
              <Field id="visit-branch" label="Branch">
                <Select
                  value={branch}
                  onChange={(event) => set({ branch: event.target.value })}
                >
                  <option value="">No branch</option>
                  {(branches?.results ?? []).map((entry) => (
                    <option key={entry.id} value={entry.id}>
                      {entry.name}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          </details>
        </>
      ) : null}
      {draft.step === "rooms" ? (
        <RoomsStep projectId={projectId} itemIds={roomless} />
      ) : null}
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      {draft.step !== "store" ? (
        <div className="sticky bottom-0 flex flex-wrap justify-end gap-2 bg-surface py-2">
          <Button
            variant="ghost"
            onClick={() => set({ step: draft.step === "rooms" ? "items" : "store" })}
          >
            Back
          </Button>
          {draft.step === "items" && askRooms ? (
            <Button
              variant="secondary"
              onClick={() => {
                setRoomless(withoutRoom);
                set({ step: "rooms" });
              }}
            >
              Choose rooms
            </Button>
          ) : null}
          <Button
            disabled={createVisit.isPending || !draft.visitedOn}
            onClick={() => void start()}
          >
            {createVisit.isPending ? "Starting…" : "Start visit"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

/** Start a visit: store, what you are looking for, and rooms where missing. */
export function StartVisitSheet({
  onClose,
  draft,
  ...steps
}: {
  projectId: string;
  visits: SupplierVisit[];
  /** Null keeps the sheet closed. */
  draft: VisitDraft | null;
  onDraftChange: (draft: VisitDraft) => void;
  onStarted: (visitId: string) => void;
  onClose: () => void;
}) {
  return (
    <Sheet
      open={draft !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title="Start a store visit"
    >
      {draft ? <StartVisitSteps {...steps} draft={draft} /> : null}
    </Sheet>
  );
}
