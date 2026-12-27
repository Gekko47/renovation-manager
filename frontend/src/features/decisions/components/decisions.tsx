"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { useOptions } from "@/features/products";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { formatDay } from "@/lib/dates";
import { plainQuantity } from "@/lib/quantity";

import { apiErrorMessage, type Decision } from "../api";
import {
  useApproveDecision,
  useCreateDecision,
  useDecisions,
  useDeclineDecision,
  useRevokeDecision,
} from "../hooks";
import { proposeDecisionSchema, type ProposeDecisionValues } from "../schemas";

const STATES: Record<
  Decision["state"],
  { label: string; tone: "neutral" | "rust" | "sage" }
> = {
  proposed: { label: "Proposed", tone: "rust" },
  approved: { label: "Chosen", tone: "sage" },
  declined: { label: "Declined", tone: "neutral" },
  superseded: { label: "Replaced", tone: "neutral" },
  revoked: { label: "Undone", tone: "neutral" },
};

export interface Choice {
  id: string;
  name: string;
}

/** How many of an alternative to buy, where an item may have several. */
export function ChooseForm({
  projectId,
  requirementId,
  choice,
  quantity,
  canApprove,
  onDone,
}: {
  projectId: string;
  requirementId: string;
  choice: Choice;
  quantity: string;
  canApprove: boolean;
  onDone: () => void;
}) {
  const create = useCreateDecision(projectId);
  const approve = useApproveDecision(projectId);
  const { error, submit } = useSubmit("Could not save the choice.");
  // The proposal can be saved while approving fails; a retry only approves.
  const [proposed, setProposed] = useState<{ values: string; id: string } | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ProposeDecisionValues>({
    resolver: zodResolver(proposeDecisionSchema),
    defaultValues: {
      option: choice.id,
      quantity: plainQuantity(quantity),
      note: "",
    },
  });

  const save = (values: ProposeDecisionValues) =>
    submit(async () => {
      const text = JSON.stringify(values);
      let id = proposed?.values === text ? proposed.id : null;
      if (!id) {
        const decision = await create.mutateAsync({
          requirementId,
          body: {
            option: values.option,
            quantity: values.quantity.trim(),
            note: values.note?.trim() || "",
          },
        });
        id = decision.id;
        setProposed({ values: text, id });
      }
      if (canApprove) await approve.mutateAsync(id);
      onDone();
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="decision-quantity" label="Quantity" error={errors.quantity?.message}>
        <Input inputMode="decimal" {...register("quantity")} />
      </Field>
      <Field id="decision-note" label="Note (optional)" error={errors.note?.message}>
        <Textarea rows={2} {...register("note")} />
      </Field>
      <FormFooter
        error={error}
        label={canApprove ? "Choose this one" : "Propose this one"}
        pending={isSubmitting}
      />
    </form>
  );
}

/** Declining a proposal or undoing an approval, with an optional reason. */
function ReasonForm({
  label,
  onSave,
}: {
  label: string;
  onSave: (reason: string) => Promise<unknown>;
}) {
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const { error, submit } = useSubmit("Could not save this.");
  return (
    <form
      className="space-y-4"
      onSubmit={async (event) => {
        event.preventDefault();
        setPending(true);
        await submit(async () => {
          await onSave(reason.trim());
        });
        setPending(false);
      }}
    >
      <Field id="decision-reason" label="Reason (optional)">
        <Input
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
      <FormFooter error={error} label={label} pending={pending} />
    </form>
  );
}

type DecisionDialog = { kind: "approve" | "decline" | "revoke"; decision: Decision };

/** Who chose what and when, with the steps to accept or undo it. */
export function DecisionSection({
  projectId,
  requirementId,
}: {
  projectId: string;
  requirementId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canPropose = hasCapability(membership, "decisions.propose");
  const canApprove = hasCapability(membership, "decisions.approve");

  // External members fire NO decisions query (ADR 0021 M11).
  const { data, error } = useDecisions(projectId, requirementId, canView);
  const { data: optionsData } = useOptions(
    projectId,
    { requirement: requirementId, include_rejected: true, limit: 200 },
    canView,
  );
  const approve = useApproveDecision(projectId);
  const decline = useDeclineDecision(projectId);
  const revoke = useRevokeDecision(projectId);
  const [dialog, setDialog] = useState<DecisionDialog | null>(null);
  const close = () => setDialog(null);
  const { error: approveError, submit: submitApprove } = useSubmit(
    "Could not save the choice.",
  );

  if (!canView) return null;
  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the decisions.")} />
    );

  const decisions = data?.results ?? [];
  const options = optionsData?.results ?? [];
  const nameOf = (id: string) =>
    options.find((option) => option.id === id)?.name ?? "A removed alternative";
  const active = decisions.filter(
    (decision) => decision.state === "approved" || decision.state === "proposed",
  );
  const earlier = decisions.filter((decision) => !active.includes(decision));
  const approved = active.find((decision) => decision.state === "approved");
  if (decisions.length === 0) return null;
  const replaces = (decision?: Decision) =>
    approved?.is_exclusive && approved.id !== decision?.id
      ? nameOf(approved.option)
      : undefined;

  return (
    <section aria-labelledby="decisions-heading" className="space-y-3">
      <h2 id="decisions-heading" className="text-section-title font-[620] text-ink">
        Decisions
      </h2>
      {active.length > 0 ? (
        <RowGroup>
          {active.map((decision) => {
            const state = STATES[decision.state];
            const isProposal = decision.state === "proposed";
            return (
              <ListRow
                key={decision.id}
                className="items-start"
                title={
                  <Link
                    href={`/projects/${projectId}/options/${decision.option}`}
                    className="break-words underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
                  >
                    {nameOf(decision.option)}
                  </Link>
                }
                trailing={
                  !isProposal && canApprove ? (
                    <Menu>
                      <MenuTrigger asChild>
                        <Button variant="ghost" iconOnly aria-label="Decision options">
                          <MoreHorizontal
                            aria-hidden="true"
                            className="h-5 w-5"
                            strokeWidth={1.75}
                          />
                        </Button>
                      </MenuTrigger>
                      <MenuContent align="end">
                        <MenuItem
                          onSelect={() => setDialog({ kind: "revoke", decision })}
                        >
                          Undo choice
                        </MenuItem>
                      </MenuContent>
                    </Menu>
                  ) : undefined
                }
              >
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
                  <Badge variant={state.tone}>{state.label}</Badge>
                  <span>Quantity {plainQuantity(decision.quantity ?? "1")}</span>
                  <span>{formatDay(decision.decided_at ?? decision.proposed_at)}</span>
                </div>
                {decision.note ? (
                  <p className="mt-1 whitespace-pre-line text-secondary text-ink">
                    {decision.note}
                  </p>
                ) : null}
                {isProposal && (canApprove || canPropose) ? (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {canApprove ? (
                      <Button onClick={() => setDialog({ kind: "approve", decision })}>
                        Choose this one
                      </Button>
                    ) : null}
                    {canPropose ? (
                      <Button
                        variant="ghost"
                        onClick={() => setDialog({ kind: "decline", decision })}
                      >
                        Decline
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </ListRow>
            );
          })}
        </RowGroup>
      ) : null}
      {earlier.length > 0 ? (
        <details>
          <summary className="inline-flex min-h-11 cursor-pointer items-center text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
            Earlier decisions ({earlier.length})
          </summary>
          <ul className="space-y-3 text-secondary">
            {earlier.map((decision) => (
              <li key={decision.id}>
                <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-ink">
                  <span className="break-words">{nameOf(decision.option)}</span>
                  <Badge>{STATES[decision.state].label}</Badge>
                  <span className="text-slate">
                    {formatDay(decision.decided_at ?? decision.proposed_at)}
                  </span>
                </p>
                {decision.reason ? <p className="text-slate">{decision.reason}</p> : null}
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <Sheet
        open={dialog?.kind === "approve"}
        onOpenChange={(open) => !open && close()}
        title="Choose this one?"
        description={
          dialog?.kind === "approve"
            ? replaces(dialog.decision)
              ? `${nameOf(dialog.decision.option)} replaces ${replaces(dialog.decision)}, which goes back to the alternatives.`
              : `${nameOf(dialog.decision.option)} becomes the choice for this item.`
            : undefined
        }
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (dialog?.kind !== "approve") return;
            const { decision } = dialog;
            void submitApprove(async () => {
              await approve.mutateAsync(decision.id);
              close();
            });
          }}
        >
          <FormFooter
            error={approveError}
            label="Choose this one"
            pending={approve.isPending}
          />
        </form>
      </Sheet>
      <Sheet
        open={dialog?.kind === "decline"}
        onOpenChange={(open) => !open && close()}
        title="Decline this proposal?"
        description="It stays on the list of alternatives."
      >
        <ReasonForm
          label="Decline proposal"
          onSave={async (reason) => {
            if (dialog?.kind !== "decline") return;
            await decline.mutateAsync({ id: dialog.decision.id, body: { reason } });
            close();
          }}
        />
      </Sheet>
      <Sheet
        open={dialog?.kind === "revoke"}
        onOpenChange={(open) => !open && close()}
        title="Undo this choice?"
        description="It goes back to the alternatives and the item is open again."
      >
        <ReasonForm
          label="Undo choice"
          onSave={async (reason) => {
            if (dialog?.kind !== "revoke") return;
            await revoke.mutateAsync({ id: dialog.decision.id, body: { reason } });
            close();
          }}
        />
      </Sheet>
    </section>
  );
}
