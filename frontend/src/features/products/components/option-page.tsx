"use client";

import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { CommentThread } from "@/features/comments";
import { AssetUploader, PhotoGallery, useAssetsForTarget } from "@/features/media";
import {
  ConfirmDialog,
  getMyMembership,
  hasCapability,
  useProject,
  type ProjectDetail,
} from "@/features/projects";

import { apiErrorMessage, type ProductOption } from "../api";
import {
  useArchiveOption,
  useChangeOptionStatus,
  useOption,
  useRestoreOption,
} from "../hooks";
import { asSpecifications, sizeText } from "../labels";
import { Offers } from "./offers";
import { OptionForm } from "./option-form";
import { ProductUrlLink } from "./product-link";

function Facts({ option }: { option: ProductOption }) {
  const facts: Array<[string, string | null | undefined]> = [
    ["Manufacturer", option.manufacturer],
    ["Model number", option.model_number],
    ["Size", sizeText(option)],
    ["Colour", [option.colour, option.colour_code].filter(Boolean).join(", ")],
    ["Material", option.material],
    ["Finish", option.finish],
    ["Style", option.style],
    ["Range", option.range_name],
    ["Variant", option.variant],
    ["Product code (SKU)", option.sku],
    ["Barcode", option.barcode],
    ...asSpecifications(option.specifications).map((entry): [string, string] => [
      entry.name,
      entry.unit ? `${entry.value} ${entry.unit}` : entry.value,
    ]),
    ["Installation notes", option.installation_notes],
    ["Technical notes", option.technical_notes],
    ["Warranty", option.warranty_info],
    ["Certifications", option.certifications],
    ["Private notes", option.internal_notes],
  ];
  const shown = facts.filter(([, value]) => value);
  if (shown.length === 0 && !option.product_url) return null;
  return (
    <section aria-labelledby="facts-heading" className="space-y-3">
      <h2 id="facts-heading" className="text-section-title font-[620] text-ink">
        Details
      </h2>
      <dl className="grid grid-cols-1 gap-3 text-secondary sm:grid-cols-2">
        {shown.map(([label, value], index) => (
          // Two specifications may have the same name.
          <div key={`${label}-${index}`}>
            <dt className="font-medium text-ink">{label}</dt>
            <dd className="whitespace-pre-line break-words text-slate">{value}</dd>
          </div>
        ))}
        {option.product_url ? (
          <div>
            <dt className="font-medium text-ink">Web page</dt>
            <dd className="text-slate">
              <ProductUrlLink url={option.product_url} />
            </dd>
          </div>
        ) : null}
      </dl>
    </section>
  );
}

function RejectForm({ onReject }: { onReject: (reason: string) => Promise<void> }) {
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const { error, submit } = useSubmit("Could not reject the alternative.");
  return (
    <form
      className="space-y-4"
      onSubmit={async (event) => {
        event.preventDefault();
        setPending(true);
        await submit(() => onReject(reason.trim()));
        setPending(false);
      }}
    >
      <Field id="reject-reason" label="Reason (optional)">
        <Input
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
      <FormFooter error={error} label="Reject" pending={pending} />
    </form>
  );
}

