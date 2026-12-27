"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  archiveOffer,
  archiveOption,
  changeOptionStatus,
  completeOption,
  createOffer,
  createOfferPrice,
  createOption,
  getComparison,
  getOffer,
  getOption,
  listOfferPrices,
  listOffers,
  listOptions,
  restoreOffer,
  restoreOption,
  setPreferredOffer,
  updateOffer,
  updateOption,
  type CompleteOptionBody,
  type OfferCreateBody,
  type OfferListParams,
  type NewOfferPrice,
  type OptionCreateBody,
  type OptionListParams,
  type OptionStatusTransition,
  type PatchedOffer,
  type PatchedProductOption,
} from "./api";

export const productKeys = {
  options: (id: string, params: OptionListParams) => ["projects", id, "options", params] as const,
  option: (id: string, optionId: string) => ["projects", id, "options", optionId] as const,
  offers: (id: string, optionId: string, params: OfferListParams) =>
    ["projects", id, "options", optionId, "offers", params] as const,
  offer: (id: string, optionId: string, offerId: string) =>
    ["projects", id, "options", optionId, "offers", offerId] as const,
  prices: (id: string, optionId: string, offerId: string) =>
    ["projects", id, "options", optionId, "offers", offerId, "prices"] as const,
  comparison: (id: string, reqId: string, includeRejected: boolean) =>
    ["projects", id, "requirements", reqId, "comparison", includeRejected] as const,
};

export function useOptions(projectId: string, params: OptionListParams = {}, enabled = true) {
  return useQuery({
    queryKey: productKeys.options(projectId, params),
    queryFn: () => listOptions(projectId, params),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useOption(projectId: string, optionId: string, enabled = true) {
  return useQuery({
    queryKey: productKeys.option(projectId, optionId),
    queryFn: () => getOption(projectId, optionId),
    enabled: Boolean(projectId && optionId) && enabled,
  });
}

export function useOffers(projectId: string, optionId: string, params: OfferListParams = {}, enabled = true) {
  return useQuery({
    queryKey: productKeys.offers(projectId, optionId, params),
    queryFn: () => listOffers(projectId, optionId, params),
    enabled: Boolean(projectId && optionId) && enabled,
  });
}

export function useOffer(projectId: string, optionId: string, offerId: string, enabled = true) {
  return useQuery({
    queryKey: productKeys.offer(projectId, optionId, offerId),
    queryFn: () => getOffer(projectId, optionId, offerId),
    enabled: Boolean(projectId && optionId && offerId) && enabled,
  });
}

/** Price history requires `prices.view`; callers pass `enabled=false` without
 * that capability so no price request is ever fired for external members. */
export function useOfferPrices(projectId: string, optionId: string, offerId: string, enabled = true) {
  return useQuery({
    queryKey: productKeys.prices(projectId, optionId, offerId),
    queryFn: () => listOfferPrices(projectId, optionId, offerId),
    enabled: Boolean(projectId && optionId && offerId) && enabled,
  });
}

export function useComparison(projectId: string, requirementId: string, includeRejected = false, enabled = true) {
  return useQuery({
    queryKey: productKeys.comparison(projectId, requirementId, includeRejected),
    queryFn: () => getComparison(projectId, requirementId, includeRejected),
    enabled: Boolean(projectId && requirementId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    // Broad project invalidation: option writes also change requirement
    // option_counts and comparison payloads (requirements hooks precedent).
    // Cancel first: invalidation alone reuses an in-flight *first* load, which
    // can predate the write and leave the list stale.
    const filter = { queryKey: ["projects", projectId] };
    void queryClient.cancelQueries(filter).then(() => queryClient.invalidateQueries(filter));
  };
}

export function useCreateOption(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: OptionCreateBody) => createOption(projectId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateOption(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body, version }: { id: string; body: PatchedProductOption; version?: string }) =>
      updateOption(projectId, id, body, version),
    onSuccess: invalidate,
  });
}
export function useCompleteOption(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: CompleteOptionBody }) => completeOption(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useChangeOptionStatus(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: OptionStatusTransition }) => changeOptionStatus(projectId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveOption(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => archiveOption(projectId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreOption(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => restoreOption(projectId, id),
    onSuccess: invalidate,
  });
}
export function useSetPreferredOffer(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, offer }: { id: string; offer: string }) => setPreferredOffer(projectId, id, { offer }),
    onSuccess: invalidate,
  });
}
export function useCreateOffer(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ optionId, body }: { optionId: string; body: OfferCreateBody }) =>
      createOffer(projectId, optionId, body),
    onSuccess: invalidate,
  });
}
export function useUpdateOffer(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ optionId, id, body }: { optionId: string; id: string; body: PatchedOffer }) =>
      updateOffer(projectId, optionId, id, body),
    onSuccess: invalidate,
  });
}
export function useArchiveOffer(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ optionId, id }: { optionId: string; id: string }) => archiveOffer(projectId, optionId, id),
    onSuccess: invalidate,
  });
}
export function useRestoreOffer(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ optionId, id }: { optionId: string; id: string }) => restoreOffer(projectId, optionId, id),
    onSuccess: invalidate,
  });
}
export function useCreateOfferPrice(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ optionId, offerId, body }: { optionId: string; offerId: string; body: NewOfferPrice }) =>
      createOfferPrice(projectId, optionId, offerId, body),
    onSuccess: invalidate,
  });
}
