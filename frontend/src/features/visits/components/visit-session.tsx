"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronRight, MoreHorizontal, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { CaptureForm, PendingUploads } from "@/features/capture";
import { AssetUploader, PhotoGallery, useAssetsForTarget } from "@/features/media";
import { useCanRead } from "@/features/ocr";
import { useOptions } from "@/features/products";
import {
  ConfirmDialog,
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useRequirements, useRooms } from "@/features/requirements";
import { useBranches } from "@/features/suppliers";
import { daysFromToday, formatDate } from "@/lib/dates";

import { apiErrorMessage, type SupplierVisit } from "../api";
import {
  useArchiveVisit,
  useCreateVisitAction,
  useRestoreVisit,
  useUpdateVisit,
  useVisit,
} from "../hooks";
import {
  finishVisitSchema,
  visitSchema,
  type FinishVisitValues,
  type VisitValues,
} from "../schemas";
import { FollowUps } from "./follow-ups";
import { ItemPicker } from "./item-picker";

const sectionTitle = "text-section-title font-[620] text-ink";
const rowLink =
  "break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint";

function EditVisitForm({
  projectId,
  visit,
  onSaved,
}: {
  projectId: string;
  visit: SupplierVisit;
  onSaved: () => void;
}) {
  const update = useUpdateVisit(projectId);
  const { error, submit } = useSubmit("Could not save the visit.");
  const { data: branches } = useBranches(projectId, visit.supplier, {
    ordering: "name",
    limit: 200,
  });
  const {
    register,
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<VisitValues>({
    resolver: zodResolver(visitSchema),
    defaultValues: {
      branch: visit.branch ?? "",
      visited_on: visit.visited_on,
      internal_notes: visit.internal_notes ?? "",
      requirements: visit.requirements ?? [],
    },
  });
  // A select drops a preset value until its choices exist.
  if (!branches) return <LoadingState label="Loading form…" />;
  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={handleSubmit((values) =>
        submit(async () => {
          await update.mutateAsync({
            id: visit.id,
            body: { ...values, branch: values.branch || null },
          });
          onSaved();
        }),
      )}
    >
      <Field id="edit-visit-date" label="Visited on" error={errors.visited_on?.message}>
        <Input type="date" {...register("visited_on")} />
      </Field>
      <Field id="edit-visit-branch" label="Branch">
        <Select {...register("branch")}>
          <option value="">No branch</option>
          {visit.branch &&
          !branches.results.some((entry) => entry.id === visit.branch) ? (
            <option value={visit.branch}>{visit.branch_name}</option>
          ) : null}
          {branches.results.map((branch) => (
            <option key={branch.id} value={branch.id}>
              {branch.name}
            </option>
          ))}
        </Select>
      </Field>
      <Controller
        control={control}
        name="requirements"
        render={({ field }) => (
          <ItemPicker
            projectId={projectId}
            selected={field.value}
            onChange={field.onChange}
          />
        )}
      />
      <Field
        id="edit-visit-notes"
        label="Notes (optional)"
        hint="Builders never see visits."
      >
        <Textarea rows={3} {...register("internal_notes")} />
      </Field>
      <FormFooter error={error} label="Save visit" pending={isSubmitting} />
    </form>
  );
}

function FinishVisitForm({
  projectId,
  visit,
  onSaved,
}: {
  projectId: string;
  visit: SupplierVisit;
  onSaved: () => void;
}) {
  const update = useUpdateVisit(projectId);
  const addFollowUp = useCreateVisitAction(projectId);
  const { error, submit } = useSubmit("Could not finish the visit.");
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FinishVisitValues>({
    resolver: zodResolver(finishVisitSchema),
    defaultValues: {
      internal_notes: visit.internal_notes ?? "",
      follow_up: "",
      due_on: daysFromToday(7),
    },
  });
  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={handleSubmit((values) =>
        submit(async () => {
          if (values.follow_up) {
            await addFollowUp.mutateAsync({
              visitId: visit.id,
              body: { description: values.follow_up, due_on: values.due_on },
            });
            // Saved: a retry after a failed note must not add it twice.
            setValue("follow_up", "");
          }
          if (values.internal_notes.trim() !== (visit.internal_notes ?? "")) {
            await update.mutateAsync({
              id: visit.id,
              body: { internal_notes: values.internal_notes.trim() },
            });
          }
          onSaved();
        }),
      )}
    >
      <Field id="finish-notes" label="Notes (optional)">
        <Textarea rows={3} {...register("internal_notes")} />
      </Field>
      <Field
        id="finish-follow-up"
        label="Anything to follow up? (optional)"
        hint="For example a quote, a sample or a delivery date."
        error={errors.follow_up?.message}
      >
        <Input {...register("follow_up")} />
      </Field>
      <Field id="finish-due" label="Follow up by" error={errors.due_on?.message}>
        <Input type="date" {...register("due_on")} />
      </Field>
      <FormFooter error={error} label="Finish visit" pending={isSubmitting} />
    </form>
  );
}

