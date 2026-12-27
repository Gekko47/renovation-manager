"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Select } from "@/components/ui/select";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { TypeChip } from "@/components/ui/type-icon";
import { useAddStart } from "@/features/capture/add-context";
import { CommentThread } from "@/features/comments";
import { AlternativeCards, DecisionSection } from "@/features/decisions";
import { AssetUploader, PhotoGallery, useAssetsForTarget } from "@/features/media";
import { WhereToBuy } from "@/features/products";
import {
  ConfirmDialog,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { SeenAt } from "@/features/visits";
import { formatMoney } from "@/lib/money";
import { plainQuantity, unitLabel } from "@/lib/quantity";
import { REQUIREMENT_STATUS_TONES, type RequirementStatusValue } from "@/lib/ui/tone";
import { cn } from "@/lib/utils";

import { apiErrorMessage, type Requirement, type TimelineItem } from "../api";
import {
  useArchiveRequirement,
  useCategories,
  useRequirement,
  useRequirementHistory,
  useRestoreRequirement,
  useRooms,
  useTransitionRequirement,
} from "../hooks";
import { transitionSchema, type TransitionValues } from "../schemas";
import { roomSwatch } from "../labels";
import { ItemSheet } from "./item-form";

function statusLabel(status: string): string {
  return (
    REQUIREMENT_STATUS_TONES[status as RequirementStatusValue]?.label ??
    status.replaceAll("_", " ")
  );
}

function StatusForm({
  projectId,
  item,
  onDone,
}: {
  projectId: string;
  item: Requirement;
  onDone: () => void;
}) {
  const transition = useTransitionRequirement(projectId);
  const { error, submit } = useSubmit("Could not change the status.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<TransitionValues>({ resolver: zodResolver(transitionSchema) });

  if (item.allowed_transitions.length === 0) {
    return (
      <p className="text-secondary text-slate">
        The next step comes from a decision or an order, not from here.
      </p>
    );
  }
  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={handleSubmit((values) =>
        submit(async () => {
          await transition.mutateAsync({
            id: item.id,
            body: { to: values.to, reason: values.reason ?? "" },
          });
          onDone();
        }),
      )}
    >
      <Field id="transition-to" label="Move to status" error={errors.to?.message}>
        <Select {...register("to")}>
          {item.allowed_transitions.map((status) => (
            <option key={status} value={status}>
              {statusLabel(status)}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        id="transition-reason"
        label="Reason (optional)"
        error={errors.reason?.message}
      >
        <Input maxLength={500} {...register("reason")} />
      </Field>
      <FormFooter error={error} label="Save status" pending={isSubmitting} />
    </form>
  );
}

const optionStatusLabel = (status: string | null | undefined) =>
  String(status ?? "").replaceAll("_", " ");

function historyText(event: TimelineItem): string {
  if (event.kind === "decision") return `Decision: ${optionStatusLabel(event.state)}`;
  if (event.kind === "comment") return `Comment (${event.visibility}): ${event.body}`;
  if (event.kind === "option_status")
    return `Alternative: ${optionStatusLabel(event.from_status)} → ${optionStatusLabel(event.to_status)}`;
  return `Item: ${statusLabel(String(event.from_status ?? ""))} → ${statusLabel(String(event.to_status ?? ""))}`;
}

function History({ projectId, itemId }: { projectId: string; itemId: string }) {
  const { data, error, isLoading } = useRequirementHistory(projectId, itemId);
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the history.")} />;
  if (isLoading) return <LoadingState label="Loading history…" />;
  if (!data || data.length === 0)
    return <p className="text-secondary text-slate">No changes yet.</p>;
  return (
    <ul className="space-y-3 text-secondary">
      {data.map((event) => (
        <li key={`${event.kind}-${event.id}`}>
          <p className="text-ink">{historyText(event)}</p>
          {event.reason ? <p className="text-slate">{event.reason}</p> : null}
          <time dateTime={event.created_at} className="text-caption text-slate">
            {new Date(event.created_at).toLocaleString("en-GB", {
              dateStyle: "medium",
              timeStyle: "short",
            })}
          </time>
        </li>
      ))}
    </ul>
  );
}

type ItemDialog = "status" | "edit" | "archive" | null;

function ItemContent({ projectId, item }: { projectId: string; item: Requirement }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write");
  const canUpload = hasCapability(membership, "media.upload");
  const isInternal = hasCapability(membership, "internal.view");
  const { data: rooms } = useRooms(projectId);
  const { data: types } = useCategories(projectId);
  const { assets } = useAssetsForTarget(projectId, "requirement", item.id);
  const archiveItem = useArchiveRequirement(projectId);
  const restoreItem = useRestoreRequirement(projectId);
  const [dialog, setDialog] = useState<ItemDialog>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const archived = Boolean(item.archived_at);
  const room = rooms?.results.find((entry) => entry.id === item.room);
  const type = types?.results.find((entry) => entry.id === item.category);
  const swatch = roomSwatch(room?.room_type);
  const open = canWrite && !archived && item.status !== "cancelled";
  useAddStart(open ? { roomId: item.room ?? undefined, itemId: item.id } : {});
  const closeDialog = (open: boolean) => {
    if (!open) setDialog(null);
  };

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    setDialog(null);
  }

  const facts: Array<[string, string | null | undefined]> = [
    ["Needed by", item.needed_by],
    ["Priority", item.priority === "normal" ? null : item.priority],
    [
      "Estimated unit cost",
      item.estimated_unit_cost
        ? `${formatMoney(item.estimated_unit_cost)} ${project?.currency ?? ""}`
        : null,
    ],
    ["Description", item.description],
    ["Installation notes", item.installation_notes],
    ["Technical notes", item.technical_notes],
    ["Internal notes", item.internal_notes],
  ];
  const shownFacts = facts.filter(([, value]) => value);

  return (
    <div className="space-y-6">
      <div
        className={cn(
          "-mx-page -mt-6 space-y-3 px-page py-5 md:-mx-page-md md:px-page-md",
          swatch,
        )}
      >
        <div className="flex items-start gap-3">
          <TypeChip kind={type?.kind} className="mt-0.5 bg-surface" />
          <div className="min-w-0 flex-1">
            <PageHeader
              title={item.name}
              subtitle={
                archived
                  ? "This item is archived."
                  : type && type.name !== item.name
                    ? type.name
                    : undefined
              }
              actions={
                !canWrite ? undefined : archived ? (
                  <Button
                    variant="secondary"
                    disabled={restoreItem.isPending}
                    onClick={() =>
                      void run(
                        () => restoreItem.mutateAsync(item.id),
                        "Could not restore the item.",
                      )
                    }
                  >
                    Restore item
                  </Button>
                ) : undefined
              }
              menu={
                canWrite && !archived ? (
                  <Menu>
                    <MenuTrigger asChild>
                      <Button variant="ghost" iconOnly aria-label="Item options">
                        <MoreHorizontal
                          aria-hidden="true"
                          className="h-5 w-5"
                          strokeWidth={1.75}
                        />
                      </Button>
                    </MenuTrigger>
                    <MenuContent align="end">
                      {isInternal ? (
                        <MenuItem asChild>
                          <Link
                            href={`/projects/${projectId}/visits?requirement=${item.id}`}
                          >
                            Shop for this
                          </Link>
                        </MenuItem>
                      ) : null}
                      <MenuItem onSelect={() => setDialog("edit")}>Edit item</MenuItem>
                      <MenuItem onSelect={() => setDialog("status")}>
                        Change status
                      </MenuItem>
                      <MenuItem onSelect={() => setDialog("archive")}>
                        Archive item
                      </MenuItem>
                    </MenuContent>
                  </Menu>
                ) : undefined
              }
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-body text-ink">
          {room ? (
            <Link
              href={`/projects/${projectId}/rooms/${room.id}`}
              className="inline-flex min-h-11 items-center font-medium underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
            >
              {room.name}
            </Link>
          ) : item.room ? null : (
            <span>No room</span>
          )}
          <span className="numeric">
            {plainQuantity(item.quantity ?? "1")} {unitLabel(item.unit)}
          </span>
          <StatusChip status={item.status} />
        </div>
      </div>
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      <AlternativeCards
        projectId={projectId}
        item={item}
        kind={type?.kind}
        swatch={swatch}
      />
      <DecisionSection projectId={projectId} requirementId={item.id} />
      <WhereToBuy
        projectId={projectId}
        requirementId={item.id}
        unit={unitLabel(item.unit)}
      />
      {shownFacts.length > 0 ? (
        <dl className="grid grid-cols-1 gap-3 text-secondary sm:grid-cols-2">
          {shownFacts.map(([label, value]) => (
            <div key={label}>
              <dt className="font-medium text-ink">{label}</dt>
              <dd className="whitespace-pre-line text-slate">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {isInternal ? <SeenAt projectId={projectId} requirementId={item.id} /> : null}
      <CommentThread projectId={projectId} requirementId={item.id} />
      <Disclosure title="Photos and files" count={assets.length}>
        <PhotoGallery
          projectId={projectId}
          assets={assets}
          canUpload={canUpload}
          canCatalog={canWrite}
          emptyMessage="No photos or files for this item yet."
        />
        {canUpload && canWrite && !archived ? (
          <AssetUploader projectId={projectId} linkType="requirement" linkId={item.id} />
        ) : null}
      </Disclosure>
      {isInternal ? (
        <Disclosure title="History">
          <History projectId={projectId} itemId={item.id} />
        </Disclosure>
      ) : null}

      {canWrite ? (
        <>
          <Sheet
            open={dialog === "status"}
            onOpenChange={closeDialog}
            title="Change status"
          >
            <StatusForm
              projectId={projectId}
              item={item}
              onDone={() => setDialog(null)}
            />
          </Sheet>
          <ItemSheet
            projectId={projectId}
            item={item}
            open={dialog === "edit"}
            onOpenChange={closeDialog}
          />
          <ConfirmDialog
            open={dialog === "archive"}
            title="Archive this item?"
            description="The item disappears from your lists. You can restore it later."
            confirmLabel="Archive item"
            pending={archiveItem.isPending}
            onCancel={() => setDialog(null)}
            onConfirm={() =>
              void run(
                () => archiveItem.mutateAsync(item.id),
                "Could not archive the item.",
              )
            }
          />
        </>
      ) : null}
    </div>
  );
}

export function ItemDetail({ projectId, reqId }: { projectId: string; reqId: string }) {
  const { data: item, isLoading, error } = useRequirement(projectId, reqId);
  if (isLoading) return <LoadingState label="Loading item…" />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load this item.")} />;
  if (!item) return <ErrorState message="Item not found." />;
  return <ItemContent key={item.id} projectId={projectId} item={item} />;
}
