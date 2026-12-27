"use client";

import { ChevronRight, ImageOff } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { contentUrl, isImageAsset, useAssetsForTarget } from "@/features/media";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";

import { apiErrorMessage, type ProductOption } from "../api";
import { useOptions } from "../hooks";
import { OptionForm } from "./option-form";

function AlternativeRow({
  projectId,
  option,
}: {
  projectId: string;
  option: ProductOption;
}) {
  const { assets } = useAssetsForTarget(projectId, "product_option", option.id);
  const photo = assets.find((asset) => asset.status === "ready" && isImageAsset(asset));
  const maker = [option.manufacturer, option.model_number].filter(Boolean).join(", ");
  return (
    <ListRow
      className="relative hover:bg-plaster"
      leading={
        photo ? (
          // eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy
          <img
            src={contentUrl(projectId, photo.id, "thumb")}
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
          href={`/projects/${projectId}/options/${option.id}`}
          className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
        >
          {option.name}
        </Link>
      }
      trailing={
        <ChevronRight
          aria-hidden="true"
          className="h-5 w-5 text-slate"
          strokeWidth={1.75}
        />
      }
    >
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
        <StatusChip kind="option" status={option.status} />
        {option.archived_at ? <Badge>Archived</Badge> : null}
        {maker ? <span className="break-words">{maker}</span> : null}
      </div>
    </ListRow>
  );
}

/** The products considered for one item. */
export function RequirementOptionsSection({
  projectId,
  reqId,
}: {
  projectId: string;
  reqId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canRead = hasCapability(membership, "project.view");
  const canWrite = hasCapability(membership, "catalog.write");
  const [showRejected, setShowRejected] = useState(false);
  const [adding, setAdding] = useState(false);
  const { data, isLoading, error } = useOptions(
    projectId,
    { requirement: reqId, include_rejected: showRejected || undefined, limit: 50 },
    canRead,
  );
  const options = data?.results ?? [];

  return (
    <section aria-labelledby="requirement-options-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="requirement-options-heading"
          className="text-section-title font-[620] text-ink"
        >
          Alternatives
        </h2>
        <div className="flex flex-wrap items-center gap-4">
          {options.length > 1 ? (
            <Link
              className="inline-flex min-h-11 items-center text-secondary font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
              href={`/projects/${projectId}/requirements/${reqId}/compare`}
            >
              Compare
            </Link>
          ) : null}
          {canWrite ? (
            <Button variant="secondary" onClick={() => setAdding(true)}>
              Add alternative
            </Button>
          ) : null}
        </div>
      </div>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the alternatives.")} />
      ) : isLoading || !project ? (
        <LoadingState label="Loading alternatives…" />
      ) : options.length === 0 ? (
        <EmptyState
          message={
            canWrite
              ? "No alternatives yet. Add the products you are considering."
              : "No products to show yet."
          }
        />
      ) : (
        <RowGroup>
          {options.map((option) => (
            <AlternativeRow key={option.id} projectId={projectId} option={option} />
          ))}
        </RowGroup>
      )}
      {canWrite ? (
        <>
          <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
            <input
              type="checkbox"
              className="h-5 w-5 accent-blueprint"
              checked={showRejected}
              onChange={(event) => setShowRejected(event.target.checked)}
            />
            Show rejected alternatives
          </label>
          <Sheet
            open={adding}
            onOpenChange={setAdding}
            title="Add alternative"
            description="A product you are considering for this item."
          >
            <OptionForm
              projectId={projectId}
              requirementId={reqId}
              onSaved={() => setAdding(false)}
            />
          </Sheet>
        </>
      ) : null}
    </section>
  );
}
