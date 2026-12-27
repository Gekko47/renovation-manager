"use client";

import { ChevronRight, ImageOff, MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import {
  AssetUploader,
  PhotoGallery,
  contentUrl,
  useAssetsForTarget,
} from "@/features/media";
import {
  ConfirmDialog,
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDate } from "@/lib/dates";
import { formatMoney } from "@/lib/money";

import {
  apiErrorMessage,
  type StoreProduct,
  type Supplier,
  type SupplierBranch,
} from "../api";
import {
  useArchiveBranch,
  useArchiveSupplier,
  useBranches,
  useRestoreBranch,
  useRestoreSupplier,
  useStoreProducts,
  useSupplier,
} from "../hooks";
import { safeHttpUrl, storeTypeLabel } from "../schemas";
import { BranchSheet, StoreSheet } from "./store-form";

const LINK =
  "inline-flex min-h-11 items-center break-all text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint";

/** Phone numbers and addresses open in the phone's own apps. */
function Contact({ store }: { store: Supplier }) {
  const website = safeHttpUrl(store.website);
  if (!store.website && !store.phone && !store.email && !store.internal_notes)
    return null;
  return (
    <div className="space-y-2 text-secondary text-ink">
      <div className="flex flex-wrap gap-x-6">
        {store.phone ? (
          <a className={LINK} href={`tel:${store.phone.replace(/[^\d+]/g, "")}`}>
            {store.phone}
          </a>
        ) : null}
        {store.email ? (
          <a className={LINK} href={`mailto:${store.email}`}>
            {store.email}
          </a>
        ) : null}
        {website ? (
          <a className={LINK} href={website} target="_blank" rel="noopener noreferrer">
            {store.website}
          </a>
        ) : store.website ? (
          <span className="inline-flex min-h-11 items-center break-all">
            {store.website}
          </span>
        ) : null}
      </div>
      {store.internal_notes ? (
        <p className="max-w-[68ch] whitespace-pre-line text-slate">
          {store.internal_notes}
        </p>
      ) : null}
    </div>
  );
}

function ProductRow({
  projectId,
  product,
  currency,
}: {
  projectId: string;
  product: StoreProduct;
  currency: string;
}) {
  return (
    <ListRow
      className="relative hover:bg-plaster"
      leading={
        product.cover_asset_id ? (
          // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
          <img
            src={contentUrl(projectId, product.cover_asset_id, "thumb")}
            alt=""
            className="h-14 w-14 rounded-field object-cover"
            loading="lazy"
          />
        ) : (
          <span className="flex h-14 w-14 items-center justify-center rounded-field bg-plaster text-slate">
            <ImageOff aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          </span>
        )
      }
      title={
        <Link
          href={`/projects/${projectId}/options/${product.id}`}
          className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
        >
          {product.name}
        </Link>
      }
      trailing={
        <>
          {product.converted_unit_price ? (
            <span className="numeric text-secondary font-semibold text-ink">
              {formatMoney(product.converted_unit_price)} {currency}
            </span>
          ) : null}
          <ChevronRight
            aria-hidden="true"
            className="h-5 w-5 text-slate"
            strokeWidth={1.75}
          />
        </>
      }
    >
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
        {product.requirement ? (
          <StatusChip kind="option" status={product.status} />
        ) : null}
        <span className="break-words">{product.requirement_name ?? "No item yet"}</span>
        {product.last_seen_on ? (
          <span>Seen {formatDate(product.last_seen_on)}</span>
        ) : null}
      </div>
    </ListRow>
  );
}

function StoreProducts({
  projectId,
  storeId,
  currency,
}: {
  projectId: string;
  storeId: string;
  currency: string;
}) {
  const { data, isLoading, error } = useStoreProducts(projectId, storeId);
  // The server sorts by room; this only puts the headings in between.
  const rooms: Array<{ key: string; name: string; products: StoreProduct[] }> = [];
  for (const product of data?.results ?? []) {
    const key = product.room ?? "none";
    const last = rooms.find((entry) => entry.key === key);
    if (last) last.products.push(product);
    else rooms.push({ key, name: product.room_name ?? "No room", products: [product] });
  }
  return (
    <section aria-labelledby="store-products-title" className="space-y-4">
      <h2 id="store-products-title" className="text-section-title font-[620] text-ink">
        Alternatives here
      </h2>
      {error ? (
        <ErrorState
          message={apiErrorMessage(error, "Could not load the alternatives.")}
        />
      ) : isLoading ? (
        <LoadingState label="Loading alternatives…" />
      ) : rooms.length === 0 ? (
        <EmptyState message="What you see or price at this store is listed here, room by room." />
      ) : (
        rooms.map((room) => (
          <div key={room.key} className="space-y-2">
            <h3 className="text-secondary font-medium text-slate">{room.name}</h3>
            <RowGroup>
              {room.products.map((product) => (
                <ProductRow
                  key={product.id}
                  projectId={projectId}
                  product={product}
                  currency={currency}
                />
              ))}
            </RowGroup>
          </div>
        ))
      )}
      {data && data.count > data.results.length ? (
        <p className="text-secondary text-slate">
          Showing the first {data.results.length} of {data.count} alternatives.
        </p>
      ) : null}
    </section>
  );
}

type BranchDialog = { kind: "form" | "archive" | "restore"; branch?: SupplierBranch };

function Branches({
  projectId,
  storeId,
  canWrite,
}: {
  projectId: string;
  storeId: string;
  canWrite: boolean;
}) {
  const [showArchived, setShowArchived] = useState(false);
  const [dialog, setDialog] = useState<BranchDialog | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const { data, isLoading, error } = useBranches(projectId, storeId, {
    archived: showArchived || undefined,
    ordering: "name",
  });
  const archiveBranch = useArchiveBranch(projectId);
  const restoreBranch = useRestoreBranch(projectId);
  const branches = data?.results ?? [];

  async function setArchived(branch: SupplierBranch, archive: boolean) {
    setActionError(null);
    try {
      await (archive ? archiveBranch : restoreBranch).mutateAsync({
        supplierId: storeId,
        id: branch.id,
      });
    } catch (err) {
      setActionError(
        apiErrorMessage(err, `Could not ${archive ? "archive" : "restore"} the branch.`),
      );
    }
    setDialog(null);
  }

  return (
    <Disclosure title="Branches" count={showArchived ? undefined : data?.count}>
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the branches.")} />
      ) : isLoading ? (
        <LoadingState label="Loading branches…" rows={1} />
      ) : branches.length === 0 ? (
        <EmptyState
          message={showArchived ? "No archived branches." : "No branches yet."}
        />
      ) : (
        <RowGroup>
          {branches.map((branch) => (
            <ListRow
              key={branch.id}
              title={<span className="break-words">{branch.name}</span>}
              trailing={
                canWrite ? (
                  <Menu>
                    <MenuTrigger asChild>
                      <Button
                        variant="ghost"
                        iconOnly
                        aria-label={`Options for ${branch.name}`}
                      >
                        <MoreHorizontal
                          aria-hidden="true"
                          className="h-5 w-5"
                          strokeWidth={1.75}
                        />
                      </Button>
                    </MenuTrigger>
                    <MenuContent align="end">
                      {branch.archived_at ? (
                        <MenuItem onSelect={() => setDialog({ kind: "restore", branch })}>
                          Restore branch
                        </MenuItem>
                      ) : (
                        <>
                          <MenuItem onSelect={() => setDialog({ kind: "form", branch })}>
                            Edit branch
                          </MenuItem>
                          <MenuItem
                            onSelect={() => setDialog({ kind: "archive", branch })}
                          >
                            Archive branch
                          </MenuItem>
                        </>
                      )}
                    </MenuContent>
                  </Menu>
                ) : undefined
              }
            >
              <div className="text-secondary text-slate">
                {branch.address ? (
                  <p className="whitespace-pre-line">{branch.address}</p>
                ) : null}
                {branch.phone ? <p>{branch.phone}</p> : null}
                {branch.email ? <p className="break-all">{branch.email}</p> : null}
                {branch.internal_notes ? (
                  <p className="whitespace-pre-line">{branch.internal_notes}</p>
                ) : null}
              </div>
            </ListRow>
          ))}
        </RowGroup>
      )}
      <div className="flex flex-wrap items-center gap-4">
        {canWrite ? (
          <Button variant="secondary" onClick={() => setDialog({ kind: "form" })}>
            Add branch
          </Button>
        ) : null}
        <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
          <input
            type="checkbox"
            className="h-5 w-5 accent-blueprint"
            checked={showArchived}
            onChange={(event) => setShowArchived(event.target.checked)}
          />
          Show archived branches
        </label>
      </div>
      {canWrite ? (
        <>
          <BranchSheet
            projectId={projectId}
            storeId={storeId}
            branch={dialog?.branch}
            open={dialog?.kind === "form"}
            onOpenChange={(open) => {
              if (!open) setDialog(null);
            }}
          />
          <ConfirmDialog
            open={dialog?.kind === "archive"}
            title="Archive this branch?"
            description="The branch disappears from your lists. You can restore it later."
            confirmLabel="Archive branch"
            pending={archiveBranch.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() => {
              if (dialog?.branch) void setArchived(dialog.branch, true);
            }}
          />
          <ConfirmDialog
            open={dialog?.kind === "restore"}
            title="Restore this branch?"
            description="The branch can be chosen for visits and prices again."
            confirmLabel="Restore branch"
            tone="primary"
            pending={restoreBranch.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() => {
              if (dialog?.branch) void setArchived(dialog.branch, false);
            }}
          />
        </>
      ) : null}
    </Disclosure>
  );
}