function OptionContent({
  project,
  option,
}: {
  project: ProjectDetail;
  option: ProductOption;
}) {
  const projectId = project.id;
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const { assets } = useAssetsForTarget(projectId, "product_option", option.id);
  const { assets: storeAssets } = useAssetsForTarget(
    projectId,
    "offer",
    option.preferred_offer ?? "",
    Boolean(option.preferred_offer),
  );
  const changeStatus = useChangeOptionStatus(projectId);
  const archiveOption = useArchiveOption(projectId);
  const restoreOption = useRestoreOption(projectId);
  const [dialog, setDialog] = useState<"edit" | "reject" | "archive" | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const close = () => setDialog(null);
  const archived = Boolean(option.archived_at);
  const can = (status: string) =>
    canWrite && !archived && option.allowed_transitions.includes(status);

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    close();
  }
  const move = (to: ProductOption["status"], reason = "") =>
    changeStatus.mutateAsync({ id: option.id, body: { to, reason } });
  const fallback = "Could not change the status.";

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <PageHeader
          title={option.name}
          subtitle={option.description}
          actions={
            !canWrite ? undefined : archived ? (
              <Button
                variant="secondary"
                disabled={restoreOption.isPending}
                onClick={() =>
                  void run(
                    () => restoreOption.mutateAsync(option.id),
                    "Could not restore the alternative.",
                  )
                }
              >
                Restore alternative
              </Button>
            ) : can("shortlisted") ? (
              <Button
                variant="secondary"
                disabled={changeStatus.isPending}
                onClick={() => void run(() => move("shortlisted"), fallback)}
              >
                Shortlist
              </Button>
            ) : undefined
          }
          menu={
            canWrite && !archived ? (
              <Menu>
                <MenuTrigger asChild>
                  <Button variant="ghost" iconOnly aria-label="Alternative options">
                    <MoreHorizontal
                      aria-hidden="true"
                      className="h-5 w-5"
                      strokeWidth={1.75}
                    />
                  </Button>
                </MenuTrigger>
                <MenuContent align="end">
                  <MenuItem onSelect={() => setDialog("edit")}>Edit</MenuItem>
                  <MenuItem asChild>
                    <Link href={`/projects/${projectId}/visits?option=${option.id}`}>
                      Log a visit
                    </Link>
                  </MenuItem>
                  {can("candidate") ? (
                    <MenuItem
                      onSelect={() => void run(() => move("candidate"), fallback)}
                    >
                      {option.status === "rejected"
                        ? "Consider again"
                        : "Remove from shortlist"}
                    </MenuItem>
                  ) : null}
                  {can("rejected") ? (
                    <MenuItem onSelect={() => setDialog("reject")}>Reject</MenuItem>
                  ) : null}
                  <MenuItem onSelect={() => setDialog("archive")}>Archive</MenuItem>
                </MenuContent>
              </Menu>
            ) : undefined
          }
        />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <StatusChip kind="option" status={option.status} />
          {archived ? <Badge>Archived</Badge> : null}
          {option.is_draft ? <Badge>No item yet</Badge> : null}
          {option.requirement ? (
            <Link
              href={`/projects/${projectId}/requirements/${option.requirement}`}
              className="inline-flex min-h-11 items-center text-body text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
            >
              Back to the item
            </Link>
          ) : null}
        </div>
        {option.rejection_reason ? (
          <p className="text-secondary text-slate">
            Reason for rejecting: {option.rejection_reason}
          </p>
        ) : null}
      </div>
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}

      <Offers project={project} option={option} />
      <Facts option={option} />
      <Disclosure title="Photos and files" count={assets.length + storeAssets.length}>
        <PhotoGallery
          projectId={projectId}
          // Files of the store to buy from, such as a quote, belong here too.
          assets={[
            ...assets,
            ...storeAssets.filter(
              (asset) => !assets.some((entry) => entry.id === asset.id),
            ),
          ]}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No photos of this product yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader
            projectId={projectId}
            linkType="product_option"
            linkId={option.id}
          />
        ) : null}
      </Disclosure>
      <CommentThread projectId={projectId} optionId={option.id} />

      {canWrite ? (
        <>
          <Sheet
            open={dialog === "edit"}
            onOpenChange={(open) => !open && close()}
            title="Edit alternative"
          >
            <OptionForm projectId={projectId} initial={option} onSaved={close} />
          </Sheet>
          <Sheet
            open={dialog === "reject"}
            onOpenChange={(open) => !open && close()}
            title="Reject this alternative?"
            description="It is hidden from the list and the comparison. You can consider it again later."
          >
            <RejectForm
              onReject={async (reason) => {
                await move("rejected", reason);
                close();
              }}
            />
          </Sheet>
          <ConfirmDialog
            open={dialog === "archive"}
            title="Archive this alternative?"
            description="It disappears from your lists. Its stores and prices are kept and you can restore it."
            confirmLabel="Archive alternative"
            pending={archiveOption.isPending}
            onCancel={close}
            onConfirm={() =>
              void run(
                () => archiveOption.mutateAsync(option.id),
                "Could not archive the alternative.",
              )
            }
          />
        </>
      ) : null}
    </div>
  );
}

export function OptionDetail({
  projectId,
  optionId,
}: {
  projectId: string;
  optionId: string;
}) {
  const { data: project } = useProject(projectId);
  const canRead = hasCapability(getMyMembership(project), "project.view");
  const { data: option, error } = useOption(projectId, optionId, canRead);
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load this alternative.")} />
    );
  if (!project || !option) return <LoadingState label="Loading alternative…" />;
  return <OptionContent key={option.id} project={project} option={option} />;
}
