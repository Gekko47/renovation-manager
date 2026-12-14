"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useOptions } from "@/features/products";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDecimalString } from "@/lib/money";

import { apiErrorMessage, type Decision } from "../api";
import {
  useApproveDecision,
  useCreateDecision,
  useDecisions,
  useDeclineDecision,
  useRevokeDecision,
} from "../hooks";
import { proposeDecisionSchema, type ProposeDecisionValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

type PendingAction = { kind: "approve" | "decline" | "revoke"; decision: Decision } | null;

export function DecisionSection({
  projectId,
  requirementId,
  defaultQuantity,
}: {
  projectId: string;
  requirementId: string;
  defaultQuantity?: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "internal.view");
  const canPropose = hasCapability(membership, "decisions.propose");
  const canApprove = hasCapability(membership, "decisions.approve");

  // External members fire NO decisions query (ADR 0021 M11).
  const { data, isLoading, error } = useDecisions(projectId, requirementId, canView);
  const { data: optionsData } = useOptions(
    projectId,
    { requirement: requirementId, limit: 200 },
    canView,
  );
  const createDecision = useCreateDecision(projectId);
  const approveDecision = useApproveDecision(projectId);
  const declineDecision = useDeclineDecision(projectId);
  const revokeDecision = useRevokeDecision(projectId);
  const [pending, setPending] = useState<PendingAction>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ProposeDecisionValues>({
    resolver: zodResolver(proposeDecisionSchema),
    defaultValues: { option: "", quantity: defaultQuantity ?? "1", note: "" },
  });

  if (!canView) return null;
  if (isLoading) return <LoadingState label="Loading decisions…" />;
  if (error) return <ErrorState message={apiErrorMessage(error, "Could not load decisions.")} />;

  const decisions = data?.results ?? [];
  const options = optionsData?.results ?? [];
  const optionName = (id: string) => options.find((o) => o.id === id)?.name ?? id;
  const currentApproved = decisions.find((d) => d.state === "approved");

  async function onPropose(values: ProposeDecisionValues) {
    setFormError(null);
    try {
      await createDecision.mutateAsync({
        requirementId,
        body: {
          option: values.option,
          quantity: values.quantity.trim(),
          note: values.note?.trim() || "",
        },
      });
      reset({ option: "", quantity: defaultQuantity ?? "1", note: "" });
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not propose this decision."));
    }
  }

  async function runPending() {
    if (!pending) return;
    setActionError(null);
    const reason = (reasons[pending.decision.id] ?? "").trim();
    try {
      if (pending.kind === "approve") {
        await approveDecision.mutateAsync(pending.decision.id);
      } else if (pending.kind === "decline") {
        await declineDecision.mutateAsync({ id: pending.decision.id, body: { reason } });
      } else {
        await revokeDecision.mutateAsync({ id: pending.decision.id, body: { reason } });
      }
      setPending(null);
    } catch (err) {
      setPending(null);
      setActionError(apiErrorMessage(err, "Could not complete this decision action."));
    }
  }

  const pendingDescription = !pending
    ? ""
    : pending.kind === "approve"
      ? currentApproved && currentApproved.id !== pending.decision.id
        ? `Approving this decision will supersede the currently approved decision (${optionName(currentApproved.option)}) and mark its option shortlisted again. This option will become the approved selection.`
        : "This option will become the approved selection for this requirement."
      : pending.kind === "decline"
        ? "This proposal will be declined. The option itself is unchanged."
        : "This approval will be revoked. The option returns to shortlisted and the requirement returns to awaiting a decision (unless another approved selection remains).";

  return (
    <section aria-labelledby="decisions-heading" className="space-y-3">
      <h3 id="decisions-heading" className="font-semibold">
        Decisions
      </h3>
      {actionError ? (
        <p role="alert" className="text-sm text-red-700">
          {actionError}
        </p>
      ) : null}
      {decisions.length === 0 ? (
        <EmptyState message="No decisions yet. Propose an option below." />
      ) : (
        <ul className="space-y-3">
          {decisions.map((decision) => (
            <li key={decision.id}>
              <Card>
                <p className="font-medium">
                  {optionName(decision.option)}{" "}
                  <span className="text-sm text-neutral-600">
                    · {String(decision.state).replaceAll("_", " ")} ·{" "}
                    {formatDecimalString(decision.quantity, 3)}
                  </span>
                </p>
                {decision.note ? <p className="mt-1 text-sm">{decision.note}</p> : null}
                {decision.reason ? (
                  <p className="mt-1 text-sm text-neutral-600">Reason: {decision.reason}</p>
                ) : null}
                <p className="mt-1 text-sm text-neutral-500">
                  Proposed {decision.proposed_at}
                  {decision.decided_at ? ` · Decided ${decision.decided_at}` : ""}
                  {decision.supersedes ? " · Supersedes an earlier approved decision" : ""}
                </p>
                {(decision.state === "proposed" || decision.state === "approved") &&
                (canApprove || canPropose) ? (
                  <div className="mt-3 space-y-2">
                    <div className="space-y-1">
                      <Label htmlFor={`decision-reason-${decision.id}`}>
                        Reason (optional, for decline/revoke)
                      </Label>
                      <Input
                        id={`decision-reason-${decision.id}`}
                        maxLength={500}
                        value={reasons[decision.id] ?? ""}
                        onChange={(e) =>
                          setReasons((prev) => ({ ...prev, [decision.id]: e.target.value }))
                        }
                      />
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {decision.state === "proposed" && canApprove ? (
                        <Button
                          variant="outline"
                          onClick={() => setPending({ kind: "approve", decision })}
                        >
                          Approve
                        </Button>
                      ) : null}
                      {decision.state === "proposed" && canPropose ? (
                        <Button
                          variant="outline"
                          onClick={() => setPending({ kind: "decline", decision })}
                        >
                          Decline
                        </Button>
                      ) : null}
                      {decision.state === "approved" && canApprove ? (
                        <Button
                          variant="outline"
                          onClick={() => setPending({ kind: "revoke", decision })}
                        >
                          Revoke
                        </Button>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {canPropose ? (
        <Card>
          <h4 className="font-medium">Propose a decision</h4>
          <form className="mt-3 space-y-3" noValidate onSubmit={handleSubmit(onPropose)}>
            <div className="space-y-1">
              <Label htmlFor="decision-option">Option</Label>
              <select id="decision-option" className={selectClass} {...register("option")}>
                <option value="">Choose an option</option>
                {options.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({String(o.status).replaceAll("_", " ")})
                  </option>
                ))}
              </select>
              {errors.option ? <p className="text-sm text-red-700">{errors.option.message}</p> : null}
            </div>
            <div className="space-y-1">
              <Label htmlFor="decision-quantity">Quantity</Label>
              <Input id="decision-quantity" inputMode="decimal" {...register("quantity")} />
              {errors.quantity ? (
                <p className="text-sm text-red-700">{errors.quantity.message}</p>
              ) : null}
            </div>
            <div className="space-y-1">
              <Label htmlFor="decision-note">Note (optional)</Label>
              <textarea id="decision-note" className={textareaClass} rows={2} {...register("note")} />
              {errors.note ? <p className="text-sm text-red-700">{errors.note.message}</p> : null}
            </div>
            {formError ? (
              <p role="alert" className="text-sm text-red-700">
                {formError}
              </p>
            ) : null}
            <Button type="submit" disabled={isSubmitting || options.length === 0}>
              Propose decision
            </Button>
          </form>
        </Card>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title={
          pending?.kind === "approve"
            ? "Approve this decision?"
            : pending?.kind === "decline"
              ? "Decline this proposal?"
              : "Revoke this approval?"
        }
        description={pendingDescription}
        confirmLabel={
          pending?.kind === "approve"
            ? "Approve decision"
            : pending?.kind === "decline"
              ? "Decline proposal"
              : "Revoke approval"
        }
        pending={approveDecision.isPending || declineDecision.isPending || revokeDecision.isPending}
        onCancel={() => setPending(null)}
        onConfirm={() => void runPending()}
      />
    </section>
  );
}
