"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Badge } from "@/components/ui/badge";
import { ChipGroup } from "@/components/ui/chip-group";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { ErrorState, LoadingState } from "@/components/ui/states";
import { Textarea } from "@/components/ui/textarea";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";

import { apiErrorMessage } from "../api";
import { useComments, useCreateComment } from "../hooks";
import { commentSchema, type CommentValues } from "../schemas";

type CommentTarget = { requirement: string | null; option: string | null };

/**
 * Rendered only once the member's rights are known: the default audience comes
 * from them, and must not fall back to "shared" for someone who writes internally.
 */
function CommentForm({
  projectId,
  target,
  canInternal,
  canShared,
}: {
  projectId: string;
  target: CommentTarget;
  canInternal: boolean;
  canShared: boolean;
}) {
  const createComment = useCreateComment(projectId);
  const { error, submit } = useSubmit("Could not post the comment.");
  const {
    register,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<CommentValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { body: "", visibility: canInternal ? "internal" : "shared" },
  });
  // eslint-disable-next-line react-hooks/incompatible-library -- react-hook-form
  const visibility = watch("visibility");

  const save = (values: CommentValues) =>
    submit(async () => {
      await createComment.mutateAsync({
        ...target,
        body: values.body.trim(),
        visibility: values.visibility,
      });
      reset({ body: "", visibility: values.visibility });
    });

  return (
    <form className="space-y-4" noValidate onSubmit={handleSubmit(save)}>
      <Field id="comment-body" label="Add a comment" error={errors.body?.message}>
        <Textarea rows={3} {...register("body")} />
      </Field>
      {canInternal && canShared ? (
        <ChipGroup
          label="Who can see it"
          options={[
            { value: "internal", label: "Only us" },
            { value: "shared", label: "Builders and viewers too" },
          ]}
          value={visibility}
          onChange={(value) =>
            setValue("visibility", value as CommentValues["visibility"])
          }
        />
      ) : null}
      <FormFooter error={error} label="Post comment" pending={isSubmitting} />
    </form>
  );
}

/** Comments on one item or one product. */
export function CommentThread({
  projectId,
  requirementId,
  optionId,
}: {
  projectId: string;
  requirementId?: string;
  optionId?: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canInternal = hasCapability(membership, "internal.view");
  const canShared = hasCapability(membership, "comments.write_shared");

  const target = requirementId
    ? { requirement: requirementId }
    : { option: optionId ?? "" };
  const { data, isLoading, error } = useComments(
    projectId,
    target,
    Boolean(requirementId || optionId),
  );
  const comments = data?.results ?? [];

  return (
    <Disclosure title="Comments" count={data?.count}>
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the comments.")} />
      ) : isLoading ? (
        <LoadingState label="Loading comments…" rows={1} />
      ) : comments.length === 0 ? (
        <p className="text-secondary text-slate">No comments yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {comments.map((comment) => (
            <li key={comment.id} className="space-y-1 py-3 first:pt-0">
              <p className="whitespace-pre-wrap break-words text-body text-ink">
                {comment.body}
              </p>
              <p className="flex flex-wrap items-center gap-2 text-caption text-slate">
                <time dateTime={comment.created_at}>
                  {new Date(comment.created_at).toLocaleString("en-GB", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
                </time>
                {/* Members who only see shared comments need no label for it. */}
                {canInternal && comment.visibility === "shared" ? (
                  <Badge variant="blueprint">Shared</Badge>
                ) : null}
              </p>
            </li>
          ))}
        </ul>
      )}
      {canInternal || canShared ? (
        <CommentForm
          projectId={projectId}
          target={{ requirement: requirementId ?? null, option: optionId ?? null }}
          canInternal={canInternal}
          canShared={canShared}
        />
      ) : null}
    </Disclosure>
  );
}
