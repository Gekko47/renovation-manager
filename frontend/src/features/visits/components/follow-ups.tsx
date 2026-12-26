"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Sheet } from "@/components/ui/sheet";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { daysFromToday, formatDate } from "@/lib/dates";

import { apiErrorMessage, type VisitAction } from "../api";
import {
  useCompleteVisitAction,
  useCreateVisitAction,
  useUpdateVisitAction,
  useVisitActions,
} from "../hooks";
import { visitActionSchema, type VisitActionValues } from "../schemas";

function FollowUpForm({
  projectId,
  visitId,
  action,
  onSaved,
}: {
  projectId: string;
  visitId: string;
  action?: VisitAction;
  onSaved: () => void;
}) {
  const create = useCreateVisitAction(projectId);
  const update = useUpdateVisitAction(projectId);
  const { error, submit } = useSubmit("Could not save the follow-up.");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<VisitActionValues>({
    resolver: zodResolver(visitActionSchema),
    defaultValues: {
      description: action?.description ?? "",
      due_on: action?.due_on ?? daysFromToday(7),
    },
  });
  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={handleSubmit((values) =>
        submit(async () => {
          const body = { description: values.description.trim(), due_on: values.due_on };
          if (action) await update.mutateAsync({ visitId, id: action.id, body });
          else await create.mutateAsync({ visitId, body });
          onSaved();
        }),
      )}
    >
      <Field
        id="follow-up-description"
        label="What needs doing?"
        error={errors.description?.message}
      >
        <Textarea rows={2} {...register("description")} />
      </Field>
      <Field id="follow-up-due" label="Due on" error={errors.due_on?.message}>
        <Input type="date" {...register("due_on")} />
      </Field>
      <FormFooter error={error} label="Save follow-up" pending={isSubmitting} />
    </form>
  );
}

export function FollowUps({
  projectId,
  visitId,
  canWrite,
}: {
  projectId: string;
  visitId: string;
  /** False for viewers and archived visits. */
  canWrite: boolean;
}) {
  const { data, isLoading, error } = useVisitActions(projectId, visitId);
  const complete = useCompleteVisitAction(projectId);
  const { error: completeError, submit } = useSubmit("Could not mark this as done.");
  const [editing, setEditing] = useState<VisitAction | "new" | null>(null);
  const actions = data?.results ?? [];
  if (!canWrite && !isLoading && !error && actions.length === 0) return null;
  return (
    <section aria-labelledby="follow-ups-title" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="follow-ups-title" className="text-section-title font-[620] text-ink">
          Follow-ups
        </h2>
        {canWrite ? (
          <Button variant="secondary" size="compact" onClick={() => setEditing("new")}>
            Add follow-up
          </Button>
        ) : null}
      </div>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the follow-ups.")} />
      ) : isLoading ? (
        <LoadingState label="Loading follow-ups…" rows={1} />
      ) : actions.length === 0 ? (
        <p className="text-secondary text-slate">
          Nothing to follow up, such as a quote or a sample.
        </p>
      ) : (
        <RowGroup>
          {actions.map((action) => (
            <ListRow
              key={action.id}
              className="flex-wrap"
              title={<span className="break-words">{action.description}</span>}
              subtitle={
                action.completed_at
                  ? `Done ${formatDate(action.completed_at.slice(0, 10))}`
                  : `Due ${formatDate(action.due_on)}`
              }
              trailing={
                canWrite && !action.completed_at ? (
                  <>
                    <Button
                      variant="ghost"
                      size="compact"
                      aria-label={`Edit follow-up: ${action.description}`}
                      onClick={() => setEditing(action)}
                    >
                      Edit
                    </Button>
                    <Button
                      variant="secondary"
                      size="compact"
                      disabled={complete.isPending}
                      aria-label={`Mark as done: ${action.description}`}
                      onClick={() =>
                        void submit(async () => {
                          await complete.mutateAsync({ visitId, id: action.id });
                        })
                      }
                    >
                      Done
                    </Button>
                  </>
                ) : undefined
              }
            />
          ))}
        </RowGroup>
      )}
      {completeError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {completeError}
        </p>
      ) : null}
      <Sheet
        open={editing !== null}
        onOpenChange={(open) => {
          if (!open) setEditing(null);
        }}
        title={editing === "new" ? "Add follow-up" : "Edit follow-up"}
      >
        {editing ? (
          <FollowUpForm
            projectId={projectId}
            visitId={visitId}
            action={editing === "new" ? undefined : editing}
            onSaved={() => setEditing(null)}
          />
        ) : null}
      </Sheet>
    </section>
  );
}
