"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ConfirmDialog } from "@/features/projects/components/confirm-dialog";
import { EmptyState } from "@/features/projects/components/states";

import { apiErrorMessage, contentUrl, isImageAsset, type MediaAsset } from "../api";
import { useCreateAssetLink, useDeleteAsset, useDeleteAssetLink, useShareAsset, useUnshareAsset, useUpdateAsset } from "../hooks";

export interface LinkTargetOption {
  id: string;
  name: string;
}

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function rejectText(asset: MediaAsset): string {
  switch (asset.reject_reason) {
    case "malware":
      return "Rejected: malware detected.";
    case "scan_unavailable":
      return "Rejected: virus scanner unavailable.";
    case "invalid_image":
      return "Rejected: invalid or corrupt image.";
    case "stale_pending":
      return "Rejected: processing timed out.";
    case "processing_failed":
      return "Rejected: image processing failed after retries.";
    default:
      return "Rejected.";
  }
}

function AssetCard({
  projectId,
  asset,
  canUpload,
  canCatalog,
  rooms,
  requirements,
  suppliers,
}: {
  projectId: string;
  asset: MediaAsset;
  canUpload: boolean;
  canCatalog: boolean;
  rooms?: LinkTargetOption[];
  requirements?: LinkTargetOption[];
  suppliers?: LinkTargetOption[];
}) {
  const update = useUpdateAsset(projectId);
  const share = useShareAsset(projectId);
  const unshare = useUnshareAsset(projectId);
  const remove = useDeleteAsset(projectId);
  const createLink = useCreateAssetLink(projectId);
  const deleteLink = useDeleteAssetLink(projectId);
  const [editing, setEditing] = useState(false);
  const [label, setLabel] = useState(asset.label ?? "");
  const [caption, setCaption] = useState(asset.caption ?? "");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmShare, setConfirmShare] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [linkType, setLinkType] = useState<"room" | "requirement" | "supplier">("room");
  const [linkId, setLinkId] = useState("");

  const targets =
    linkType === "room" ? (rooms ?? []) : linkType === "supplier" ? (suppliers ?? []) : (requirements ?? []);
  const showLinkControls =
    canUpload && canCatalog && (rooms !== undefined || requirements !== undefined || suppliers !== undefined);

  async function saveMeta() {
    setError(null);
    try {
      await update.mutateAsync({ id: asset.id, body: { label, caption } });
      setEditing(false);
    } catch (err) {
      setError(apiErrorMessage(err, "Could not save."));
    }
  }

  return (
    <Card>
      {asset.status === "ready" && isImageAsset(asset) ? (
        // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
        <img
          src={contentUrl(projectId, asset.id, "thumb")}
          alt={asset.label || "Uploaded photo"}
          className="mb-2 max-h-48 w-full rounded object-cover"
          loading="lazy"
        />
      ) : asset.status === "pending_scan" ? (
        <p role="status" className="mb-2 rounded bg-neutral-100 p-3 text-sm text-neutral-700">
          Processing… scanning and preparing this file.
        </p>
      ) : asset.status === "rejected" ? (
        <p role="alert" className="mb-2 rounded bg-red-50 p-3 text-sm text-red-800">
          {rejectText(asset)}
        </p>
      ) : null}
      <p className="font-medium">{asset.label || "Untitled"}</p>
      {asset.caption ? <p className="mt-1 text-sm text-neutral-700">{asset.caption}</p> : null}
      <p className="mt-1 text-sm text-neutral-600">
        {String(asset.kind).replaceAll("_", " ")} · {asset.visibility}
        {asset.width && asset.height ? ` · ${asset.width}×${asset.height}` : ""}
      </p>
      {asset.links && asset.links.length > 0 ? (
        <p className="mt-1 text-sm text-neutral-600">
          Linked to: {asset.links.map((l) => `${l.target_type}`).join(", ")}
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {error}
        </p>
      ) : null}

      {editing ? (
        <div className="mt-3 space-y-2">
          <div className="space-y-1">
            <Label htmlFor={`label-${asset.id}`}>Label</Label>
            <Input id={`label-${asset.id}`} value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`caption-${asset.id}`}>Caption</Label>
            <Input id={`caption-${asset.id}`} value={caption} onChange={(e) => setCaption(e.target.value)} />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={saveMeta} disabled={update.isPending}>
              Save
            </Button>
            <Button variant="outline" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      <div className="mt-3 flex flex-wrap gap-2">
        {asset.status === "ready" ? (
          <a
            className="inline-flex min-h-11 items-center rounded-md border border-neutral-300 px-3 text-sm font-medium underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            href={contentUrl(projectId, asset.id, "original", true)}
          >
            Download
          </a>
        ) : null}
        {canUpload && !editing ? (
          <Button variant="outline" onClick={() => setEditing(true)}>
            Edit label
          </Button>
        ) : null}
        {canUpload && asset.visibility === "internal" ? (
          <Button variant="outline" onClick={() => setConfirmShare(true)}>
            Share externally
          </Button>
        ) : null}
        {canUpload && asset.visibility === "shared" ? (
          <Button
            variant="outline"
            disabled={unshare.isPending}
            onClick={async () => {
              setError(null);
              try {
                await unshare.mutateAsync(asset.id);
              } catch (err) {
                setError(apiErrorMessage(err, "Could not unshare."));
              }
            }}
          >
            Stop sharing
          </Button>
        ) : null}
        {canUpload ? (
          <Button variant="destructive" onClick={() => setConfirmDelete(true)}>
            Delete
          </Button>
        ) : null}
      </div>

      {showLinkControls ? (
        <div className="mt-3 space-y-2 border-t border-neutral-200 pt-3">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div className="space-y-1">
              <Label htmlFor={`link-type-${asset.id}`}>Link to</Label>
              <select
                id={`link-type-${asset.id}`}
                className={selectClass}
                value={linkType}
                onChange={(e) => {
                  setLinkType(e.target.value as "room" | "requirement" | "supplier");
                  setLinkId("");
                }}
              >
                {rooms !== undefined ? <option value="room">Room</option> : null}
                {requirements !== undefined ? <option value="requirement">Requirement</option> : null}
                {suppliers !== undefined ? <option value="supplier">Supplier</option> : null}
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor={`link-target-${asset.id}`}>Target</Label>
              <select id={`link-target-${asset.id}`} className={selectClass} value={linkId} onChange={(e) => setLinkId(e.target.value)}>
                <option value="">Choose…</option>
                {targets.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <Button
            variant="outline"
            disabled={!linkId || createLink.isPending}
            onClick={async () => {
              setError(null);
              try {
                await createLink.mutateAsync({
                  assetId: asset.id,
                  body: { target_type: linkType, target_id: linkId, sort_order: 0, is_cover: false },
                });
              } catch (err) {
                setError(apiErrorMessage(err, "Could not link."));
              }
            }}
          >
            Link
          </Button>
          {(asset.links ?? []).map((link) => (
            <div key={link.id} className="flex items-center justify-between gap-2 text-sm">
              <span>
                {link.target_type}
                {link.is_cover ? " (cover)" : ""}
              </span>
              <Button
                variant="outline"
                disabled={deleteLink.isPending}
                onClick={async () => {
                  setError(null);
                  try {
                    await deleteLink.mutateAsync({ assetId: asset.id, linkId: link.id });
                  } catch (err) {
                    setError(apiErrorMessage(err, "Could not unlink."));
                  }
                }}
              >
                Unlink
              </Button>
            </div>
          ))}
        </div>
      ) : null}

      <ConfirmDialog
        open={confirmShare}
        title="Share this file externally?"
        description="Builders and viewers will be able to see and download this file. Internal files stay hidden from them."
        confirmLabel="Share file"
        pending={share.isPending}
        onCancel={() => setConfirmShare(false)}
        onConfirm={async () => {
          setError(null);
          try {
            await share.mutateAsync(asset.id);
            setConfirmShare(false);
          } catch (err) {
            setConfirmShare(false);
            setError(apiErrorMessage(err, "Could not share."));
          }
        }}
      />
      <ConfirmDialog
        open={confirmDelete}
        title="Delete this file?"
        description="The file will be removed from view and its bytes purged after the retention period. This cannot be undone from here."
        confirmLabel="Delete file"
        pending={remove.isPending}
        onCancel={() => setConfirmDelete(false)}
        onConfirm={async () => {
          setError(null);
          try {
            await remove.mutateAsync(asset.id);
            setConfirmDelete(false);
          } catch (err) {
            setConfirmDelete(false);
            setError(apiErrorMessage(err, "Could not delete."));
          }
        }}
      />
    </Card>
  );
}

export function PhotoGallery({
  projectId,
  assets,
  canUpload = false,
  canCatalog = false,
  rooms,
  requirements,
  suppliers,
  emptyMessage = "No files yet.",
}: {
  projectId: string;
  assets: MediaAsset[];
  canUpload?: boolean;
  canCatalog?: boolean;
  rooms?: LinkTargetOption[];
  requirements?: LinkTargetOption[];
  suppliers?: LinkTargetOption[];
  emptyMessage?: string;
}) {
  if (assets.length === 0) return <EmptyState message={emptyMessage} />;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {assets.map((asset) => (
        <AssetCard
          key={asset.id}
          projectId={projectId}
          asset={asset}
          canUpload={canUpload}
          canCatalog={canCatalog}
          rooms={rooms}
          requirements={requirements}
          suppliers={suppliers}
        />
      ))}
    </div>
  );
}
