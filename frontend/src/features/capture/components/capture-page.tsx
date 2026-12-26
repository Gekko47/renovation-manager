"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useOptions, type ProductOption } from "@/features/products";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  NotFoundState,
  useProject,
} from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { ApiError } from "@/lib/api/client";

import { CaptureForm, type CaptureContext } from "./capture-form";
import { PendingUploads } from "./pending-uploads";

/** Products saved before anyone decided what they are for. */
function ProductsWithoutItem({ projectId }: { projectId: string }) {
  const { showToast } = useToast();
  const { data, isLoading, error } = useOptions(projectId, {
    is_draft: true,
    limit: 200,
  });
  const [finishing, setFinishing] = useState<ProductOption | null>(null);
  if (isLoading) return <LoadingState label="Loading products…" rows={1} />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the products.")} />
    );
  const drafts = data?.results ?? [];
  if (drafts.length === 0) return null;
  return (
    <section aria-labelledby="without-item-title" className="space-y-2">
      <h2 id="without-item-title" className="text-section-title font-[620] text-ink">
        Products without an item
      </h2>
      <RowGroup>
        {drafts.map((draft) => (
          <ListRow
            key={draft.id}
            title={<span className="break-words">{draft.name}</span>}
            subtitle={draft.description || undefined}
            trailing={
              <Button
                variant="secondary"
                size="compact"
                aria-label={`Choose item for ${draft.name}`}
                onClick={() => setFinishing(draft)}
              >
                Choose item
              </Button>
            }
          />
        ))}
      </RowGroup>
      <Sheet
        open={finishing !== null}
        onOpenChange={(open) => {
          if (!open) setFinishing(null);
        }}
        title={finishing?.name ?? "Product"}
      >
        {finishing ? (
          <CaptureForm
            projectId={projectId}
            draft={finishing}
            onSaved={({ name, uploaded }) => {
              setFinishing(null);
              showToast({
                message: uploaded ? `Saved ${name}.` : `${name} is saved on this device.`,
              });
            }}
          />
        ) : null}
      </Sheet>
    </section>
  );
}

export function CapturePage({
  projectId,
  context,
}: {
  projectId: string;
  context: CaptureContext;
}) {
  const { data: project, isLoading, error } = useProject(projectId);
  if (isLoading) return <LoadingState label="Loading…" />;
  if (error instanceof ApiError && [403, 404].includes(error.status))
    return <NotFoundState />;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load this project.")} />
    );
  if (!project) return <NotFoundState />;
  if (!hasCapability(getMyMembership(project), "catalog.write"))
    return <ForbiddenState message="Your role cannot add products." />;

  return (
    <div className="max-w-xl space-y-6">
      <PageHeader
        title="Add product"
        subtitle="Photograph a product and note its price. Choose the item now or later."
      />
      <PendingUploads projectId={projectId} />
      <Card>
        <CaptureForm projectId={projectId} context={context} />
      </Card>
      <ProductsWithoutItem projectId={projectId} />
    </div>
  );
}