function StoreContent({
  projectId,
  store,
  visits,
}: {
  projectId: string;
  store: Supplier;
  visits?: ReactNode;
}) {
  const router = useRouter();
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const { assets } = useAssetsForTarget(projectId, "supplier", store.id);
  const archiveStore = useArchiveSupplier(projectId);
  const restoreStore = useRestoreSupplier(projectId);
  const [dialog, setDialog] = useState<"edit" | "archive" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const archived = Boolean(store.archived_at);

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    setDialog(null);
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={store.name}
        subtitle={
          archived ? "This store is archived." : storeTypeLabel(store.supplier_type)
        }
        actions={
          !canWrite ? undefined : archived ? (
            <Button
              variant="secondary"
              disabled={restoreStore.isPending}
              onClick={() =>
                void run(
                  () => restoreStore.mutateAsync(store.id),
                  "Could not restore the store.",
                )
              }
            >
              Restore store
            </Button>
          ) : (
            <Button
              onClick={() =>
                router.push(`/projects/${projectId}/visits?supplier=${store.id}`)
              }
            >
              Start a visit here
            </Button>
          )
        }
        menu={
          canWrite && !archived ? (
            <Menu>
              <MenuTrigger asChild>
                <Button variant="ghost" iconOnly aria-label="Store options">
                  <MoreHorizontal
                    aria-hidden="true"
                    className="h-5 w-5"
                    strokeWidth={1.75}
                  />
                </Button>
              </MenuTrigger>
              <MenuContent align="end">
                <MenuItem onSelect={() => setDialog("edit")}>Edit store</MenuItem>
                <MenuItem onSelect={() => setDialog("archive")}>Archive store</MenuItem>
              </MenuContent>
            </Menu>
          ) : undefined
        }
      />
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      <Contact store={store} />
      <StoreProducts
        projectId={projectId}
        storeId={store.id}
        currency={project?.currency ?? ""}
      />
      {visits}
      <Branches
        projectId={projectId}
        storeId={store.id}
        canWrite={canWrite && !archived}
      />
      <Disclosure title="Photos and files" count={assets.length}>
        <PhotoGallery
          projectId={projectId}
          assets={assets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No photos of this store yet, such as a business card or opening hours."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader projectId={projectId} linkType="supplier" linkId={store.id} />
        ) : null}
      </Disclosure>
      {canWrite ? (
        <>
          <StoreSheet
            projectId={projectId}
            store={store}
            open={dialog === "edit"}
            onOpenChange={(open) => {
              if (!open) setDialog(null);
            }}
          />
          <ConfirmDialog
            open={dialog === "archive"}
            title="Archive this store?"
            description="The store and its branches disappear from your lists. You can restore it later."
            confirmLabel="Archive store"
            pending={archiveStore.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() =>
              void run(
                () => archiveStore.mutateAsync(store.id),
                "Could not archive the store.",
              )
            }
          />
        </>
      ) : null}
    </div>
  );
}

/** One store: how to reach it, what you found there by room, visits, branches. */
export function SupplierDetail({
  projectId,
  supplierId,
  visits,
}: {
  projectId: string;
  supplierId: string;
  /** The visits section, passed in because visits build on stores. */
  visits?: ReactNode;
}) {
  const { data: project } = useProject(projectId);
  const canView = hasCapability(getMyMembership(project), "internal.view");
  const { data: store, isLoading, error } = useSupplier(projectId, supplierId, canView);
  if (!project) return <LoadingState label="Loading store…" />;
  if (!canView)
    return (
      <ForbiddenState message="Stores are only visible to the household and editors of this project." />
    );
  if (isLoading) return <LoadingState label="Loading store…" />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load this store.")} />;
  if (!store) return <ErrorState message="Store not found." />;
  return (
    <StoreContent key={store.id} projectId={projectId} store={store} visits={visits} />
  );
}
