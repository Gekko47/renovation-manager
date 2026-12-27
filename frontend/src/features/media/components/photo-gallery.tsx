"use client";

import { Clock, FileWarning } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState } from "@/components/ui/states";
import { useAdd } from "@/features/capture/add-context";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";

import { apiErrorMessage, contentUrl, isImageAsset, type MediaAsset } from "../api";
import { useDeleteAsset, useShareAsset, useUnshareAsset, useUpdateAsset } from "../hooks";
import { assetKindLabel, rejectText } from "../labels";

interface GalleryRights {
  canUpload: boolean;
  canCatalog: boolean;
}

function EditDetails({
  projectId,
  asset,
  onDone,
}: {
  projectId: string;
  asset: MediaAsset;
  onDone: () => void;
}) {
  const update = useUpdateAsset(projectId);
  const [label, setLabel] = useState(asset.label ?? "");
  const [caption, setCaption] = useState(asset.caption ?? "");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        setError(null);
        update.mutate(
          { id: asset.id, body: { label, caption } },
          {
            onSuccess: onDone,
            onError: (err) => setError(apiErrorMessage(err, "Could not save.")),
          },
        );
      }}
    >
      <Field id={`label-${asset.id}`} label="Name">
        <Input
          value={label}
          maxLength={200}
          onChange={(event) => setLabel(event.target.value)}
        />
      </Field>
      <Field id={`caption-${asset.id}`} label="Caption (optional)">
        <Input value={caption} onChange={(event) => setCaption(event.target.value)} />
      </Field>
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={update.isPending}>
          Save
        </Button>
        <Button variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Picture({
  projectId,
  asset,
  variant,
  className,
}: {
  projectId: string;
  asset: MediaAsset;
  variant: "display" | "thumb";
  className: string;
}) {
  if (asset.status === "ready" && isImageAsset(asset)) {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
      <img
        src={contentUrl(projectId, asset.id, variant)}
        alt={variant === "display" ? asset.label || "Photo" : ""}
        className={className}
        loading="lazy"
      />
    );
  }
  const Icon = asset.status === "pending_scan" ? Clock : FileWarning;
  return (
    <span className="flex h-full min-h-24 w-full items-center justify-center bg-plaster text-slate">
      <Icon aria-hidden="true" className="h-6 w-6" strokeWidth={1.75} />
    </span>
  );
}

type AssetDialog = "details" | "edit" | "share" | "delete";

