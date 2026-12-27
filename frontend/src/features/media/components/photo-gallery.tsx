"use client";

import { Clock, FileWarning } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState } from "@/components/ui/states";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";

import { apiErrorMessage, contentUrl, isImageAsset, type MediaAsset } from "../api";
import {
  useCreateAssetLink,
  useDeleteAsset,
  useDeleteAssetLink,
  useShareAsset,
  useUnshareAsset,
  useUpdateAsset,
} from "../hooks";
import { assetKindLabel, assetTargetLabel, rejectText } from "../labels";

export interface LinkTargetOption {
  id: string;
  name: string;
}

interface GalleryRights {
  canUpload: boolean;
  canCatalog: boolean;
  rooms?: LinkTargetOption[];
  requirements?: LinkTargetOption[];
  suppliers?: LinkTargetOption[];
}

type LinkType = "room" | "requirement" | "supplier";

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

/** Where the photo belongs, and a way to attach it somewhere else. */
function Links({
  projectId,
  asset,
  rights,
}: {
  projectId: string;
  asset: MediaAsset;
  rights: GalleryRights;
}) {
  const createLink = useCreateAssetLink(projectId);
  const deleteLink = useDeleteAssetLink(projectId);
  const [type, setType] = useState<LinkType>("requirement");
  const [targetId, setTargetId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const targets: Record<LinkType, LinkTargetOption[] | undefined> = {
    requirement: rights.requirements,
    room: rights.rooms,
    supplier: rights.suppliers,
  };
  const offered = (Object.keys(targets) as LinkType[]).filter((key) => targets[key]);
  const canLink = rights.canUpload && rights.canCatalog && offered.length > 0;
  const links = asset.links ?? [];
  if (!canLink && links.length === 0) return null;

  const nameOf = (targetType: string, id: string) =>
    targets[targetType as LinkType]?.find((target) => target.id === id)?.name;

  return (
    <section aria-label="Belongs to" className="space-y-3 border-t border-line pt-4">
      <h3 className="text-row-title font-semibold text-ink">Belongs to</h3>
      {links.length === 0 ? (
        <p className="text-secondary text-slate">Nothing yet.</p>
      ) : (
        <ul className="space-y-1 text-secondary text-ink">
          {links.map((link) => {
            const name = nameOf(link.target_type, link.target_id);
            const text = `${assetTargetLabel(link.target_type)}${name ? `: ${name}` : ""}`;
            return (
              <li key={link.id} className="flex min-h-11 items-center justify-between gap-3">
                <span className="break-words">{text}</span>
                {canLink ? (
                  <Button
                    variant="ghost"
                    size="compact"
                    aria-label={`Remove from ${text}`}
                    disabled={deleteLink.isPending}
                    onClick={() => {
                      setError(null);
                      deleteLink.mutate(
                        { assetId: asset.id, linkId: link.id },
                        {
                          onError: (err) =>
                            setError(apiErrorMessage(err, "Could not remove it.")),
                        },
                      );
                    }}
                  >
                    Remove
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {canLink ? (
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Field id={`link-type-${asset.id}`} label="Add to">
              <Select
                value={type}
                onChange={(event) => {
                  setType(event.target.value as LinkType);
                  setTargetId("");
                }}
              >
                {offered.map((key) => (
                  <option key={key} value={key}>
                    {assetTargetLabel(key)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id={`link-target-${asset.id}`} label={assetTargetLabel(type)}>
              <Select value={targetId} onChange={(event) => setTargetId(event.target.value)}>
                <option value="">Choose…</option>
                {(targets[type] ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Button
            variant="secondary"
            disabled={!targetId || createLink.isPending}
            onClick={() => {
              setError(null);
              createLink.mutate(
                {
                  assetId: asset.id,
                  body: {
                    target_type: type,
                    target_id: targetId,
                    sort_order: 0,
                    is_cover: false,
                  },
                },
                {
                  onSuccess: () => setTargetId(""),
                  onError: (err) => setError(apiErrorMessage(err, "Could not add it.")),
                },
              );
            }}
          >
            Add
          </Button>
        </div>
      ) : null}
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </section>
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

type AssetDialog = "details" | "edit" | "share" | "delete" | null;

function AssetTile({
  projectId,
  asset,
  rights,
}: {
  projectId: string;
  asset: MediaAsset;
  rights: GalleryRights;
}) {
  const share = useShareAsset(projectId);
  const unshare = useUnshareAsset(projectId);
  const remove = useDeleteAsset(projectId);
  const [dialog, setDialog] = useState<AssetDialog>(null);
  const [error, setError] = useState<string | null>(null);
  const name = asset.label || "Untitled";
  const { canUpload } = rights;

  async function run(
    action: () => Promise<unknown>,
    fallback: string,
    then: AssetDialog = "details",
  ) {
    setError(null);
    try {
      await action();
      setDialog(then);
    } catch (err) {
      setError(apiErrorMessage(err, fallback));
      setDialog("details");
    }
  }

  return (
    <li className="min-w-0">
      <button
        type="button"
        onClick={() => {
          setError(null);
          setDialog("details");
        }}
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
          {name}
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

      <Sheet
        open={dialog === "details" || dialog === "edit"}
        onOpenChange={(open) => {
          if (!open) setDialog(null);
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
                  <Badge variant={asset.visibility === "shared" ? "blueprint" : "neutral"}>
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
              <div className="flex flex-wrap gap-2">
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
              <Links projectId={projectId} asset={asset} rights={rights} />
            </>
          )}
        </div>
      </Sheet>
      <ConfirmDialog
        open={dialog === "share"}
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
        open={dialog === "delete"}
        title="Delete this photo?"
        description="It disappears everywhere it is used, and the file is erased after the retention period. You cannot undo this."
        confirmLabel="Delete photo"
        pending={remove.isPending}
        onCancel={() => setDialog("details")}
        onConfirm={() =>
          void run(
            () => remove.mutateAsync(asset.id),
            "Could not delete the photo.",
            null,
          )
        }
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
  rooms,
  requirements,
  suppliers,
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
          rights={{ canUpload, canCatalog, rooms, requirements, suppliers }}
        />
      ))}
    </ul>
  );
}
