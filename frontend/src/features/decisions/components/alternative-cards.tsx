"use client";

import { Check, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { useToast } from "@/components/ui/toast";
import { useAdd } from "@/features/capture/add-context";
import { useComparison, type ComparisonOption } from "@/features/products";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import type { Requirement } from "@/features/requirements/api";
import { ItemPicture } from "@/features/requirements/components/item-picture";
import { formatMoney } from "@/lib/money";
import { plainQuantity, unitLabel } from "@/lib/quantity";

import { apiErrorMessage, type Decision } from "../api";
import {
  useApproveDecision,
  useCreateDecision,
  useDecisions,
  useRevokeDecision,
} from "../hooks";
import { ChooseForm } from "./decisions";

function Price({
  option,
  currency,
  unit,
}: {
  option: ComparisonOption;
  currency: string;
  unit: Requirement["unit"];
}) {
  // A price in another currency cannot be compared, but it is still a price.
  const [amount, code] = option.converted_unit_price
    ? [option.converted_unit_price, currency]
    : [option.price?.amount, option.price?.currency];
  if (amount && code)
    return (
      <p className="text-ink">
        <span className="numeric text-row-title font-semibold">
          {formatMoney(amount)} {code}
        </span>
        {unit === "each" ? null : (
          <span className="text-secondary text-slate"> / {unitLabel(unit)}</span>
        )}
      </p>
    );
  return option.unpriced ? (
    <p className="text-secondary text-slate">No price yet</p>
  ) : null;
}

/** The alternatives of one item as large pictures, with the button to choose one. */
export function AlternativeCards({
  projectId,
  item,
  kind,
  swatch,
}: {
  projectId: string;
  item: Requirement;
  /** The type of the item, shown where there is no photo. */
  kind: string | null | undefined;
  /** Colour class of the room. */
  swatch: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const isInternal = hasCapability(membership, "internal.view");
  const canWrite = hasCapability(membership, "catalog.write") && !item.archived_at;
  const canPropose = hasCapability(membership, "decisions.propose") && !item.archived_at;
  const canApprove = hasCapability(membership, "decisions.approve") && !item.archived_at;
  const openAdd = useAdd();
  const { showToast } = useToast();
  const [showRejected, setShowRejected] = useState(false);
  const { data, isLoading, error } = useComparison(projectId, item.id, showRejected);
  // External members fire no decisions query (ADR 0021 M11).
  const { data: decisions } = useDecisions(projectId, item.id, isInternal);
  const create = useCreateDecision(projectId);
  const approve = useApproveDecision(projectId);
  const revoke = useRevokeDecision(projectId);
  const [counting, setCounting] = useState<ComparisonOption | null>(null);
  const { error: chooseError, submit } = useSubmit("Could not save the choice.");
  const busy = create.isPending || approve.isPending || revoke.isPending;

  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the alternatives.")} />
    );
  if (isLoading || !data) return <LoadingState label="Loading alternatives…" />;

  const options = data.options;
  const rejected = item.option_counts?.rejected ?? 0;
  const decisionFor = (option: ComparisonOption, state: Decision["state"]) =>
    decisions?.results.find(
      (decision) => decision.option === option.id && decision.state === state,
    );

  function choose(option: ComparisonOption) {
    // Two lamps of one kind and three of another: ask how many.
    if (item.allow_multiple_selections) return setCounting(option);
    void submit(async () => {
      const proposal =
        decisionFor(option, "proposed") ??
        (await create.mutateAsync({
          requirementId: item.id,
          body: { option: option.id, quantity: plainQuantity(item.quantity), note: "" },
        }));
      if (canApprove) await approve.mutateAsync(proposal.id);
      showToast({
        message: canApprove
          ? `${option.name} is chosen.`
          : `${option.name} is proposed. Someone who may decide sees it here.`,
      });
    });
  }

  const action = (option: ComparisonOption) => {
    if (option.status === "approved") {
      const decision = decisionFor(option, "approved");
      return (
        <div className="flex items-center gap-2">
          <span className="flex min-h-11 flex-1 items-center justify-center gap-2 rounded-field bg-sage-tint font-semibold text-sage">
            <Check aria-hidden="true" className="h-5 w-5" strokeWidth={2.5} />
            Chosen
          </span>
          {decision && canApprove ? (
            <Button
              variant="ghost"
              disabled={busy}
              aria-label={`Undo the choice of ${option.name}`}
              onClick={() =>
                void submit(async () => {
                  await revoke.mutateAsync({ id: decision.id, body: { reason: "" } });
                })
              }
            >
              Undo
            </Button>
          ) : null}
        </div>
      );
    }
    if (option.status === "rejected") return null;
    if (!canPropose || (!canApprove && decisionFor(option, "proposed"))) return null;
    return (
      <Button
        variant="secondary"
        className="w-full"
        disabled={busy}
        aria-label={`${canApprove ? "Choose" : "Propose"} this one: ${option.name}`}
        onClick={() => choose(option)}
      >
        {canApprove ? "Choose this one" : "Propose this one"}
      </Button>
    );
  };

  return (
    <section aria-labelledby="alternatives-heading" className="space-y-4">
      <div className="flex min-h-11 flex-wrap items-center justify-between gap-2">
        <h2 id="alternatives-heading" className="text-section-title font-[620] text-ink">
          Alternatives{" "}
          <span className="numeric font-normal text-slate">{options.length}</span>
        </h2>
        {options.length > 1 ? (
          <Link
            className="inline-flex min-h-11 items-center text-secondary font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
            href={`/projects/${projectId}/requirements/${item.id}/compare`}
          >
            Compare
          </Link>
        ) : null}
      </div>
      {chooseError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {chooseError}
        </p>
      ) : null}
      {options.length === 0 ? (
        <p className="text-body text-slate">
          {canWrite
            ? "Nothing to compare yet. Add what you find, with a photo or a price."
            : "No alternatives to show yet."}
        </p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {options.map((option) => (
            <li key={option.id}>
              <Card className="flex h-full flex-col overflow-hidden p-0">
                <ItemPicture
                  projectId={projectId}
                  assetId={option.cover_asset_id}
                  kind={kind}
                  swatch={swatch}
                  badge={!option.cover_asset_id}
                  variant="display"
                  className="aspect-[4/3] w-full rounded-none"
                />
                <div className="flex flex-1 flex-col gap-3 p-4">
                  <div className="flex-1 space-y-1">
                    <h3>
                      <Link
                        href={`/projects/${projectId}/options/${option.id}`}
                        className="break-words text-row-title font-semibold text-ink underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
                      >
                        {option.name}
                      </Link>
                    </h3>
                    <p className="break-words text-secondary text-slate">
                      {option.supplier
                        ? [option.supplier.name, option.branch?.name]
                            .filter(Boolean)
                            .join(", ")
                        : "No store yet"}
                    </p>
                    <Price
                      option={option}
                      currency={data.project_currency}
                      unit={item.unit}
                    />
                    {option.status === "shortlisted" || option.status === "rejected" ? (
                      <StatusChip kind="option" status={option.status} />
                    ) : null}
                  </div>
                  {action(option)}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
      {canWrite ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            className="min-h-12 w-full sm:w-auto"
            onClick={() => openAdd({ roomId: item.room ?? undefined, itemId: item.id })}
          >
            <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
            Add alternative
          </Button>
          {rejected > 0 ? (
            <Button variant="ghost" onClick={() => setShowRejected(!showRejected)}>
              {showRejected ? "Hide rejected" : `Show ${rejected} rejected`}
            </Button>
          ) : null}
        </div>
      ) : null}
      <Sheet
        open={counting !== null}
        onOpenChange={(open) => !open && setCounting(null)}
        title={counting?.name ?? "Choose"}
        description={
          canApprove
            ? "It is added to what is chosen for this item."
            : "Someone who may decide sees your proposal."
        }
      >
        {counting ? (
          <ChooseForm
            projectId={projectId}
            requirementId={item.id}
            choice={{ id: counting.id, name: counting.name }}
            quantity={item.quantity}
            canApprove={canApprove}
            onDone={() => setCounting(null)}
          />
        ) : null}
      </Sheet>
    </section>
  );
}
