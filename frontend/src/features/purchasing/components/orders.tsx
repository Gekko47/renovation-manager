"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { formatMoney } from "@/lib/money";
import { PhotoGallery, useAssetsForTarget } from "@/features/media";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  ForbiddenState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useSuppliers } from "@/features/suppliers";

import { apiErrorMessage, type ApprovedItem, type PurchaseOrder } from "../api";
import {
  useApprovedItems,
  useCancelDelivery,
  useCancelOrder,
  useCreateDelivery,
  useCreateOrder,
  useOrder,
  useOrders,
  usePlaceOrder,
  useReceiveDelivery,
  useUpdateOrder,
} from "../hooks";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function fieldError(error: unknown, field: string): string | null {
  if (error instanceof ApiError) {
    const msgs = error.details[field];
    if (msgs?.length) return msgs.join(" ");
  }
  return null;
}

function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `key-${Date.now()}`;
}

export function OrdersList({ projectId }: { projectId: string }) {
  const router = useRouter();
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "orders.view");
  const canWrite = hasCapability(membership, "orders.write");
  const orders = useOrders(projectId, canView);
  const suppliers = useSuppliers(projectId, {}, canWrite);
  const approved = useApprovedItems(projectId, canWrite);
  const create = useCreateOrder(projectId);
  const createKey = useRef(newKey());
  const [supplierId, setSupplierId] = useState("");
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  if (project && !canView) {
    return <ForbiddenState message="You do not have permission to view orders." />;
  }
  if (orders.isLoading) return <LoadingState label="Loading orders…" />;
  if (orders.error) {
    return <ErrorState message={apiErrorMessage(orders.error, "Could not load orders.")} />;
  }

  async function submitCreate() {
    setFormError(null);
    if (!supplierId) {
      setFormError("Choose a supplier.");
      return;
    }
    const items = (approved.data ?? []).filter((item) => selected[item.decision]);
    if (items.length === 0) {
      setFormError("Tick at least one approved item.");
      return;
    }
    const lines = items.map((item: ApprovedItem) => {
      const qty = quantities[item.decision] ?? item.remaining_quantity;
      const price = prices[item.decision] ?? item.unit_price ?? "";
      return {
        decision: item.decision,
        offer: item.offer ?? undefined,
        quantity: qty,
        unit_price: price || undefined,
        tax_basis: (item.tax_basis ?? undefined) as "inclusive" | "exclusive" | undefined,
        tax_rate: item.tax_rate ?? undefined,
        description: "",
        unit: "each",
      };
    });
    try {
      const order = await create.mutateAsync({
        body: { supplier: supplierId, lines },
        key: createKey.current,
      });
      createKey.current = newKey();
      router.push(`/projects/${projectId}/orders/${order.id}`);
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not create the order."));
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Purchase orders</h2>
      {orders.data && orders.data.results.length === 0 ? (
        <EmptyState message="No purchase orders yet." />
      ) : (
        <ul className="space-y-2">
          {(orders.data?.results ?? []).map((order) => (
            <li key={order.id}>
              <Card className="p-4">
                <Link
                  className="font-medium underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                  href={`/projects/${projectId}/orders/${order.id}`}
                >
                  {order.reference}
                </Link>{" "}
                <span className="text-sm text-neutral-600">· {order.status}</span>
                {order.computed_total ? (
                  <span className="text-sm text-neutral-600"> · {formatMoney(order.computed_total)}</span>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {canWrite ? (
        <Card className="space-y-4 p-4">
          <h3 className="font-semibold">Create order from approved items</h3>
          <div className="space-y-1">
            <Label htmlFor="order-supplier">Supplier</Label>
            <select
              id="order-supplier"
              className={selectClass}
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
            >
              <option value="">Choose a supplier</option>
              {(suppliers.data?.results ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            {fieldError(create.error, "supplier") ? (
              <p className="text-sm text-red-700">{fieldError(create.error, "supplier")}</p>
            ) : null}
          </div>
          {approved.isLoading ? <LoadingState label="Loading approved items…" /> : null}
          {approved.error ? (
            <ErrorState message={apiErrorMessage(approved.error, "Could not load approved items.")} />
          ) : null}
          <ul className="space-y-3">
            {(approved.data ?? []).map((item) => (
              <li key={item.decision} className="flex flex-wrap items-end gap-3">
                <label className="flex min-h-11 items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={Boolean(selected[item.decision])}
                    onChange={(e) =>
                      setSelected((prev) => ({ ...prev, [item.decision]: e.target.checked }))
                    }
                  />
                  {item.requirement_name} — {item.option_name} (remaining {item.remaining_quantity})
                </label>
                <div className="space-y-1">
                  <Label htmlFor={`qty-${item.decision}`}>Quantity</Label>
                  <Input
                    id={`qty-${item.decision}`}
                    inputMode="decimal"
                    defaultValue={item.remaining_quantity}
                    onChange={(e) =>
                      setQuantities((prev) => ({ ...prev, [item.decision]: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor={`price-${item.decision}`}>Unit price</Label>
                  <Input
                    id={`price-${item.decision}`}
                    inputMode="decimal"
                    defaultValue={item.unit_price ?? ""}
                    onChange={(e) =>
                      setPrices((prev) => ({ ...prev, [item.decision]: e.target.value }))
                    }
                  />
                </div>
              </li>
            ))}
          </ul>
          {approved.data && approved.data.length === 0 ? (
            <EmptyState message="No approved items with remaining quantity." />
          ) : null}
          {formError ? (
            <p role="alert" className="text-sm text-red-700">
              {formError}
            </p>
          ) : null}
          <Button type="button" disabled={create.isPending} onClick={() => void submitCreate()}>
            {create.isPending ? "Creating…" : "Create order"}
          </Button>
        </Card>
      ) : null}
    </div>
  );
}

function Totals({ order, basisLabel }: { order: PurchaseOrder; basisLabel: string }) {
  if (!order.computed_total) {
    return <p className="text-sm text-neutral-600">Prices are hidden for your role.</p>;
  }
  return (
    <div className="space-y-1 text-sm">
      <dl className="space-y-1">
        <div className="flex gap-2">
          <dt className="text-neutral-600">Subtotal ({basisLabel})</dt>
          <dd className="font-medium">{formatMoney(order.subtotal)}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="text-neutral-600">Computed total ({basisLabel})</dt>
          <dd className="font-medium">{formatMoney(order.computed_total)}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="text-neutral-600">Effective total ({basisLabel})</dt>
          <dd className="font-medium">{formatMoney(order.effective_total)}</dd>
        </div>
      </dl>
      {order.foreign_currency_prices > 0 ? (
        <p className="text-amber-800">
          {order.foreign_currency_prices} foreign-currency line(s) excluded from totals.
        </p>
      ) : null}
    </div>
  );
}

export function OrderDetail({ projectId, orderId }: { projectId: string; orderId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "orders.view");
  const canWrite = hasCapability(membership, "orders.write");
  const canUpload = hasCapability(membership, "media.upload");
  const order = useOrder(projectId, orderId, canView);
  const assets = useAssetsForTarget(projectId, "purchase_order", orderId, canView);
  const place = usePlaceOrder(projectId);
  const cancel = useCancelOrder(projectId);
  const update = useUpdateOrder(projectId);
  const createDelivery = useCreateDelivery(projectId);
  const receive = useReceiveDelivery(projectId);
  const cancelDelivery = useCancelDelivery(projectId);
  const placeKey = useRef(newKey());
  const [confirmPlace, setConfirmPlace] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [actualTotal, setActualTotal] = useState("");
  const [expectedOn, setExpectedOn] = useState("");
  const [expectedQtys, setExpectedQtys] = useState<Record<string, string>>({});
  const [receivedQtys, setReceivedQtys] = useState<Record<string, string>>({});
  const [actionError, setActionError] = useState<string | null>(null);

  if (project && !canView) {
    return <ForbiddenState message="You do not have permission to view orders." />;
  }
  if (order.isLoading) return <LoadingState label="Loading order…" />;
  if (order.error) {
    return <ErrorState message={apiErrorMessage(order.error, "Could not load this order.")} />;
  }
  const data = order.data;
  if (!data) return <LoadingState label="Loading order…" />;
  const current: PurchaseOrder = data;
  const basisLabel = project?.price_basis === "exclusive" ? "ex. tax" : "inc. tax";
  const canSchedule = data.status === "ordered" || data.status === "partially_delivered";
  const canSetActual = ["ordered", "partially_delivered", "delivered"].includes(data.status);

  async function doPlace() {
    setActionError(null);
    try {
      await place.mutateAsync({ id: current.id, key: placeKey.current });
      placeKey.current = newKey();
      setConfirmPlace(false);
    } catch (err) {
      setActionError(apiErrorMessage(err, "Could not place the order."));
    }
  }

  async function doCancel() {
    setActionError(null);
    try {
      await cancel.mutateAsync(current.id);
      setConfirmCancel(false);
    } catch (err) {
      setActionError(apiErrorMessage(err, "Could not cancel the order."));
    }
  }

  async function doSchedule() {
    setActionError(null);
    if (!expectedOn) {
      setActionError("Enter the expected delivery date.");
      return;
    }
    try {
      await createDelivery.mutateAsync({
        order: current.id,
        expected_on: expectedOn,
        lines: current.lines.map((line) => ({
          order_line: line.id,
          quantity_expected: expectedQtys[line.id] ?? line.quantity,
        })),
      });
    } catch (err) {
      setActionError(apiErrorMessage(err, "Could not schedule the delivery."));
    }
  }

  async function doReceive(deliveryId: string, lineIds: { delivery_line: string }[]) {
    setActionError(null);
    try {
      await receive.mutateAsync({
        id: deliveryId,
        body: {
          lines: lineIds.map((l) => ({
            delivery_line: l.delivery_line,
            quantity_received: receivedQtys[l.delivery_line] ?? "1",
          })),
        },
      });
    } catch (err) {
      setActionError(apiErrorMessage(err, "Could not receive the delivery."));
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold">{data.reference}</h2>
        <p className="text-sm text-neutral-600">
          Status: {data.status}
          {data.ordered_on ? ` · Ordered ${data.ordered_on}` : ""}
        </p>
      </div>
      <Totals order={data} basisLabel={basisLabel} />

      <section aria-label="Order lines" className="space-y-2">
        <h3 className="font-semibold">Lines</h3>
        <ul className="space-y-2">
          {data.lines.map((line) => (
            <li key={line.id} className="text-sm">
              {line.description} — {line.quantity} {line.unit}
              {line.unit_price ? ` · ${formatMoney(line.unit_price)} each` : ""}
            </li>
          ))}
        </ul>
      </section>

      {actionError ? (
        <p role="alert" className="text-sm text-red-700">
          {actionError}
        </p>
      ) : null}

      {canWrite && data.status === "draft" ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={() => setConfirmPlace(true)}>
            Place order
          </Button>
          <Button type="button" variant="outline" onClick={() => setConfirmCancel(true)}>
            Cancel order
          </Button>
        </div>
      ) : null}
      {canWrite && data.status === "ordered" ? (
        <Button type="button" variant="outline" onClick={() => setConfirmCancel(true)}>
          Cancel order
        </Button>
      ) : null}

      {canWrite && canSetActual ? (
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <Label htmlFor="actual-total">Actual total ({basisLabel})</Label>
            <Input
              id="actual-total"
              inputMode="decimal"
              defaultValue={data.actual_total ?? ""}
              onChange={(e) => setActualTotal(e.target.value)}
            />
          </div>
          <Button
            type="button"
            variant="outline"
            disabled={update.isPending}
            onClick={async () => {
              setActionError(null);
              try {
                await update.mutateAsync({ id: data.id, body: { actual_total: actualTotal } });
              } catch (err) {
                setActionError(apiErrorMessage(err, "Could not save the actual total."));
              }
            }}
          >
            Save actual total
          </Button>
        </div>
      ) : null}

      <section aria-label="Deliveries" className="space-y-3">
        <h3 className="font-semibold">Deliveries</h3>
        {data.deliveries.length === 0 ? (
          <EmptyState message="No deliveries scheduled." />
        ) : (
          <ul className="space-y-3">
            {data.deliveries.map((delivery) => (
              <li key={delivery.id} className="text-sm">
                <span>
                  Expected {delivery.expected_on} · {delivery.status}
                  {delivery.received_on ? ` · Received ${delivery.received_on}` : ""}
                </span>
                {canWrite && delivery.status === "scheduled" ? (
                  <span className="mt-2 flex flex-wrap items-end gap-3">
                    {delivery.lines.map((dl) => (
                      <span key={dl.id} className="space-y-1">
                        <Label htmlFor={`recv-${dl.id}`}>Received qty</Label>
                        <Input
                          id={`recv-${dl.id}`}
                          inputMode="decimal"
                          defaultValue={dl.quantity_expected}
                          onChange={(e) =>
                            setReceivedQtys((prev) => ({ ...prev, [dl.id]: e.target.value }))
                          }
                        />
                      </span>
                    ))}
                    <Button
                      type="button"
                      disabled={receive.isPending}
                      onClick={() =>
                        void doReceive(
                          delivery.id,
                          delivery.lines.map((dl) => ({ delivery_line: dl.id })),
                        )
                      }
                    >
                      Receive
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      disabled={cancelDelivery.isPending}
                      onClick={async () => {
                        setActionError(null);
                        try {
                          await cancelDelivery.mutateAsync(delivery.id);
                        } catch (err) {
                          setActionError(apiErrorMessage(err, "Could not cancel the delivery."));
                        }
                      }}
                    >
                      Cancel delivery
                    </Button>
                  </span>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {canWrite && canSchedule ? (
          <div className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="delivery-expected">Expected on</Label>
              <Input
                id="delivery-expected"
                type="date"
                value={expectedOn}
                onChange={(e) => setExpectedOn(e.target.value)}
              />
            </div>
            {data.lines.map((line) => (
              <div key={line.id} className="space-y-1">
                <Label htmlFor={`exp-${line.id}`}>Expected qty for {line.description}</Label>
                <Input
                  id={`exp-${line.id}`}
                  inputMode="decimal"
                  defaultValue={line.quantity}
                  onChange={(e) =>
                    setExpectedQtys((prev) => ({ ...prev, [line.id]: e.target.value }))
                  }
                />
              </div>
            ))}
            <Button type="button" disabled={createDelivery.isPending} onClick={() => void doSchedule()}>
              Schedule delivery
            </Button>
          </div>
        ) : null}
      </section>

      <section aria-label="Files" className="space-y-2">
        <h3 className="font-semibold">Files</h3>
        <PhotoGallery projectId={projectId} assets={assets.assets} canUpload={canUpload} />
      </section>

      <ConfirmDialog
        open={confirmPlace}
        title="Place this order?"
        description="Placing the order marks its requirements as ordered. This cannot be undone except by cancelling the order before anything is received."
        confirmLabel="Place order"
        pending={place.isPending}
        onConfirm={() => void doPlace()}
        onCancel={() => setConfirmPlace(false)}
      />
      <ConfirmDialog
        open={confirmCancel}
        title="Cancel this order?"
        description="Cancelling stops this order, cancels its scheduled deliveries, and returns its requirements to their previous status when they have no other active lines."
        confirmLabel="Cancel order"
        pending={cancel.isPending}
        onConfirm={() => void doCancel()}
        onCancel={() => setConfirmCancel(false)}
      />
    </div>
  );
}
