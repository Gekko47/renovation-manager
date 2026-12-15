import { api, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

export type PurchaseOrder = components["schemas"]["PurchaseOrder"];
export type PurchaseOrderLine = components["schemas"]["PurchaseOrderLine"];
export type PatchedPurchaseOrder = components["schemas"]["PatchedPurchaseOrder"];
export type Delivery = components["schemas"]["Delivery"];
export type DeliveryLine = components["schemas"]["DeliveryLine"];
export type ApprovedItem = components["schemas"]["ApprovedItem"];
export type LineInput = components["schemas"]["LineInput"];

export interface OrderCreateBody {
  supplier: string;
  expected_on?: string | null;
  delivery_charge?: string;
  internal_notes?: string;
  lines?: LineInput[];
}

export interface DeliveryCreateBody {
  order: string;
  expected_on: string;
  notes?: string;
  lines: { order_line: string; quantity_expected: string }[];
}

export interface ReceiveBody {
  received_on?: string | null;
  lines: { delivery_line: string; quantity_received: string }[];
}

export async function listOrders(projectId: string): Promise<Paginated<PurchaseOrder>> {
  return unwrap<Paginated<PurchaseOrder>>(
    api.GET("/api/v1/projects/{project_id}/purchase-orders/", {
      params: { path: { project_id: projectId } },
    }),
  );
}

export async function getOrder(projectId: string, id: string): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.GET("/api/v1/projects/{project_id}/purchase-orders/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function createOrder(
  projectId: string,
  body: OrderCreateBody,
  idempotencyKey: string,
): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.POST("/api/v1/projects/{project_id}/purchase-orders/", {
      params: { path: { project_id: projectId } },
      body: body as unknown as PurchaseOrder,
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  );
}

export async function updateOrder(
  projectId: string,
  id: string,
  body: PatchedPurchaseOrder,
): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.PATCH("/api/v1/projects/{project_id}/purchase-orders/{id}/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function addOrderLine(
  projectId: string,
  orderId: string,
  body: LineInput,
): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.POST("/api/v1/projects/{project_id}/purchase-orders/{id}/lines/", {
      params: { path: { project_id: projectId, id: orderId } },
      body,
    }),
  );
}

export async function updateOrderLine(
  projectId: string,
  orderId: string,
  lineId: string,
  body: Partial<LineInput>,
): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.PATCH("/api/v1/projects/{project_id}/purchase-orders/{id}/lines/{line_id}/", {
      params: { path: { project_id: projectId, id: orderId, line_id: lineId } },
      body: body as LineInput,
    }),
  );
}

export async function removeOrderLine(
  projectId: string,
  orderId: string,
  lineId: string,
): Promise<void> {
  await unwrap<unknown>(
    api.DELETE("/api/v1/projects/{project_id}/purchase-orders/{id}/lines/{line_id}/", {
      params: { path: { project_id: projectId, id: orderId, line_id: lineId } },
    }),
  );
}

export async function placeOrder(
  projectId: string,
  id: string,
  idempotencyKey: string,
): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.POST("/api/v1/projects/{project_id}/purchase-orders/{id}/place/", {
      params: { path: { project_id: projectId, id } },
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  );
}

export async function cancelOrder(projectId: string, id: string): Promise<PurchaseOrder> {
  return unwrap<PurchaseOrder>(
    api.POST("/api/v1/projects/{project_id}/purchase-orders/{id}/cancel/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function listApprovedItems(projectId: string): Promise<ApprovedItem[]> {
  const data = await unwrap<ApprovedItem[] | Paginated<ApprovedItem>>(
    api.GET("/api/v1/projects/{project_id}/purchase-orders/approved-items/", {
      params: { path: { project_id: projectId } },
    }),
  );
  return Array.isArray(data) ? data : (data.results ?? []);
}

export async function listDeliveries(projectId: string): Promise<Paginated<Delivery>> {
  return unwrap<Paginated<Delivery>>(
    api.GET("/api/v1/projects/{project_id}/deliveries/", {
      params: { path: { project_id: projectId } },
    }),
  );
}

export async function createDelivery(projectId: string, body: DeliveryCreateBody): Promise<Delivery> {
  return unwrap<Delivery>(
    api.POST("/api/v1/projects/{project_id}/deliveries/", {
      params: { path: { project_id: projectId } },
      body: body as unknown as Delivery,
    }),
  );
}

export async function receiveDelivery(
  projectId: string,
  id: string,
  body: ReceiveBody,
): Promise<Delivery> {
  return unwrap<Delivery>(
    api.POST("/api/v1/projects/{project_id}/deliveries/{id}/receive/", {
      params: { path: { project_id: projectId, id } },
      body: body as unknown as components["schemas"]["Receive"],
    }),
  );
}

export async function cancelDelivery(projectId: string, id: string): Promise<Delivery> {
  return unwrap<Delivery>(
    api.POST("/api/v1/projects/{project_id}/deliveries/{id}/cancel/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}
