"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createComment,
  listComments,
  type CommentCreateBody,
  type CommentListParams,
} from "./api";

export const commentKeys = {
  comments: (id: string, params: CommentListParams) => ["projects", id, "comments", params] as const,
};

export function useComments(projectId: string, params: CommentListParams = {}, enabled = true) {
  return useQuery({
    queryKey: commentKeys.comments(projectId, params),
    queryFn: () => listComments(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useCreateComment(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: CommentCreateBody) => createComment(projectId, body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "comments"] });
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "requirements"] });
    },
  });
}
