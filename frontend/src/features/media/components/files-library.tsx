"use client";

import { useState } from "react";

import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ErrorState, LoadingState } from "@/features/projects/components/states";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { useRequirements, useRooms } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";

import { apiErrorMessage } from "../api";
import { useAssets } from "../hooks";
import { AssetUploader } from "./asset-uploader";
import { PhotoGallery } from "./photo-gallery";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function FilesLibrary({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canUpload = hasCapability(membership, "media.upload");
  const canCatalog = hasCapability(membership, "catalog.write");
  const canViewSuppliers = hasCapability(membership, "internal.view");
  const [kind, setKind] = useState("");
  const [visibility, setVisibility] = useState("");
  const [search, setSearch] = useState("");
  const [unassigned, setUnassigned] = useState(false);
  const { data, isLoading, error } = useAssets(projectId, {
    kind: kind || undefined,
    visibility: visibility || undefined,
    unassigned: unassigned || undefined,
    search: search || undefined,
    limit: 200,
  } as Parameters<typeof useAssets>[1]);
  const { data: roomsData } = useRooms(projectId);
  const { data: requirementsData } = useRequirements(projectId, { limit: 200 });
  const { data: suppliersData } = useSuppliers(projectId, { limit: 200 }, canViewSuppliers);

  if (isLoading) return <LoadingState label="Loading files…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load files.")} />;

  const assets = data?.results ?? [];
  const rooms = (roomsData?.results ?? []).map((r) => ({ id: r.id, name: r.name }));
  const requirements = (requirementsData?.results ?? []).map((r) => ({ id: r.id, name: r.name }));
  const suppliers = canViewSuppliers
    ? (suppliersData?.results ?? []).map((s) => ({ id: s.id, name: s.name }))
    : undefined;

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">Files</h2>
      {canUpload ? <AssetUploader projectId={projectId} /> : null}
      <Card>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <Label htmlFor="files-search">Search label or caption</Label>
            <Input id="files-search" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="files-kind">Kind</Label>
            <select id="files-kind" className={selectClass} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All kinds</option>
              <option value="photo">Photo</option>
              <option value="technical_sheet">Technical sheet</option>
              <option value="quotation">Quotation</option>
              <option value="receipt">Receipt</option>
              <option value="business_card">Business card</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="files-visibility">Visibility</Label>
            <select id="files-visibility" className={selectClass} value={visibility} onChange={(e) => setVisibility(e.target.value)}>
              <option value="">All</option>
              <option value="internal">Internal</option>
              <option value="shared">Shared</option>
            </select>
          </div>
        </div>
        <label className="mt-3 flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={unassigned}
            onChange={(e) => setUnassigned(e.target.checked)}
          />{" "}
          Unassigned only
        </label>
      </Card>
      <PhotoGallery
        projectId={projectId}
        assets={assets}
        canUpload={canUpload}
        canCatalog={canCatalog}
        rooms={rooms}
        requirements={requirements}
        suppliers={suppliers}
        emptyMessage="No files match. Upload a photo or document to get started."
      />
    </div>
  );
}
