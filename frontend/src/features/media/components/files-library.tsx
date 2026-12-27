"use client";

import { useState } from "react";

import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { useRequirements, useRooms } from "@/features/requirements";
import { useSuppliers } from "@/features/suppliers";

import { apiErrorMessage, type AssetKind, type AssetVisibility } from "../api";
import { useAssets } from "../hooks";
import { assetKindLabel } from "../labels";
import { assetKinds } from "../schemas";
import { AssetUploader } from "./asset-uploader";
import { PhotoGallery, type LinkTargetOption } from "./photo-gallery";

const names = (rows: LinkTargetOption[] | undefined) =>
  (rows ?? []).map(({ id, name }) => ({ id, name }));

/** Every photo in the project, including those that belong to nothing yet. */
export function FilesLibrary({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canUpload = hasCapability(membership, "media.upload");
  const canCatalog = hasCapability(membership, "catalog.write");
  const isInternal = hasCapability(membership, "internal.view");
  const [kind, setKind] = useState<AssetKind | "">("");
  const [visibility, setVisibility] = useState<AssetVisibility | "">("");
  const [search, setSearch] = useState("");
  const [unassigned, setUnassigned] = useState(false);
  const { data, isLoading, error } = useAssets(projectId, {
    kind: kind || undefined,
    visibility: visibility || undefined,
    unassigned: unassigned || undefined,
    search: search || undefined,
    limit: 200,
  });
  const { data: rooms } = useRooms(projectId);
  const { data: items } = useRequirements(projectId, { limit: 200 });
  const { data: stores } = useSuppliers(projectId, { limit: 200 }, isInternal);
  const filtered = Boolean(kind || visibility || search || unassigned);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Files"
        subtitle="All photos of this project in one place."
        actions={canUpload ? <AssetUploader projectId={projectId} /> : undefined}
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 lg:items-end">
        <Field id="files-search" label="Search files">
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </Field>
        <Field id="files-kind" label="Type">
          <Select
            value={kind}
            onChange={(event) => setKind(event.target.value as AssetKind | "")}
          >
            <option value="">Any type</option>
            {assetKinds.map((value) => (
              <option key={value} value={value}>
                {assetKindLabel(value)}
              </option>
            ))}
          </Select>
        </Field>
        {isInternal ? (
          <>
            <Field id="files-visibility" label="Who can see it">
              <Select
                value={visibility}
                onChange={(event) =>
                  setVisibility(event.target.value as AssetVisibility | "")
                }
              >
                <option value="">Anyone</option>
                <option value="internal">Only the household and editors</option>
                <option value="shared">Also builders and viewers</option>
              </Select>
            </Field>
            <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
              <input
                type="checkbox"
                className="h-5 w-5 accent-blueprint"
                checked={unassigned}
                onChange={(event) => setUnassigned(event.target.checked)}
              />
              Not used anywhere yet
            </label>
          </>
        ) : null}
      </div>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the files.")} />
      ) : isLoading ? (
        <LoadingState label="Loading files…" />
      ) : (
        <PhotoGallery
          projectId={projectId}
          assets={data?.results ?? []}
          canUpload={canUpload}
          canCatalog={canCatalog}
          rooms={names(rooms?.results)}
          requirements={names(items?.results)}
          suppliers={isInternal ? names(stores?.results) : undefined}
          emptyMessage={
            filtered ? "No files match." : canUpload ? "No photos yet. Add the first one." : "Nothing has been shared with you yet."
          }
        />
      )}
      {data && data.count > data.results.length ? (
        <p className="text-secondary text-slate">
          Showing {data.results.length} of {data.count} files. Search to find the others.
        </p>
      ) : null}
    </div>
  );
}