/** One photo in full, with everything you can do with it. */
export function AssetSheet({
  projectId,
  asset,
  open,
  onClose,
  place,
  canUpload,
  canCatalog,
}: GalleryRights & {
  projectId: string;
  asset: MediaAsset;
  open: boolean;
  onClose: () => void;
  /** Where it belongs, when the page does not say so already. */
  place?: string;
}) {
  const share = useShareAsset(projectId);
  const unshare = useUnshareAsset(projectId);
  const remove = useDeleteAsset(projectId);
  const openAdd = useAdd();
  const [dialog, setDialog] = useState<AssetDialog>("details");
  const [error, setError] = useState<string | null>(null);
  const name = asset.label || "Untitled";
  const close = () => {
    setDialog("details");
    setError(null);
    onClose();
  };

  async function run(action: () => Promise<unknown>, fallback: string) {
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(apiErrorMessage(err, fallback));
    }
    setDialog("details");
  }

  return (
    <>
      <Sheet
        open={open && (dialog === "details" || dialog === "edit")}
        onOpenChange={(isOpen) => {
          if (!isOpen) close();
        }}
        title={name}
      >
        <div className="space-y-4">
          <div className="overflow-hidden rounded-field">
            <Picture
              projectId={projectId}
              asset={asset}
              variant="display"
              className="max-h-[50dvh] w-full bg-plaster object-contain"
            />
          </div>
          {dialog === "edit" ? (
            <EditDetails
              projectId={projectId}
              asset={asset}
              onDone={() => setDialog("details")}
            />
          ) : (
            <>
              {asset.caption ? (
                <p className="break-words text-body text-ink">{asset.caption}</p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                <Badge>{assetKindLabel(asset.kind)}</Badge>
                {canUpload ? (
                  <Badge
                    variant={asset.visibility === "shared" ? "blueprint" : "neutral"}
                  >
                    {asset.visibility === "shared"
                      ? "Shared with builders and viewers"
                      : "Only the household and editors"}
                  </Badge>
                ) : null}
              </div>
              {error ? (
                <p role="alert" className="text-secondary font-medium text-danger">
                  {error}
                </p>
              ) : null}
              {place ? <p className="text-body text-ink">{place}</p> : null}
              <div className="flex flex-wrap gap-2">
                {asset.kind === "photo" &&
                asset.status === "ready" &&
                canUpload &&
                canCatalog ? (
                  <Button
                    onClick={() => {
                      close();
                      openAdd({ photo: { assetId: asset.id } });
                    }}
                  >
                    Change place
                  </Button>
                ) : null}
                {asset.status === "ready" ? (
                  <a
                    className="inline-flex min-h-11 items-center rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
                    href={contentUrl(projectId, asset.id, "original", true)}
                  >
                    Download
                  </a>
                ) : null}
                {canUpload ? (
                  <>
                    <Button variant="secondary" onClick={() => setDialog("edit")}>
                      Rename
                    </Button>
                    {asset.visibility === "shared" ? (
                      <Button
                        variant="secondary"
                        disabled={unshare.isPending}
                        onClick={() =>
                          void run(
                            () => unshare.mutateAsync(asset.id),
                            "Could not stop sharing.",
                          )
                        }
                      >
                        Stop sharing
                      </Button>
                    ) : (
                      <Button variant="secondary" onClick={() => setDialog("share")}>
                        Share
                      </Button>
                    )}
                    <Button variant="ghost" onClick={() => setDialog("delete")}>
                      Delete
                    </Button>
                  </>
                ) : null}
              </div>
            </>
          )}
        </div>
      </Sheet>
      <ConfirmDialog
        open={open && dialog === "share"}
        title="Share this photo?"
        description="Builders and viewers of this project can then see and download it."
        confirmLabel="Share photo"
        tone="primary"
        pending={share.isPending}
        onCancel={() => setDialog("details")}
        onConfirm={() =>
          void run(() => share.mutateAsync(asset.id), "Could not share the photo.")
        }
      />
      <ConfirmDialog
        open={open && dialog === "delete"}
        title="Delete this photo?"
        description="It disappears everywhere it is used, and the file is erased after the retention period. You cannot undo this."
        confirmLabel="Delete photo"
        pending={remove.isPending}
        onCancel={() => setDialog("details")}
        onConfirm={() =>
          void run(async () => {
            await remove.mutateAsync(asset.id);
            close();
          }, "Could not delete the photo.")
        }
      />
    </>
  );
}

function AssetTile({
  projectId,
  asset,
  rights,
}: {
  projectId: string;
  asset: MediaAsset;
  rights: GalleryRights;
}) {
  const [open, setOpen] = useState(false);
  const { canUpload } = rights;

  return (
    <li className="min-w-0">
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group block w-full space-y-1.5 rounded-field text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
      >
        <span className="block aspect-square overflow-hidden rounded-field border border-line">
          <Picture
            projectId={projectId}
            asset={asset}
            variant="thumb"
            className="h-full w-full object-cover"
          />
        </span>
        <span className="line-clamp-2 break-words text-secondary text-ink group-hover:underline">
          {asset.label || "Untitled"}
        </span>
      </button>
      {asset.status === "pending_scan" ? (
        <p role="status" className="text-caption text-slate">
          Processing…
        </p>
      ) : asset.status === "rejected" ? (
        <p role="alert" className="text-caption font-medium text-danger">
          {rejectText(asset)}
        </p>
      ) : asset.visibility === "shared" && canUpload ? (
        <Badge variant="blueprint">Shared</Badge>
      ) : null}

      <AssetSheet
        projectId={projectId}
        asset={asset}
        open={open}
        onClose={() => setOpen(false)}
        {...rights}
      />
    </li>
  );
}

/** Photos as tiles; everything you can do with one is in its details. */
export function PhotoGallery({
  projectId,
  assets,
  canUpload = false,
  canCatalog = false,
  emptyMessage = "No photos yet.",
}: {
  projectId: string;
  assets: MediaAsset[];
  emptyMessage?: string;
} & Partial<GalleryRights>) {
  if (assets.length === 0) return <EmptyState message={emptyMessage} />;
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
      {assets.map((asset) => (
        <AssetTile
          key={asset.id}
          projectId={projectId}
          asset={asset}
          rights={{ canUpload, canCatalog }}
        />
      ))}
    </ul>
  );
}
