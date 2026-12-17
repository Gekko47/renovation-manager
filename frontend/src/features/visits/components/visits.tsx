"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  AssetUploader,
  PhotoGallery,
  useAssetsForTarget,
} from "@/features/media";
import { useOptions } from "@/features/products";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  ForbiddenState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import {
  useCategories,
  useRequirements,
  useRooms,
} from "@/features/requirements";
import { useBranches, useSuppliers } from "@/features/suppliers";

import { apiErrorMessage, type VisitAction } from "../api";
import {
  useArchiveVisit,
  useCompleteVisitAction,
  useCreateVisit,
  useCreateVisitAction,
  useRestoreVisit,
  useUpdateVisit,
  useUpdateVisitAction,
  useVisit,
  useVisitActions,
  useVisits,
} from "../hooks";
import {
  visitActionSchema,
  visitSchema,
  type VisitActionValues,
  type VisitValues,
} from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

function VisitForm({
  projectId,
  initial,
  visitId,
  onSaved,
}: {
  projectId: string;
  initial?: VisitValues;
  visitId?: string;
  onSaved?: (visitId: string) => void;
}) {
  const createVisit = useCreateVisit(projectId);
  const updateVisit = useUpdateVisit(projectId);
  const { data: suppliersData } = useSuppliers(projectId, {
    ordering: "name",
    limit: 200,
  });
  const { data: roomsData } = useRooms(projectId);
  const { data: categoriesData } = useCategories(projectId);
  const { data: requirementsData } = useRequirements(projectId, {
    ordering: "name",
    limit: 200,
  });
  const { data: optionsData } = useOptions(projectId, {
    ordering: "name",
    limit: 200,
  });
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    control,
    formState: { errors, isSubmitting },
  } = useForm<VisitValues>({
    resolver: zodResolver(visitSchema),
    defaultValues: initial ?? {
      supplier: "",
      branch: "",
      visited_on: todayIso(),
      internal_notes: "",
      requirements: [],
      options: [],
      room: "",
      category: "",
    },
  });
  const selectedSupplier = useWatch({ control, name: "supplier" });
  const selectedRoom = useWatch({ control, name: "room" });
  const selectedCategory = useWatch({ control, name: "category" });
  const selectedRequirements =
    useWatch({ control, name: "requirements" }) ?? [];
  const { data: branchesData } = useBranches(
    projectId,
    selectedSupplier ?? "",
    { ordering: "name", limit: 200 },
    Boolean(selectedSupplier),
  );

  async function onSubmit(values: VisitValues) {
    setFormError(null);
    const body = {
      supplier: values.supplier,
      branch: values.branch ? values.branch : null,
      visited_on: values.visited_on,
      internal_notes: values.internal_notes?.trim() || "",
      requirements: values.requirements ?? [],
      options: values.options ?? [],
    };
    try {
      if (visitId) {
        await updateVisit.mutateAsync({ id: visitId, body });
        onSaved?.(visitId);
      } else {
        const created = await createVisit.mutateAsync(body);
        onSaved?.(created.id);
        reset({
          supplier: "",
          branch: "",
          visited_on: todayIso(),
          internal_notes: "",
          requirements: [],
          options: [],
          room: "",
          category: "",
        });
      }
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the visit."));
    }
  }

  const suffix = visitId ? "-edit" : "";
  const suppliers = suppliersData?.results ?? [];
  const rooms = roomsData?.results ?? [];
  const categories = categoriesData?.results ?? [];
  const branches = branchesData?.results ?? [];
  const requirements = requirementsData?.results ?? [];
  const options = optionsData?.results ?? [];
  const filteredRequirements = requirements.filter(
    (requirement) =>
      (!selectedRoom || requirement.room === selectedRoom) &&
      (!selectedCategory || requirement.category === selectedCategory),
  );
  const requirementIds = new Set(
    filteredRequirements.map((requirement) => requirement.id),
  );
  const filteredOptions = options.filter((option) => {
    const requirementId = option.requirement ?? "";
    return selectedRequirements.length > 0
      ? selectedRequirements.includes(requirementId)
      : requirementIds.has(requirementId);
  });

  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`visit-supplier${suffix}`}>Supplier</Label>
          <select
            id={`visit-supplier${suffix}`}
            className={selectClass}
            {...register("supplier")}
          >
            <option value="">Choose a supplier</option>
            {suppliers.map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.name}
              </option>
            ))}
          </select>
          {errors.supplier ? (
            <p className="text-sm text-red-700">{errors.supplier.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`visit-branch${suffix}`}>Branch (optional)</Label>
          <select
            id={`visit-branch${suffix}`}
            className={selectClass}
            {...register("branch")}
          >
            <option value="">No branch</option>
            {branches.map((branch) => (
              <option key={branch.id} value={branch.id}>
                {branch.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`visit-date${suffix}`}>Visited on</Label>
        <Input
          id={`visit-date${suffix}`}
          type="date"
          {...register("visited_on")}
        />
        {errors.visited_on ? (
          <p className="text-sm text-red-700">{errors.visited_on.message}</p>
        ) : null}
      </div>
      <div className="space-y-1">
        <Label htmlFor={`visit-notes${suffix}`}>
          Internal notes (optional)
        </Label>
        <textarea
          id={`visit-notes${suffix}`}
          className={textareaClass}
          rows={3}
          {...register("internal_notes")}
        />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`visit-room${suffix}`}>Room</Label>
          <select
            id={`visit-room${suffix}`}
            className={selectClass}
            {...register("room")}
          >
            <option value="">Any room</option>
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`visit-category${suffix}`}>Renovation type</Label>
          <select
            id={`visit-category${suffix}`}
            className={selectClass}
            {...register("category")}
          >
            <option value="">Any type</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`visit-requirements${suffix}`}>
            Renovation items
          </Label>
          <p className="text-xs text-neutral-600">
            Choose what you are shopping for on this visit.
          </p>
          <select
            id={`visit-requirements${suffix}`}
            className={selectClass}
            multiple
            size={4}
            {...register("requirements")}
          >
            {filteredRequirements.map((requirement) => (
              <option key={requirement.id} value={requirement.id}>
                {requirement.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`visit-options${suffix}`}>
            Alternatives to compare
          </Label>
          <select
            id={`visit-options${suffix}`}
            className={selectClass}
            multiple
            size={4}
            {...register("options")}
          >
            {filteredOptions.map((option) => (
              <option key={option.id} value={option.id}>
                {option.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {visitId ? "Save visit" : "Create visit"}
      </Button>
    </form>
  );
}

export function VisitsList({
  projectId,
  initialSupplierId,
  initialOptionId,
}: {
  projectId: string;
  initialSupplierId?: string;
  initialOptionId?: string;
}) {
  const { data: project } = useProject(projectId);
  const router = useRouter();
  const [createOpen, setCreateOpen] = useState(Boolean(initialSupplierId));
  const createDialog = useRef<HTMLDialogElement>(null);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const [supplierFilter, setSupplierFilter] = useState(initialSupplierId ?? "");
  const [requirementFilter, setRequirementFilter] = useState("");
  const [optionFilter, setOptionFilter] = useState(initialOptionId ?? "");
  const [visitedFrom, setVisitedFrom] = useState("");
  const [visitedTo, setVisitedTo] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const { data: suppliersData } = useSuppliers(
    projectId,
    { ordering: "name", limit: 200 },
    canView,
  );
  const { data: requirementsData } = useRequirements(
    projectId,
    { ordering: "name", limit: 200 },
    canView,
  );
  const { data: optionsData } = useOptions(
    projectId,
    { ordering: "name", limit: 200 },
    canView,
  );
  const { data, isLoading, error } = useVisits(
    projectId,
    {
      supplier: supplierFilter || undefined,
      requirement: requirementFilter || undefined,
      option: optionFilter || undefined,
      visited_from: visitedFrom || undefined,
      visited_to: visitedTo || undefined,
      archived: showArchived || undefined,
    },
    canView,
  );

  useEffect(() => {
    if (!project || isLoading) return;
    const dialog = createDialog.current;
    if (!dialog) return;
    if (createOpen && !dialog.open) dialog.showModal();
    if (!createOpen && dialog.open) dialog.close();
  }, [createOpen, isLoading, project]);

  if (!project) return <LoadingState label="Loading visits…" />;
  if (!canView) {
    return (
      <ForbiddenState message="Visits are only visible to internal project members. Your role does not include visit access." />
    );
  }
  if (isLoading) return <LoadingState label="Loading visits…" />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load visits.")} />
    );
  const items = data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">Store visits</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Keep product photos, prices and follow-ups together by visit.
          </p>
        </div>
        {canWrite ? (
          <Button onClick={() => setCreateOpen(true)}>
            Start a store visit
          </Button>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="visit-filter-supplier">Supplier filter</Label>
          <select
            id="visit-filter-supplier"
            className={selectClass}
            value={supplierFilter}
            onChange={(e) => setSupplierFilter(e.target.value)}
          >
            <option value="">Any supplier</option>
            {(suppliersData?.results ?? []).map((supplier) => (
              <option key={supplier.id} value={supplier.id}>
                {supplier.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="visit-filter-requirement">
            Renovation item filter
          </Label>
          <select
            id="visit-filter-requirement"
            className={selectClass}
            value={requirementFilter}
            onChange={(e) => setRequirementFilter(e.target.value)}
          >
            <option value="">Any requirement</option>
            {(requirementsData?.results ?? []).map((requirement) => (
              <option key={requirement.id} value={requirement.id}>
                {requirement.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="visit-filter-option">Alternative filter</Label>
          <select
            id="visit-filter-option"
            className={selectClass}
            value={optionFilter}
            onChange={(e) => setOptionFilter(e.target.value)}
          >
            <option value="">Any option</option>
            {(optionsData?.results ?? []).map((option) => (
              <option key={option.id} value={option.id}>
                {option.name}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <Label htmlFor="visit-filter-from">Visited from</Label>
            <Input
              id="visit-filter-from"
              type="date"
              value={visitedFrom}
              onChange={(e) => setVisitedFrom(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="visit-filter-to">Visited to</Label>
            <Input
              id="visit-filter-to"
              type="date"
              value={visitedTo}
              onChange={(e) => setVisitedTo(e.target.value)}
            />
          </div>
        </div>
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={showArchived}
          onChange={(e) => setShowArchived(e.target.checked)}
        />{" "}
        Show archived visits
      </label>

      {items.length === 0 ? (
        <EmptyState message="No visits match. Start a store visit to keep its products and notes together." />
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {items.map((visit) => (
            <li key={visit.id}>
              <Card>
                <Link
                  className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                  href={`/projects/${projectId}/visits/${visit.id}`}
                >
                  {visit.supplier_name} — {visit.visited_on}
                </Link>
                <p className="mt-1 text-sm text-neutral-600">
                  {visit.branch_name ? `${visit.branch_name} · ` : ""}
                  {visit.archived_at ? "archived" : "active"}
                </p>
                {visit.internal_notes ? (
                  <p className="mt-1 text-sm">{visit.internal_notes}</p>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {canWrite ? (
        <dialog
          ref={createDialog}
          aria-labelledby="visit-create-title"
          onClose={() => setCreateOpen(false)}
          className="m-auto max-h-[90vh] w-[min(42rem,calc(100%-2rem))] overflow-y-auto rounded-lg border border-neutral-200 bg-white p-0 text-neutral-950 shadow-xl backdrop:bg-neutral-950/40"
        >
          <div className="p-5 sm:p-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 id="visit-create-title" className="text-lg font-semibold">
                  Start a store visit
                </h3>
                <p className="mt-1 text-sm text-neutral-600">
                  Choose a store, then narrow the list to a room and renovation
                  type.
                </p>
              </div>
              <Button variant="outline" onClick={() => setCreateOpen(false)}>
                Close
              </Button>
            </div>
            <VisitForm
              projectId={projectId}
              initial={{
                supplier: initialSupplierId ?? "",
                branch: "",
                visited_on: todayIso(),
                internal_notes: "",
                requirements: [],
                options: initialOptionId ? [initialOptionId] : [],
                room: "",
                category: "",
              }}
              onSaved={(id) => {
                setCreateOpen(false);
                router.push(`/projects/${projectId}/visits/${id}`);
              }}
            />
          </div>
        </dialog>
      ) : null}
    </div>
  );
}

function VisitActionForm({
  projectId,
  visitId,
  initial,
  actionId,
  onSaved,
}: {
  projectId: string;
  visitId: string;
  initial?: VisitActionValues;
  actionId?: string;
  onSaved?: () => void;
}) {
  const createAction = useCreateVisitAction(projectId);
  const updateAction = useUpdateVisitAction(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<VisitActionValues>({
    resolver: zodResolver(visitActionSchema),
    defaultValues: initial ?? { description: "", due_on: todayIso() },
  });

  async function onSubmit(values: VisitActionValues) {
    setFormError(null);
    const body = {
      description: values.description.trim(),
      due_on: values.due_on,
    };
    try {
      if (actionId) {
        await updateAction.mutateAsync({ visitId, id: actionId, body });
      } else {
        await createAction.mutateAsync({ visitId, body });
        reset({ description: "", due_on: todayIso() });
      }
      onSaved?.();
    } catch (err) {
      setFormError(
        apiErrorMessage(err, "Could not save the follow-up action."),
      );
    }
  }

  const suffix = actionId ? `-edit-${actionId}` : "";
  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <div className="space-y-1">
        <Label htmlFor={`action-description${suffix}`}>Description</Label>
        <textarea
          id={`action-description${suffix}`}
          className={textareaClass}
          rows={2}
          {...register("description")}
        />
        {errors.description ? (
          <p className="text-sm text-red-700">{errors.description.message}</p>
        ) : null}
      </div>
      <div className="space-y-1">
        <Label htmlFor={`action-due${suffix}`}>Due on</Label>
        <Input id={`action-due${suffix}`} type="date" {...register("due_on")} />
        {errors.due_on ? (
          <p className="text-sm text-red-700">{errors.due_on.message}</p>
        ) : null}
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {actionId ? "Save action" : "Add action"}
      </Button>
    </form>
  );
}

function VisitActionCard({
  projectId,
  visitId,
  action,
  canWrite,
  visitArchived,
}: {
  projectId: string;
  visitId: string;
  action: VisitAction;
  canWrite: boolean;
  visitArchived: boolean;
}) {
  const completeAction = useCompleteVisitAction(projectId);
  const [editing, setEditing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const completed = Boolean(action.completed_at);

  return (
    <Card>
      <p className="font-medium">{action.description}</p>
      <p className="mt-1 text-sm text-neutral-600">
        Due {action.due_on}
        {completed ? ` · completed ${action.completed_at}` : " · open"}
      </p>
      {canWrite && !completed && !visitArchived ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={completeAction.isPending}
            onClick={async () => {
              setActionError(null);
              try {
                await completeAction.mutateAsync({ visitId, id: action.id });
              } catch (err) {
                setActionError(
                  apiErrorMessage(err, "Could not complete this action."),
                );
              }
            }}
          >
            Complete action
          </Button>
          <Button
            variant="outline"
            onClick={() => setEditing((value) => !value)}
          >
            Edit action
          </Button>
        </div>
      ) : null}
      {actionError ? (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      {canWrite && editing && !completed && !visitArchived ? (
        <VisitActionForm
          projectId={projectId}
          visitId={visitId}
          actionId={action.id}
          initial={{ description: action.description, due_on: action.due_on }}
          onSaved={() => setEditing(false)}
        />
      ) : null}
    </Card>
  );
}

export function VisitDetail({
  projectId,
  visitId,
}: {
  projectId: string;
  visitId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const {
    data: visit,
    isLoading,
    error,
  } = useVisit(projectId, visitId, canView);
  const {
    data: actionsData,
    isLoading: actionsLoading,
    error: actionsError,
  } = useVisitActions(projectId, visitId, canView);
  const { data: requirementsData } = useRequirements(
    projectId,
    { limit: 200 },
    canView,
  );
  const { data: optionsData } = useOptions(projectId, { limit: 200 }, canView);
  const { assets: visitAssets } = useAssetsForTarget(
    projectId,
    "supplier_visit",
    visitId,
    canView,
  );
  const archiveVisit = useArchiveVisit(projectId);
  const restoreVisit = useRestoreVisit(projectId);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [editing, setEditing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (!project) return <LoadingState label="Loading visit…" />;
  if (!canView) {
    return (
      <ForbiddenState message="Visits are only visible to internal project members. Your role does not include visit access." />
    );
  }
  if (isLoading) return <LoadingState label="Loading visit…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this visit.")}
      />
    );
  if (!visit) return <ErrorState message="Visit not found." />;

  const archived = Boolean(visit.archived_at);
  const actions = actionsData?.results ?? [];
  const requirementNames = new Map(
    (requirementsData?.results ?? []).map((r) => [r.id, r.name]),
  );
  const optionNames = new Map(
    (optionsData?.results ?? []).map((o) => [o.id, o.name]),
  );
  const linkedRequirements = visit.requirements ?? [];
  const linkedOptions = visit.options ?? [];

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">
        {visit.supplier_name} — {visit.visited_on}
      </h2>
      <Card>
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="font-medium">Supplier</dt>
            <dd>
              <Link
                className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                href={`/projects/${projectId}/suppliers/${visit.supplier}`}
              >
                {visit.supplier_name}
              </Link>
            </dd>
          </div>
          {visit.branch_name ? (
            <div>
              <dt className="font-medium">Branch</dt>
              <dd>{visit.branch_name}</dd>
            </div>
          ) : null}
          <div>
            <dt className="font-medium">Visited on</dt>
            <dd>{visit.visited_on}</dd>
          </div>
          {visit.internal_notes ? (
            <div>
              <dt className="font-medium">Internal notes</dt>
              <dd>{visit.internal_notes}</dd>
            </div>
          ) : null}
          {archived ? (
            <div>
              <dt className="font-medium">Status</dt>
              <dd>Archived</dd>
            </div>
          ) : null}
          <div>
            <dt className="font-medium">Linked requirements</dt>
            <dd>
              {linkedRequirements.length === 0 ? (
                "None"
              ) : (
                <ul className="list-disc pl-5">
                  {linkedRequirements.map((id) => (
                    <li key={id}>
                      <Link
                        className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                        href={`/projects/${projectId}/requirements/${id}`}
                      >
                        {requirementNames.get(id) ?? id}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </dd>
          </div>
          <div>
            <dt className="font-medium">Linked options</dt>
            <dd>
              {linkedOptions.length === 0 ? (
                "None"
              ) : (
                <ul className="list-disc pl-5">
                  {linkedOptions.map((id) => (
                    <li key={id}>
                      <Link
                        className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                        href={`/projects/${projectId}/options/${id}`}
                      >
                        {optionNames.get(id) ?? id}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </dd>
          </div>
        </dl>
        {canWrite ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {archived ? (
              <Button variant="outline" onClick={() => setConfirmRestore(true)}>
                Restore visit
              </Button>
            ) : (
              <>
                <Button
                  variant="outline"
                  onClick={() => setEditing((value) => !value)}
                >
                  Edit visit
                </Button>
                <Button
                  variant="outline"
                  onClick={() => setConfirmArchive(true)}
                >
                  Archive visit
                </Button>
              </>
            )}
          </div>
        ) : null}
        {actionError ? (
          <p role="alert" className="mt-2 text-sm text-red-700">
            {actionError}
          </p>
        ) : null}
        {canWrite && editing && !archived ? (
          <VisitForm
            projectId={projectId}
            visitId={visit.id}
            initial={{
              supplier: visit.supplier,
              branch: visit.branch ?? "",
              visited_on: visit.visited_on,
              internal_notes: visit.internal_notes ?? "",
              requirements: linkedRequirements,
              options: linkedOptions,
            }}
            onSaved={() => setEditing(false)}
          />
        ) : null}
      </Card>

      <div className="space-y-3">
        <h3 className="font-semibold">Photos and files</h3>
        <PhotoGallery
          projectId={projectId}
          assets={visitAssets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No files linked to this visit yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="supplier_visit"
            linkId={visitId}
          />
        ) : null}
      </div>

      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Capture a product from this visit</h3>
          <p className="mt-1 text-sm text-neutral-600">
            Save a product photo as an alternative for one of this visit’s
            renovation items and record its offer at {visit.supplier_name}.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {linkedRequirements.length > 0 ? (
              linkedRequirements.map((id) => (
                <Link
                  key={id}
                  className="inline-flex min-h-11 items-center rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white underline-offset-4 hover:bg-neutral-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
                  href={`/projects/${projectId}/capture?requirement=${encodeURIComponent(id)}&supplier=${encodeURIComponent(visit.supplier)}`}
                >
                  Capture for {requirementNames.get(id) ?? "renovation item"}
                </Link>
              ))
            ) : (
              <Link
                className="inline-flex min-h-11 items-center rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white underline-offset-4 hover:bg-neutral-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
                href={`/projects/${projectId}/capture?supplier=${encodeURIComponent(visit.supplier)}`}
              >
                Capture a product
              </Link>
            )}
          </div>
        </Card>
      ) : null}

      <div className="space-y-3">
        <h3 className="font-semibold">Follow-up actions</h3>
        {actionsLoading ? (
          <LoadingState label="Loading actions…" />
        ) : actionsError ? (
          <ErrorState
            message={apiErrorMessage(actionsError, "Could not load actions.")}
          />
        ) : actions.length === 0 ? (
          <EmptyState message="No follow-up actions yet." />
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {actions.map((action) => (
              <li key={action.id}>
                <VisitActionCard
                  projectId={projectId}
                  visitId={visit.id}
                  action={action}
                  canWrite={canWrite}
                  visitArchived={archived}
                />
              </li>
            ))}
          </ul>
        )}
        {canWrite && !archived ? (
          <Card>
            <h3 className="font-semibold">Add a follow-up action</h3>
            <VisitActionForm projectId={projectId} visitId={visit.id} />
          </Card>
        ) : null}
      </div>

      <ConfirmDialog
        open={confirmArchive}
        title="Archive this visit?"
        description="Archiving hides this visit and makes its follow-up actions read-only. You can restore it later."
        confirmLabel="Archive visit"
        pending={archiveVisit.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archiveVisit.mutateAsync(visit.id);
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(
              apiErrorMessage(err, "Could not archive the visit."),
            );
          }
        }}
      />
      <ConfirmDialog
        open={confirmRestore}
        title="Restore this visit?"
        description="Restoring makes this visit available again."
        confirmLabel="Restore visit"
        pending={restoreVisit.isPending}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await restoreVisit.mutateAsync(visit.id);
            setConfirmRestore(false);
          } catch (err) {
            setConfirmRestore(false);
            setActionError(
              apiErrorMessage(err, "Could not restore the visit."),
            );
          }
        }}
      />
    </div>
  );
}
