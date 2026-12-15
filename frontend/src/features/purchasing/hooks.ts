"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  addOrderLine,
  cancelDelivery,
  cancelOrder,
  createDelivery,
  createOrder,
  getOrder,
  listApprovedItems,
  listDeliveries,
  listOrders,
  placeOrder,
  receiveDelivery,
  removeOrderLine,
  updateOrder,
  updateOrderLine,
  type DeliveryCreateBody,
  type LineInput,
  type OrderCreateBody,
  type PatchedPurchaseOrder,
  type ReceiveBody,
} from "./api";

export const orderKeys = {
  orders: (id: string) => ["projects", id, "purchase-orders"] as const,
  order: (id: string, orderId: string) => ["projects", id, "purchase-orders", orderId] as const,
  approvedItems: (id: string) => ["projects", id, "purchase-orders", "approved-items"] as const,
  deliveries: (id: string) => ["projects", id, "deliveries"] as const,
};

export function useOrders(projectId: string, enabled = true) {
  return useQuery({
    queryKey: orderKeys.orders(projectId),
    queryFn: () => listOrders(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useOrder(projectId: string, orderId: string, enabled = true) {
  return useQuery({
    queryKey: orderKeys.order(projectId, orderId),
    queryFn: () => getOrder(projectId, orderId),
    enabled: Boolean(projectId && orderId) && enabled,
  });
}

export function useApprovedItems(projectId: string, enabled = true) {
  return useQuery({
    queryKey: orderKeys.approvedItems(projectId),
    queryFn: () => listApprovedItems(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}

export function useDeliveries(projectId: string, enabled = true) {
  return useQuery({
    queryKey: orderKeys.deliveries(projectId),
    queryFn: () => listDeliveries(projectId),
    enabled: Boolean(projectId) && enabled,
  });
}

function useInvalidate(projectId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "purchase-orders"] });
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "deliveries"] });
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "requirements"] });
    void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "dashboard"] });
  };
}

export function useCreateOrder(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ body, key }: { body: OrderCreateBody; key: string }) =>
      createOrder(projectId, body, key),
    onSuccess: invalidate,
  });
}

export function useUpdateOrder(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: PatchedPurchaseOrder }) =>
      updateOrder(projectId, id, body),
    onSuccess: invalidate,
  });
}

export function useAddOrderLine(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ orderId, body }: { orderId: string; body: LineInput }) =>
      addOrderLine(projectId, orderId, body),
    onSuccess: invalidate,
  });
}

export function useUpdateOrderLine(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ orderId, lineId, body }: { orderId: string; lineId: string; body: Partial<LineInput> }) =>
      updateOrderLine(projectId, orderId, lineId, body),
    onSuccess: invalidate,
  });
}

export function useRemoveOrderLine(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ orderId, lineId }: { orderId: string; lineId: string }) =>
      removeOrderLine(projectId, orderId, lineId),
    onSuccess: invalidate,
  });
}

export function usePlaceOrder(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, key }: { id: string; key: string }) => placeOrder(projectId, id, key),
    onSuccess: invalidate,
  });
}

export function useCancelOrder(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => cancelOrder(projectId, id),
    onSuccess: invalidate,
  });
}

export function useCreateDelivery(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (body: DeliveryCreateBody) => createDelivery(projectId, body),
    onSuccess: invalidate,
  });
}

export function useReceiveDelivery(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ReceiveBody }) =>
      receiveDelivery(projectId, id, body),
    onSuccess: invalidate,
  });
}

export function useCancelDelivery(projectId: string) {
  const invalidate = useInvalidate(projectId);
  return useMutation({
    mutationFn: (id: string) => cancelDelivery(projectId, id),
    onSuccess: invalidate,
  });
}
