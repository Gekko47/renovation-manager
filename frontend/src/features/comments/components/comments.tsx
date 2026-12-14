"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";

import { apiErrorMessage } from "../api";
import { useComments, useCreateComment } from "../hooks";
import { commentSchema, type CommentValues } from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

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
  const canPost = canInternal || canShared;

  const params = requirementId ? { requirement: requirementId } : { option: optionId ?? "" };
  const { data, isLoading, error } = useComments(projectId, params, Boolean(requirementId || optionId));
  const createComment = useCreateComment(projectId);
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<CommentValues>({
    resolver: zodResolver(commentSchema),
    defaultValues: { body: "", visibility: canInternal ? "internal" : "shared" },
  });

  async function onSubmit(values: CommentValues) {
    setFormError(null);
    try {
      await createComment.mutateAsync({
        requirement: requirementId ?? null,
        option: optionId ?? null,
        body: values.body.trim(),
        visibility: values.visibility,
      });
      reset({ body: "", visibility: values.visibility });
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not post the comment."));
    }
  }

  return (
    <section aria-labelledby="comments-heading" className="space-y-3">
      <h3 id="comments-heading" className="font-semibold">
        Comments
      </h3>
      {isLoading ? (
        <LoadingState label="Loading comments…" />
      ) : error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load comments.")} />
      ) : (data?.results ?? []).length === 0 ? (
        <EmptyState message="No comments yet." />
      ) : (
        <ul className="space-y-2">
          {(data?.results ?? []).map((comment) => (
            <li key={comment.id}>
              <Card>
                <p className="text-sm whitespace-pre-wrap">{comment.body}</p>
                <p className="mt-1 text-xs text-neutral-500">
                  {comment.visibility === "shared" ? "Shared" : "Internal"} · {comment.created_at}
                </p>
              </Card>
            </li>
          ))}
        </ul>
      )}

      {canPost ? (
        <form className="space-y-3" noValidate onSubmit={handleSubmit(onSubmit)}>
          <div className="space-y-1">
            <Label htmlFor="comment-body">Add a comment</Label>
            <textarea id="comment-body" className={textareaClass} rows={3} {...register("body")} />
            {errors.body ? <p className="text-sm text-red-700">{errors.body.message}</p> : null}
          </div>
          <div className="space-y-1">
            <Label htmlFor="comment-visibility">Visibility</Label>
            <select id="comment-visibility" className={selectClass} {...register("visibility")}>
              {canInternal ? <option value="internal">Internal (project team only)</option> : null}
              {canShared ? <option value="shared">Shared (visible to builder/viewer)</option> : null}
            </select>
            {errors.visibility ? (
              <p className="text-sm text-red-700">{errors.visibility.message}</p>
            ) : null}
          </div>
          {formError ? (
            <p role="alert" className="text-sm text-red-700">
              {formError}
            </p>
          ) : null}
          <Button type="submit" disabled={isSubmitting}>
            Post comment
          </Button>
        </form>
      ) : null}
    </section>
  );
}
