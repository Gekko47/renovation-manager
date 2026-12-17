"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/features/projects/components/states";
import { CommentThread } from "@/features/comments";
import { DecisionSection } from "@/features/decisions";
import {
  AssetUploader,
  PhotoGallery,
  useAssetsForTarget,
} from "@/features/media";
import { RequirementOptionsSection } from "@/features/products";
import {
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDecimalString, formatMoney } from "@/lib/money";

import { apiErrorMessage, type Requirement } from "../api";
import {
  useArchiveRequirement,
  useCategories,
  useCreateRequirement,
  useRequirement,
  useRequirementHistory,
  useRequirements,
  useRestoreRequirement,
  useRooms,
  useTransitionRequirement,
  useUpdateRequirement,
} from "../hooks";
import {
  priorities,
  requirementSchema,
  requirementStatuses,
  transitionSchema,
  units,
  type RequirementValues,
  type TransitionValues,
} from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function RequirementForm({
  projectId,
  initial,
  requirementId,
  onDone,
}: {
  projectId: string;
  initial?: RequirementValues;
  requirementId?: string;
  onDone?: () => void;
}) {
  const { data: categories } = useCategories(projectId);
  const { data: rooms } = useRooms(projectId);
  const createRequirement = useCreateRequirement(projectId);
  const updateRequirement = useUpdateRequirement(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RequirementValues>({
    resolver: zodResolver(requirementSchema),
    defaultValues: initial ?? {
      name: "",
      category: "",
      room: "",
      quantity: "1",
      unit: "each",
      priority: "normal",
      estimated_unit_cost: "",
      allow_multiple_selections: false,
    },
  });

  async function onSubmit(values: RequirementValues) {
    setFormError(null);
    const body = {
      name: values.name.trim(),
      category: values.category,
      room: values.room ? values.room : null,
      description: values.description?.trim() || "",
      quantity: values.quantity,
      unit: values.unit,
      priority: values.priority,
      estimated_unit_cost: values.estimated_unit_cost
        ? values.estimated_unit_cost
        : null,
      needed_by: values.needed_by ? values.needed_by : null,
      allow_multiple_selections: Boolean(values.allow_multiple_selections),
      installation_notes: values.installation_notes?.trim() || "",
      technical_notes: values.technical_notes?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    try {
      if (requirementId) {
        await updateRequirement.mutateAsync({
          id: requirementId,
          body: body as unknown as Requirement,
        });
      } else {
        await createRequirement.mutateAsync(body as unknown as Requirement);
      }
      onDone?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the requirement."));
    }
  }

  const suffix = requirementId ? "-edit" : "";
  return (
    <form
      className="mt-3 space-y-3"
      noValidate
      onSubmit={handleSubmit(onSubmit)}
    >
      <div className="space-y-1">
        <Label htmlFor={`req-name${suffix}`}>Renovation item</Label>
        <Input id={`req-name${suffix}`} {...register("name")} />
        {errors.name ? (
          <p className="text-sm text-red-700">{errors.name.message}</p>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`req-category${suffix}`}>Renovation type</Label>
          <select
            id={`req-category${suffix}`}
            className={selectClass}
            {...register("category")}
          >
            <option value="">Choose a category</option>
            {(categories?.results ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          {errors.category ? (
            <p className="text-sm text-red-700">{errors.category.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`req-room${suffix}`}>Room</Label>
          <select
            id={`req-room${suffix}`}
            className={selectClass}
            {...register("room")}
          >
            <option value="">No room</option>
            {(rooms?.results ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="space-y-1">
          <Label htmlFor={`req-quantity${suffix}`}>Quantity</Label>
          <Input
            id={`req-quantity${suffix}`}
            inputMode="decimal"
            {...register("quantity")}
          />
          {errors.quantity ? (
            <p className="text-sm text-red-700">{errors.quantity.message}</p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`req-unit${suffix}`}>Unit</Label>
          <select
            id={`req-unit${suffix}`}
            className={selectClass}
            {...register("unit")}
          >
            {units.map((u) => (
              <option key={u} value={u}>
                {u.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor={`req-priority${suffix}`}>Priority</Label>
          <select
            id={`req-priority${suffix}`}
            className={selectClass}
            {...register("priority")}
          >
            {priorities.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`req-cost${suffix}`}>
            Estimated unit cost (optional)
          </Label>
          <Input
            id={`req-cost${suffix}`}
            inputMode="decimal"
            {...register("estimated_unit_cost")}
          />
          {errors.estimated_unit_cost ? (
            <p className="text-sm text-red-700">
              {errors.estimated_unit_cost.message}
            </p>
          ) : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`req-needed${suffix}`}>Needed by (optional)</Label>
          <Input
            id={`req-needed${suffix}`}
            type="date"
            {...register("needed_by")}
          />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`req-description${suffix}`}>
          Description (optional)
        </Label>
        <Input id={`req-description${suffix}`} {...register("description")} />
      </div>
      <div className="space-y-1">
        <Label htmlFor={`req-install${suffix}`}>
          Installation notes (optional)
        </Label>
        <Input
          id={`req-install${suffix}`}
          {...register("installation_notes")}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor={`req-tech${suffix}`}>Technical notes (optional)</Label>
        <Input id={`req-tech${suffix}`} {...register("technical_notes")} />
      </div>
      <div className="space-y-1">
        <Label htmlFor={`req-internal${suffix}`}>
          Internal notes (optional)
        </Label>
        <Input id={`req-internal${suffix}`} {...register("internal_notes")} />
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="checkbox" {...register("allow_multiple_selections")} />{" "}
        Allow multiple selections
      </label>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {requirementId ? "Save item" : "Create item"}
      </Button>
    </form>
  );
}

export function RequirementCreateDialog({
  projectId,
  roomId,
  open,
  onClose,
}: {
  projectId: string;
  roomId: string;
  open: boolean;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const uid = useId().replace(/:/g, "");
  const titleId = `${uid}-create-item-title`;
  const descriptionId = `${uid}-create-item-description`;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      className="w-[calc(100%-2rem)] max-h-[calc(100%-2rem)] max-w-2xl overflow-y-auto rounded-lg border border-neutral-200 bg-white p-5 shadow-lg backdrop:bg-black/40"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (open) onClose();
      }}
    >
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 id={titleId} className="text-lg font-semibold">
            Add a renovation item
          </h2>
          <p id={descriptionId} className="mt-1 text-sm text-neutral-600">
            Describe what this room needs. You can add product alternatives
            later.
          </p>
        </div>
        <Button type="button" variant="outline" onClick={onClose}>
          Close
        </Button>
      </div>
      <RequirementForm
        projectId={projectId}
        initial={{
          name: "",
          category: "",
          room: roomId,
          quantity: "1",
          unit: "each",
          priority: "normal",
          estimated_unit_cost: "",
          allow_multiple_selections: false,
        }}
        onDone={onClose}
      />
    </dialog>
  );
}

export function RequirementsList({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const isExternal =
    membership?.role === "builder" || membership?.role === "viewer";
  const { data: categories } = useCategories(projectId);
  const { data: rooms } = useRooms(projectId);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [category, setCategory] = useState("");
  const [room, setRoom] = useState("");
  const [ordering, setOrdering] = useState("-created_at");
  const [offset, setOffset] = useState(0);
  const limit = 20;
  const { data, isLoading, error } = useRequirements(projectId, {
    search: search || undefined,
    status: (status || undefined) as Requirement["status"] | undefined,
    priority: (priority || undefined) as Requirement["priority"] | undefined,
    category: category || undefined,
    room: room || undefined,
    ordering,
    limit,
    offset,
  });

  if (isLoading) return <LoadingState label="Loading requirements…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load requirements.")}
      />
    );
  const items = data?.results ?? [];
  const count = data?.count ?? 0;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">
            {isExternal ? "Approved selections" : "Renovation items"}
          </h2>
          <p className="mt-1 text-sm text-neutral-600">
            {isExternal
              ? "Items shared with you for this project."
              : "Everything the project needs, across all rooms."}
          </p>
        </div>
        <span className="text-sm text-neutral-600">{count} items</span>
      </div>
      {isExternal ? (
        <p role="status" className="text-sm text-neutral-600">
          Shared with you: only approved selections are shown.
        </p>
      ) : null}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="req-search">Search items</Label>
          <Input
            id="req-search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="req-sort">Sort by</Label>
          <select
            id="req-sort"
            className={selectClass}
            value={ordering}
            onChange={(e) => setOrdering(e.target.value)}
          >
            <option value="-created_at">Newest first</option>
            <option value="created_at">Oldest first</option>
            <option value="name">Name</option>
            <option value="needed_by">Needed by</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="req-filter-status">Status</Label>
          <select
            id="req-filter-status"
            className={selectClass}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Any status</option>
            {requirementStatuses.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="req-filter-priority">Priority</Label>
          <select
            id="req-filter-priority"
            className={selectClass}
            value={priority}
            onChange={(e) => {
              setPriority(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Any priority</option>
            {priorities.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="req-filter-category">Category</Label>
          <select
            id="req-filter-category"
            className={selectClass}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Any category</option>
            {(categories?.results ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="req-filter-room">Room</Label>
          <select
            id="req-filter-room"
            className={selectClass}
            value={room}
            onChange={(e) => {
              setRoom(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">Any room</option>
            {(rooms?.results ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {items.length === 0 ? (
        <EmptyState message="No items match these filters." />
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {items.map((req) => (
            <li key={req.id}>
              <Card>
                <Link
                  className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                  href={`/projects/${projectId}/requirements/${req.id}`}
                >
                  {req.name}
                </Link>
                <p className="mt-1 text-sm text-neutral-600">
                  {String(req.status).replaceAll("_", " ")} · {req.priority} ·{" "}
                  {formatDecimalString(req.quantity, 3)} {req.unit}
                </p>
                {req.description ? (
                  <p className="mt-1 text-sm">{req.description}</p>
                ) : null}
                {req.estimated_unit_cost ? (
                  <p className="mt-1 text-sm">
                    Estimated unit cost: {formatMoney(req.estimated_unit_cost)}
                  </p>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}
      <div className="flex items-center gap-3 text-sm">
        <Button
          variant="outline"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - limit))}
        >
          Previous
        </Button>
        <span>{count} items</span>
        <Button
          variant="outline"
          disabled={offset + limit >= count}
          onClick={() => setOffset(offset + limit)}
        >
          Next
        </Button>
      </div>

      {canWrite ? (
        <Card>
          <h3 className="font-semibold">Add a renovation item</h3>
          <RequirementForm projectId={projectId} />
        </Card>
      ) : null}
    </div>
  );
}

export function RequirementDetail({
  projectId,
  reqId,
}: {
  projectId: string;
  reqId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canHistory = hasCapability(membership, "internal.view");
  const { data: req, isLoading, error } = useRequirement(projectId, reqId);
  const canUpload = hasCapability(membership, "media.upload");
  const { assets: reqAssets } = useAssetsForTarget(
    projectId,
    "requirement",
    reqId,
  );
  const { data: history } = useRequirementHistory(projectId, reqId, canHistory);
  const transition = useTransitionRequirement(projectId);
  const archiveRequirement = useArchiveRequirement(projectId);
  const restoreRequirement = useRestoreRequirement(projectId);
  const [confirmTransition, setConfirmTransition] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<TransitionValues>({ resolver: zodResolver(transitionSchema) });

  if (isLoading) return <LoadingState label="Loading requirement…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load this requirement.")}
      />
    );
  if (!req) return <ErrorState message="Requirement not found." />;

  const archived = Boolean(req.archived_at);
  const allowed = req.allowed_transitions ?? [];

  async function onTransition(values: TransitionValues) {
    setActionError(null);
    try {
      await transition.mutateAsync({
        id: req!.id,
        body: { to: values.to, reason: values.reason ?? "" },
      });
      setConfirmTransition(false);
    } catch (err) {
      setConfirmTransition(false);
      setActionError(apiErrorMessage(err, "Could not change the status."));
    }
  }

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{req.name}</h2>
      <Card>
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="font-medium">Status</dt>
            <dd>{String(req.status).replaceAll("_", " ")}</dd>
          </div>
          <div>
            <dt className="font-medium">Quantity</dt>
            <dd>
              {formatDecimalString(req.quantity, 3)} {req.unit}
            </dd>
          </div>
          <div>
            <dt className="font-medium">Priority</dt>
            <dd>{req.priority}</dd>
          </div>
          {req.description ? (
            <div>
              <dt className="font-medium">Description</dt>
              <dd>{req.description}</dd>
            </div>
          ) : null}
          {req.estimated_unit_cost ? (
            <div>
              <dt className="font-medium">Estimated unit cost</dt>
              <dd>{formatMoney(req.estimated_unit_cost)}</dd>
            </div>
          ) : null}
          {req.needed_by ? (
            <div>
              <dt className="font-medium">Needed by</dt>
              <dd>{req.needed_by}</dd>
            </div>
          ) : null}
          {req.installation_notes ? (
            <div>
              <dt className="font-medium">Installation notes</dt>
              <dd>{req.installation_notes}</dd>
            </div>
          ) : null}
          {req.technical_notes ? (
            <div>
              <dt className="font-medium">Technical notes</dt>
              <dd>{req.technical_notes}</dd>
            </div>
          ) : null}
          {req.internal_notes ? (
            <div>
              <dt className="font-medium">Internal notes</dt>
              <dd>{req.internal_notes}</dd>
            </div>
          ) : null}
        </dl>
        {canWrite ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {archived ? (
              <Button variant="outline" onClick={() => setConfirmRestore(true)}>
                Restore requirement
              </Button>
            ) : (
              <Button variant="outline" onClick={() => setConfirmArchive(true)}>
                Archive requirement
              </Button>
            )}
          </div>
        ) : null}
        {actionError ? (
          <p role="alert" className="mt-2 text-sm text-red-700">
            {actionError}
          </p>
        ) : null}
      </Card>

      <div className="space-y-3">
        <h3 className="font-semibold">Photos and files</h3>
        <PhotoGallery
          projectId={projectId}
          assets={reqAssets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No files linked to this requirement yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="requirement"
            linkId={reqId}
          />
        ) : null}
      </div>

      <RequirementOptionsSection
        projectId={projectId}
        reqId={reqId}
        optionCounts={req.option_counts}
      />

      <DecisionSection
        projectId={projectId}
        requirementId={reqId}
        defaultQuantity={req.quantity}
      />

      <CommentThread projectId={projectId} requirementId={reqId} />

      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Change status</h3>
          {allowed.length === 0 ? (
            <p className="mt-2 text-sm text-neutral-600">
              No manual status changes are available from here.
            </p>
          ) : (
            <form
              className="mt-3 space-y-3"
              noValidate
              onSubmit={handleSubmit(() => setConfirmTransition(true))}
            >
              <div className="space-y-1">
                <Label htmlFor="transition-to">Move to status</Label>
                <select
                  id="transition-to"
                  className={selectClass}
                  {...register("to")}
                >
                  {allowed.map((s) => (
                    <option key={s} value={s}>
                      {s.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
                {errors.to ? (
                  <p className="text-sm text-red-700">{errors.to.message}</p>
                ) : null}
              </div>
              <div className="space-y-1">
                <Label htmlFor="transition-reason">Reason (optional)</Label>
                <Input
                  id="transition-reason"
                  maxLength={500}
                  {...register("reason")}
                />
                {errors.reason ? (
                  <p className="text-sm text-red-700">
                    {errors.reason.message}
                  </p>
                ) : null}
              </div>
              <Button type="submit">Change status</Button>
            </form>
          )}
        </Card>
      ) : null}

      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Edit requirement</h3>
          <RequirementForm
            projectId={projectId}
            requirementId={req.id}
            initial={{
              name: req.name,
              category: req.category,
              room: req.room ?? "",
              description: req.description ?? "",
              quantity: req.quantity,
              unit: (req.unit ?? "each") as RequirementValues["unit"],
              priority: (req.priority ??
                "normal") as RequirementValues["priority"],
              estimated_unit_cost: req.estimated_unit_cost ?? "",
              needed_by: req.needed_by ?? "",
              allow_multiple_selections: Boolean(req.allow_multiple_selections),
              installation_notes: req.installation_notes ?? "",
              technical_notes: req.technical_notes ?? "",
              internal_notes: req.internal_notes ?? "",
            }}
          />
        </Card>
      ) : null}

      {canHistory ? (
        <Card>
          <h3 className="font-semibold">History</h3>
          {!history || history.length === 0 ? (
            <p className="mt-2 text-sm text-neutral-600">
              No status changes yet.
            </p>
          ) : (
            <ul className="mt-2 space-y-1 text-sm">
              {history.map((event) => (
                <li key={`${event.kind}-${event.id}`}>
                  {event.kind === "decision" ? (
                    <span>
                      Decision: {String(event.state ?? "").replaceAll("_", " ")}
                    </span>
                  ) : event.kind === "comment" ? (
                    <span>
                      Comment ({event.visibility}): {event.body}
                    </span>
                  ) : (
                    <span>
                      {event.kind === "option_status"
                        ? "Option"
                        : "Requirement"}
                      : {String(event.from_status ?? "").replaceAll("_", " ")} →{" "}
                      {String(event.to_status ?? "").replaceAll("_", " ")}
                    </span>
                  )}
                  {event.reason ? <span> · {event.reason}</span> : null}
                  <span className="text-neutral-500">
                    {" "}
                    · {event.created_at}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      <ConfirmDialog
        open={confirmTransition}
        title="Change this requirement status?"
        description="This records the new status in the requirement history."
        confirmLabel="Confirm status change"
        pending={transition.isPending}
        onCancel={() => setConfirmTransition(false)}
        onConfirm={() => void handleSubmit(onTransition)()}
      />
      <ConfirmDialog
        open={confirmArchive}
        title="Archive this requirement?"
        description="Archiving hides this requirement. You can restore it later."
        confirmLabel="Archive requirement"
        pending={archiveRequirement.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archiveRequirement.mutateAsync(req.id);
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(
              apiErrorMessage(err, "Could not archive the requirement."),
            );
          }
        }}
      />
      <ConfirmDialog
        open={confirmRestore}
        title="Restore this requirement?"
        description="Restoring makes this requirement available again."
        confirmLabel="Restore requirement"
        pending={restoreRequirement.isPending}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await restoreRequirement.mutateAsync(req.id);
            setConfirmRestore(false);
          } catch (err) {
            setConfirmRestore(false);
            setActionError(
              apiErrorMessage(err, "Could not restore the requirement."),
            );
          }
        }}
      />
    </div>
  );
}
