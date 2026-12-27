"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { useToast } from "@/components/ui/toast";
import { useCanRead } from "@/features/ocr";
import { useOptions, type ProductOption } from "@/features/products";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  NotFoundState,
  useProject,
} from "@/features/projects";
import { apiErrorMessage } from "@/features/projects/api";
import { SortPhotos } from "@/features/sorting";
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

/** One product at a time, or many photos where the server can read them. */
function WaysToAdd({
  projectId,
  context,
  manyPhotos,
}: {
  projectId: string;
  context: CaptureContext;
  manyPhotos: boolean;
}) {
  const canRead = useCanRead(projectId);
  const single = (
    <Card>
      <CaptureForm projectId={projectId} context={context} />
    </Card>
  );
  if (!canRead) return single;
  return (
    <Tabs defaultValue={manyPhotos ? "photos" : "product"}>
      <TabsList aria-label="How to add">
        <TabsTrigger value="product">One product</TabsTrigger>
        <TabsTrigger value="photos">Many photos</TabsTrigger>
      </TabsList>
      <TabsContent value="product">{single}</TabsContent>
      <TabsContent value="photos">
        <SortPhotos
          projectId={projectId}
          supplierId={context.supplierId}
          requirementId={context.requirementId}
        />
      </TabsContent>
    </Tabs>
  );
}

export function CapturePage({
  projectId,
  context,
  manyPhotos = false,
}: {
  projectId: string;
  context: CaptureContext;
  /** Open on adding many photos at once. */
  manyPhotos?: boolean;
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
      <WaysToAdd projectId={projectId} context={context} manyPhotos={manyPhotos} />
      <ProductsWithoutItem projectId={projectId} />
    </div>
  );
}
