"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet } from "@/components/ui/sheet";
import { AssetUploader, PhotoGallery, useAssetsForTarget } from "@/features/media";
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

import { apiErrorMessage, type Supplier, type SupplierBranch } from "../api";
import {
  useArchiveBranch,
  useArchiveSupplier,
  useBranches,
  useCreateBranch,
  useCreateSupplier,
  useRestoreBranch,
  useRestoreSupplier,
  useSupplier,
  useSuppliers,
  useUpdateBranch,
  useUpdateSupplier,
} from "../hooks";
import {
  branchSchema,
  supplierSchema,
  supplierTypes,
  type BranchValues,
  type SupplierValues,
} from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

/** Only http(s) URLs may be rendered as links; anything else stays plain text.
 * Returns the normalized `url.href`, never the raw input string. */
export function safeHttpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function SupplierWebsite({ website }: { website?: string | null }) {
  if (!website) return null;
  const safe = safeHttpUrl(website);
  if (!safe) return <span>{website}</span>;
  return (
    <a
      className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
      href={safe}
      target="_blank"
      rel="noopener noreferrer"
    >
      {website}
    </a>
  );
}

function SupplierForm({
  projectId,
  initial,
  supplierId,
  onSaved,
}: {
  projectId: string;
  initial?: SupplierValues;
  supplierId?: string;
  onSaved?: (supplier: Supplier) => void;
}) {
  const createSupplier = useCreateSupplier(projectId);
  const updateSupplier = useUpdateSupplier(projectId);
  const { error, submit } = useSubmit("Could not save the store.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SupplierValues>({
    resolver: zodResolver(supplierSchema),
    defaultValues: initial ?? { name: "", supplier_type: "other", website: "", phone: "", email: "", internal_notes: "" },
  });

  function onSubmit(values: SupplierValues) {
    const body = {
      name: values.name.trim(),
      supplier_type: values.supplier_type,
      website: values.website?.trim() || "",
      phone: values.phone?.trim() || "",
      email: values.email?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    return submit(async () => {
      const saved = supplierId
        ? await updateSupplier.mutateAsync({ id: supplierId, body })
        : await createSupplier.mutateAsync(body);
      onSaved?.(saved);
    });
  }

  const suffix = supplierId ? "-edit" : "";
  return (
    <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
      <div className="space-y-1">
        <Label htmlFor={`supplier-name${suffix}`}>Supplier name</Label>
        <Input id={`supplier-name${suffix}`} maxLength={200} {...register("name")} />
        {errors.name ? <p className="text-sm text-red-700">{errors.name.message}</p> : null}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`supplier-type${suffix}`}>Supplier type</Label>
          <select id={`supplier-type${suffix}`} className={selectClass} {...register("supplier_type")}>
            {supplierTypes.map((t) => (
              <option key={t} value={t}>
                {t.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          {errors.supplier_type ? <p className="text-sm text-red-700">{errors.supplier_type.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`supplier-website${suffix}`}>Website (optional)</Label>
          <Input id={`supplier-website${suffix}`} maxLength={500} {...register("website")} />
          {errors.website ? <p className="text-sm text-red-700">{errors.website.message}</p> : null}
        </div>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`supplier-phone${suffix}`}>Phone (optional)</Label>
          <Input id={`supplier-phone${suffix}`} maxLength={40} {...register("phone")} />
          {errors.phone ? <p className="text-sm text-red-700">{errors.phone.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`supplier-email${suffix}`}>Email (optional)</Label>
          <Input id={`supplier-email${suffix}`} maxLength={254} {...register("email")} />
          {errors.email ? <p className="text-sm text-red-700">{errors.email.message}</p> : null}
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`supplier-notes${suffix}`}>Internal notes (optional)</Label>
        <textarea
          id={`supplier-notes${suffix}`}
          className={textareaClass}
          rows={3}
          {...register("internal_notes")}
        />
      </div>
      <FormFooter
        error={error}
        label={supplierId ? "Save supplier" : "Create supplier"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Add a store from the Stores list or the Add menu. */
export function StoreSheet({
  projectId,
  open,
  onOpenChange,
  onSaved,
  onCloseAutoFocus,
}: {
  projectId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (supplier: Supplier) => void;
  onCloseAutoFocus?: (event: Event) => void;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange} onCloseAutoFocus={onCloseAutoFocus} title="Add store">
      <SupplierForm
        projectId={projectId}
        onSaved={(saved) => {
          onOpenChange(false);
          onSaved?.(saved);
        }}
      />
    </Sheet>
  );
}

function BranchForm({
  projectId,
  supplierId,
  initial,
  branchId,
  onSaved,
}: {
  projectId: string;
  supplierId: string;
  initial?: BranchValues;
  branchId?: string;
  onSaved?: () => void;
}) {
  const createBranch = useCreateBranch(projectId);
  const updateBranch = useUpdateBranch(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<BranchValues>({
    resolver: zodResolver(branchSchema),
    defaultValues: initial ?? { name: "", address: "", phone: "", email: "", internal_notes: "" },
  });

  async function onSubmit(values: BranchValues) {
    setFormError(null);
    const body = {
      name: values.name.trim(),
      address: values.address?.trim() || "",
      phone: values.phone?.trim() || "",
      email: values.email?.trim() || "",
      internal_notes: values.internal_notes?.trim() || "",
    };
    try {
      if (branchId) {
        await updateBranch.mutateAsync({ supplierId, id: branchId, body });
      } else {
        await createBranch.mutateAsync({ supplierId, body });
        reset({ name: "", address: "", phone: "", email: "", internal_notes: "" });
      }
      onSaved?.();
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the branch."));
    }
  }

  const suffix = branchId ? `-edit-${branchId}` : "";
  return (
    <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
      <div className="space-y-1">
        <Label htmlFor={`branch-name${suffix}`}>Branch name</Label>
        <Input id={`branch-name${suffix}`} maxLength={200} {...register("name")} />
        {errors.name ? <p className="text-sm text-red-700">{errors.name.message}</p> : null}
      </div>
      <div className="space-y-1">
        <Label htmlFor={`branch-address${suffix}`}>Address (optional)</Label>
        <Input id={`branch-address${suffix}`} {...register("address")} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor={`branch-phone${suffix}`}>Phone (optional)</Label>
          <Input id={`branch-phone${suffix}`} maxLength={40} {...register("phone")} />
          {errors.phone ? <p className="text-sm text-red-700">{errors.phone.message}</p> : null}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`branch-email${suffix}`}>Email (optional)</Label>
          <Input id={`branch-email${suffix}`} maxLength={254} {...register("email")} />
          {errors.email ? <p className="text-sm text-red-700">{errors.email.message}</p> : null}
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor={`branch-notes${suffix}`}>Internal notes (optional)</Label>
        <textarea id={`branch-notes${suffix}`} className={textareaClass} rows={3} {...register("internal_notes")} />
      </div>
      {formError ? (
        <p role="alert" className="text-sm text-red-700">
          {formError}
        </p>
      ) : null}
      <Button type="submit" disabled={isSubmitting}>
        {branchId ? "Save branch" : "Create branch"}
      </Button>
    </form>
  );
}

export function SuppliersList({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const [search, setSearch] = useState("");
  const [supplierType, setSupplierType] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const { data, isLoading, error } = useSuppliers(
    projectId,
    {
      search: search || undefined,
      supplier_type: (supplierType || undefined) as Supplier["supplier_type"],
      archived: showArchived || undefined,
      ordering: "name",
    },
    canView,
  );

  if (!project) return <LoadingState label="Loading suppliers…" />;
  if (!canView) {
    return (
      <ForbiddenState message="Suppliers are only visible to internal project members. Your role does not include supplier access." />
    );
  }
  if (isLoading) return <LoadingState label="Loading suppliers…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load suppliers.")} />;
  const items = data?.results ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">Suppliers</h2>
        {canWrite ? <Button onClick={() => setAddOpen(true)}>Add store</Button> : null}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="supplier-search">Search suppliers</Label>
          <Input id="supplier-search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="supplier-filter-type">Supplier type filter</Label>
          <select
            id="supplier-filter-type"
            className={selectClass}
            value={supplierType}
            onChange={(e) => setSupplierType(e.target.value)}
          >
            <option value="">Any type</option>
            {supplierTypes.map((t) => (
              <option key={t} value={t}>
                {t.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} /> Show
        archived suppliers
      </label>

      {items.length === 0 ? (
        <EmptyState message="No suppliers match." />
      ) : (
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {items.map((supplier) => (
            <li key={supplier.id}>
              <Card>
                <Link
                  className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                  href={`/projects/${projectId}/suppliers/${supplier.id}`}
                >
                  {supplier.name}
                </Link>
                <p className="mt-1 text-sm text-neutral-600">
                  {String(supplier.supplier_type ?? "other").replaceAll("_", " ")}
                  {supplier.archived_at ? " · archived" : ""}
                </p>
                {supplier.phone ? <p className="mt-1 text-sm">{supplier.phone}</p> : null}
                {supplier.email ? <p className="mt-1 text-sm">{supplier.email}</p> : null}
                {supplier.website ? (
                  <p className="mt-1 text-sm">
                    <SupplierWebsite website={supplier.website} />
                  </p>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {canWrite ? <StoreSheet projectId={projectId} open={addOpen} onOpenChange={setAddOpen} /> : null}
    </div>
  );
}

export function SupplierDetail({ projectId, supplierId }: { projectId: string; supplierId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const { data: supplier, isLoading, error } = useSupplier(projectId, supplierId, canView);
  const { assets: supplierAssets } = useAssetsForTarget(projectId, "supplier", supplierId, canView);
  const archiveSupplier = useArchiveSupplier(projectId);
  const restoreSupplier = useRestoreSupplier(projectId);
  const archiveBranch = useArchiveBranch(projectId);
  const restoreBranch = useRestoreBranch(projectId);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const [branchToArchive, setBranchToArchive] = useState<SupplierBranch | null>(null);
  const [branchToRestore, setBranchToRestore] = useState<SupplierBranch | null>(null);
  const [editingBranchId, setEditingBranchId] = useState<string | null>(null);
  const [showArchivedBranches, setShowArchivedBranches] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const { data: branchesData, isLoading: branchesLoading, error: branchesError } = useBranches(
    projectId,
    supplierId,
    { archived: showArchivedBranches || undefined, ordering: "name" },
    canView,
  );

  if (!project) return <LoadingState label="Loading supplier…" />;
  if (!canView) {
    return (
      <ForbiddenState message="Suppliers are only visible to internal project members. Your role does not include supplier access." />
    );
  }
  if (isLoading) return <LoadingState label="Loading supplier…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load this supplier.")} />;
  if (!supplier) return <ErrorState message="Supplier not found." />;

  const archived = Boolean(supplier.archived_at);
  const branches = branchesData?.results ?? [];

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">{supplier.name}</h2>
      {canWrite && !archived ? (
        <p>
          <Link
            className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={`/projects/${projectId}/visits?supplier=${supplierId}`}
          >
            Log a visit
          </Link>
        </p>
      ) : null}
      <Card>
        <dl className="space-y-1 text-sm">
          <div>
            <dt className="font-medium">Supplier type</dt>
            <dd>{String(supplier.supplier_type ?? "other").replaceAll("_", " ")}</dd>
          </div>
          {supplier.website ? (
            <div>
              <dt className="font-medium">Website</dt>
              <dd>
                <SupplierWebsite website={supplier.website} />
              </dd>
            </div>
          ) : null}
          {supplier.phone ? (
            <div>
              <dt className="font-medium">Phone</dt>
              <dd>{supplier.phone}</dd>
            </div>
          ) : null}
          {supplier.email ? (
            <div>
              <dt className="font-medium">Email</dt>
              <dd>{supplier.email}</dd>
            </div>
          ) : null}
          {supplier.internal_notes ? (
            <div>
              <dt className="font-medium">Internal notes</dt>
              <dd>{supplier.internal_notes}</dd>
            </div>
          ) : null}
          {archived ? (
            <div>
              <dt className="font-medium">Status</dt>
              <dd>Archived</dd>
            </div>
          ) : null}
        </dl>
        {canWrite ? (
          <div className="mt-4 flex flex-wrap gap-2">
            {archived ? (
              <Button variant="outline" onClick={() => setConfirmRestore(true)}>
                Restore supplier
              </Button>
            ) : (
              <Button variant="outline" onClick={() => setConfirmArchive(true)}>
                Archive supplier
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
          assets={supplierAssets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No files linked to this supplier yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader projectId={projectId} linkType="supplier" linkId={supplierId} />
        ) : null}
      </div>

      <div className="space-y-3">
        <h3 className="font-semibold">Branches</h3>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={showArchivedBranches}
            onChange={(e) => setShowArchivedBranches(e.target.checked)}
          />{" "}
          Show archived branches
        </label>
        {branchesLoading ? (
          <LoadingState label="Loading branches…" />
        ) : branchesError ? (
          <ErrorState message={apiErrorMessage(branchesError, "Could not load branches.")} />
        ) : branches.length === 0 ? (
          <EmptyState
            message={
              showArchivedBranches
                ? "No archived branches match."
                : archived
                  ? "No branches are visible while this supplier is archived."
                  : "No branches yet. Add a branch below."
            }
          />
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {branches.map((branch) => {
              const branchArchived = Boolean(branch.archived_at);
              return (
                <li key={branch.id}>
                  <Card>
                    <p className="font-medium">{branch.name}</p>
                    {branchArchived ? <p className="mt-1 text-sm text-neutral-600">Archived</p> : null}
                    {branch.address ? <p className="mt-1 text-sm">{branch.address}</p> : null}
                    {branch.phone ? <p className="mt-1 text-sm">{branch.phone}</p> : null}
                    {branch.email ? <p className="mt-1 text-sm">{branch.email}</p> : null}
                    {branch.internal_notes ? (
                      <p className="mt-1 text-sm text-neutral-600">{branch.internal_notes}</p>
                    ) : null}
                    {canWrite ? (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {!branchArchived ? (
                          <>
                            <Button variant="outline" onClick={() => setEditingBranchId(branch.id)}>
                              Edit branch
                            </Button>
                            <Button variant="outline" onClick={() => setBranchToArchive(branch)}>
                              Archive branch
                            </Button>
                          </>
                        ) : (
                          <Button variant="outline" onClick={() => setBranchToRestore(branch)}>
                            Restore branch
                          </Button>
                        )}
                      </div>
                    ) : null}
                    {canWrite && editingBranchId === branch.id ? (
                      <BranchForm
                        projectId={projectId}
                        supplierId={supplierId}
                        branchId={branch.id}
                        initial={{
                          name: branch.name,
                          address: branch.address ?? "",
                          phone: branch.phone ?? "",
                          email: branch.email ?? "",
                          internal_notes: branch.internal_notes ?? "",
                        }}
                        onSaved={() => setEditingBranchId(null)}
                      />
                    ) : null}
                  </Card>
                </li>
              );
            })}
          </ul>
        )}
        {canWrite && !archived ? (
          <Card>
            <h3 className="font-semibold">Create a branch</h3>
            <BranchForm projectId={projectId} supplierId={supplierId} />
          </Card>
        ) : null}
      </div>

      {canWrite && !archived ? (
        <Card>
          <h3 className="font-semibold">Edit supplier</h3>
          <SupplierForm
            projectId={projectId}
            supplierId={supplier.id}
            initial={{
              name: supplier.name,
              supplier_type: (supplier.supplier_type ?? "other") as SupplierValues["supplier_type"],
              website: supplier.website ?? "",
              phone: supplier.phone ?? "",
              email: supplier.email ?? "",
              internal_notes: supplier.internal_notes ?? "",
            }}
          />
        </Card>
      ) : null}

      <ConfirmDialog
        open={confirmArchive}
        title="Archive this supplier?"
        description="Archiving hides this supplier and its branches. You can restore it later."
        confirmLabel="Archive supplier"
        pending={archiveSupplier.isPending}
        onCancel={() => setConfirmArchive(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await archiveSupplier.mutateAsync(supplier.id);
            setConfirmArchive(false);
          } catch (err) {
            setConfirmArchive(false);
            setActionError(apiErrorMessage(err, "Could not archive the supplier."));
          }
        }}
      />
      <ConfirmDialog
        open={confirmRestore}
        title="Restore this supplier?"
        description="Restoring makes this supplier available again."
        confirmLabel="Restore supplier"
        pending={restoreSupplier.isPending}
        onCancel={() => setConfirmRestore(false)}
        onConfirm={async () => {
          setActionError(null);
          try {
            await restoreSupplier.mutateAsync(supplier.id);
            setConfirmRestore(false);
          } catch (err) {
            setConfirmRestore(false);
            setActionError(apiErrorMessage(err, "Could not restore the supplier."));
          }
        }}
      />
      <ConfirmDialog
        open={branchToArchive !== null}
        title="Archive this branch?"
        description="Archiving hides this branch. You can restore it later."
        confirmLabel="Archive branch"
        pending={archiveBranch.isPending}
        onCancel={() => setBranchToArchive(null)}
        onConfirm={async () => {
          if (!branchToArchive) return;
          setActionError(null);
          try {
            await archiveBranch.mutateAsync({ supplierId, id: branchToArchive.id });
            setBranchToArchive(null);
          } catch (err) {
            setBranchToArchive(null);
            setActionError(apiErrorMessage(err, "Could not archive the branch."));
          }
        }}
      />
      <ConfirmDialog
        open={branchToRestore !== null}
        title="Restore this branch?"
        description="Restoring makes this branch available again."
        confirmLabel="Restore branch"
        pending={restoreBranch.isPending}
        onCancel={() => setBranchToRestore(null)}
        onConfirm={async () => {
          if (!branchToRestore) return;
          setActionError(null);
          try {
            await restoreBranch.mutateAsync({ supplierId, id: branchToRestore.id });
            setBranchToRestore(null);
          } catch (err) {
            setBranchToRestore(null);
            setActionError(apiErrorMessage(err, "Could not restore the branch."));
          }
        }}
      />
    </div>
  );
}