type VisitDialog = "finish" | "edit" | "archive" | null;

function VisitContent({
  projectId,
  visit,
  canWrite,
  canUpload,
  addProduct,
}: {
  projectId: string;
  visit: SupplierVisit;
  canWrite: boolean;
  canUpload: boolean;
  addProduct: boolean;
}) {
  const router = useRouter();
  const { showToast } = useToast();
  const { data: items } = useRequirements(projectId, { ordering: "name", limit: 200 });
  const { data: rooms } = useRooms(projectId);
  const { data: products } = useOptions(projectId, { limit: 200 });
  const { assets } = useAssetsForTarget(projectId, "supplier_visit", visit.id);
  const archiveVisit = useArchiveVisit(projectId);
  const restoreVisit = useRestoreVisit(projectId);
  const { error, submit } = useSubmit("Could not change the visit.");
  const [dialog, setDialog] = useState<VisitDialog>(null);

  const canRead = useCanRead(projectId);
  const archived = Boolean(visit.archived_at);
  const editable = canWrite && !archived;
  const itemIds = visit.requirements ?? [];
  const productIds = visit.options ?? [];
  const onlyItem = itemIds.length === 1 ? itemIds[0] : "";
  // The item a product is being added for; "" while none is chosen yet.
  const [capturing, setCapturing] = useState<string | null>(addProduct ? onlyItem : null);
  const stopCapturing = () => {
    setCapturing(null);
    // Drop ?add so a reload does not open the form again.
    if (addProduct) router.replace(`/projects/${projectId}/visits/${visit.id}`);
  };
  const itemById = new Map(items?.results.map((item) => [item.id, item]));
  const productById = new Map(products?.results.map((option) => [option.id, option]));
  const roomNames = new Map(rooms?.results.map((room) => [room.id, room.name]));
  const closeDialog = (open: boolean) => {
    if (!open) setDialog(null);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={visit.supplier_name}
        subtitle={[
          formatDate(visit.visited_on),
          visit.branch_name,
          archived ? "Archived" : null,
        ]
          .filter(Boolean)
          .join(", ")}
        actions={
          !canWrite ? undefined : archived ? (
            <Button
              variant="secondary"
              disabled={restoreVisit.isPending}
              onClick={() =>
                void submit(async () => {
                  await restoreVisit.mutateAsync(visit.id);
                })
              }
            >
              Restore visit
            </Button>
          ) : (
            <>
              <Button onClick={() => setCapturing(onlyItem)}>
                <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
                Add product
              </Button>
              <Button variant="secondary" onClick={() => setDialog("finish")}>
                Finish visit
              </Button>
            </>
          )
        }
        menu={
          canWrite && !archived ? (
            <Menu>
              <MenuTrigger asChild>
                <Button variant="ghost" iconOnly aria-label="Visit options">
                  <MoreHorizontal
                    aria-hidden="true"
                    className="h-5 w-5"
                    strokeWidth={1.75}
                  />
                </Button>
              </MenuTrigger>
              <MenuContent align="end">
                {canRead ? (
                  <MenuItem asChild>
                    <Link
                      href={`/projects/${projectId}/capture?photos=1&supplier=${visit.supplier}`}
                    >
                      Add many photos
                    </Link>
                  </MenuItem>
                ) : null}
                <MenuItem onSelect={() => setDialog("edit")}>Edit visit</MenuItem>
                <MenuItem asChild>
                  <Link href={`/projects/${projectId}/suppliers/${visit.supplier}`}>
                    Open store
                  </Link>
                </MenuItem>
                <MenuItem onSelect={() => setDialog("archive")}>Archive visit</MenuItem>
              </MenuContent>
            </Menu>
          ) : undefined
        }
      />
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      {canWrite ? <PendingUploads projectId={projectId} /> : null}

      <section aria-labelledby="visit-items-title" className="space-y-3">
        <h2 id="visit-items-title" className={sectionTitle}>
          Looking for
        </h2>
        {itemIds.length === 0 ? (
          <p className="text-secondary text-slate">No items chosen for this visit.</p>
        ) : (
          <RowGroup>
            {itemIds.map((id) => {
              const item = itemById.get(id);
              return (
                <ListRow
                  key={id}
                  className="relative hover:bg-plaster"
                  title={
                    <Link
                      href={`/projects/${projectId}/requirements/${id}`}
                      className={rowLink}
                    >
                      {item?.name ?? "Item"}
                    </Link>
                  }
                  subtitle={item?.room ? roomNames.get(item.room) : "No room"}
                  trailing={
                    editable ? (
                      <Button
                        variant="secondary"
                        size="compact"
                        className="relative z-10"
                        aria-label={`Add product for ${item?.name ?? "this item"}`}
                        onClick={() => setCapturing(id)}
                      >
                        Add
                      </Button>
                    ) : undefined
                  }
                />
              );
            })}
          </RowGroup>
        )}
      </section>

      <section aria-labelledby="visit-products-title" className="space-y-3">
        <h2 id="visit-products-title" className={sectionTitle}>
          Products seen
        </h2>
        {productIds.length === 0 ? (
          <p className="text-secondary text-slate">
            Products you add during this visit appear here.
          </p>
        ) : (
          <RowGroup>
            {productIds.map((id) => {
              const product = productById.get(id);
              const item = product?.requirement
                ? itemById.get(product.requirement)
                : undefined;
              return (
                <ListRow
                  key={id}
                  className="relative hover:bg-plaster"
                  title={
                    <Link
                      href={`/projects/${projectId}/options/${id}`}
                      className={rowLink}
                    >
                      {product?.name ?? "Product"}
                    </Link>
                  }
                  subtitle={item?.name ?? (product ? "No item yet" : undefined)}
                  trailing={
                    <ChevronRight
                      aria-hidden="true"
                      className="h-5 w-5 text-slate"
                      strokeWidth={1.75}
                    />
                  }
                />
              );
            })}
          </RowGroup>
        )}
      </section>

      <FollowUps projectId={projectId} visitId={visit.id} canWrite={editable} />

      {visit.internal_notes ? (
        <section aria-labelledby="visit-notes-title" className="space-y-2">
          <h2 id="visit-notes-title" className={sectionTitle}>
            Notes
          </h2>
          <p className="whitespace-pre-line break-words text-body text-ink">
            {visit.internal_notes}
          </p>
        </section>
      ) : null}

      <Disclosure title="Photos of the store" count={assets.length}>
        <PhotoGallery
          projectId={projectId}
          assets={assets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No photos of this store yet."
        />
        {canUpload && editable ? (
          <AssetUploader
            projectId={projectId}
            linkType="supplier_visit"
            linkId={visit.id}
          />
        ) : null}
      </Disclosure>

      {editable ? (
        <>
          <Sheet
            open={capturing !== null}
            onOpenChange={(open) => {
              if (!open) stopCapturing();
            }}
            title="Add product"
            description={`At ${visit.supplier_name}`}
          >
            {capturing !== null ? (
              <CaptureForm
                projectId={projectId}
                context={{
                  visitId: visit.id,
                  supplierId: visit.supplier,
                  requirementId: capturing || undefined,
                  visitItemIds: itemIds,
                }}
                onSaved={({ name, uploaded, another }) => {
                  if (another) return;
                  stopCapturing();
                  showToast({
                    message: uploaded
                      ? `Saved ${name}.`
                      : `${name} is saved on this device. Uploading when connection returns.`,
                  });
                }}
              />
            ) : null}
          </Sheet>
          <Sheet
            open={dialog === "finish"}
            onOpenChange={closeDialog}
            title="Finish visit"
          >
            <FinishVisitForm
              projectId={projectId}
              visit={visit}
              onSaved={() => router.push(`/projects/${projectId}/visits`)}
            />
          </Sheet>
          <Sheet open={dialog === "edit"} onOpenChange={closeDialog} title="Edit visit">
            <EditVisitForm
              projectId={projectId}
              visit={visit}
              onSaved={() => setDialog(null)}
            />
          </Sheet>
          <ConfirmDialog
            open={dialog === "archive"}
            title="Archive this visit?"
            description="The visit disappears from your lists and its follow-ups can no longer be changed. You can restore it later."
            confirmLabel="Archive visit"
            pending={archiveVisit.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() =>
              void submit(async () => {
                await archiveVisit.mutateAsync(visit.id);
              }).then(() => setDialog(null))
            }
          />
        </>
      ) : null}
    </div>
  );
}

export function VisitSession({
  projectId,
  visitId,
  addProduct = false,
}: {
  projectId: string;
  visitId: string;
  /** Open with the product form ready, as after starting a visit. */
  addProduct?: boolean;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const { data: visit, isLoading, error } = useVisit(projectId, visitId, canView);
  if (!project) return <LoadingState label="Loading visit…" />;
  if (!canView)
    return (
      <ForbiddenState message="Visits are only visible to internal project members. Your role does not include visit access." />
    );
  if (isLoading) return <LoadingState label="Loading visit…" />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load this visit.")} />;
  if (!visit) return <ErrorState message="Visit not found." />;
  return (
    <VisitContent
      projectId={projectId}
      visit={visit}
      canWrite={hasCapability(membership, "catalog.write")}
      canUpload={hasCapability(membership, "media.upload")}
      addProduct={addProduct}
    />
  );
}
