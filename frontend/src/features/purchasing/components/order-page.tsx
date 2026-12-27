"use client";

import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/disclosure";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { Stat } from "@/components/ui/stat";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { AssetUploader, PhotoGallery, useAssetsForTarget } from "@/features/media";
import {
  ConfirmDialog,
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDate } from "@/lib/dates";
import { formatMoney } from "@/lib/money";
import { plainQuantity, unitLabel } from "@/lib/quantity";

import {
  apiErrorMessage,
  type Delivery,
  type PurchaseOrder,
  type PurchaseOrderLine,
} from "../api";
import { useCancelDelivery, useCancelOrder, useOrder, usePlaceOrder } from "../hooks";
import { ORDER_STATUS, quantitiesToDeliver } from "../labels";
import { newKey } from "./order-form";
import { AmountPaidForm, ReceiveDeliveryForm, ScheduleDeliveryForm } from "./order-forms";

type Dialog =
  | { kind: "place" | "cancel" | "schedule" | "paid" }
  | { kind: "receive" | "cancel-delivery"; delivery: Delivery };

const quantityOf = (value: string, unit: string) =>
  unit === "each" ? plainQuantity(value) : `${plainQuantity(value)} ${unitLabel(unit)}`;

function Totals({
  order,
  currency,
  basis,
}: {
  order: PurchaseOrder;
  currency: string;
  basis: string;
}) {
  // Prices are left out of the response for members who may not see them.
  if (!order.computed_total)
    return (
      <p className="text-secondary text-slate">Prices have not been shared with you.</p>
    );
  const foreign = order.foreign_currency_prices;
  return (
    <Card className="space-y-4">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <Stat
          label="Order total"
          value={formatMoney(order.computed_total)}
          hint={`${currency}, ${basis}`}
        />
        {order.delivery_charge && Number(order.delivery_charge) > 0 ? (
          <Stat label="Of which delivery" value={formatMoney(order.delivery_charge)} />
        ) : null}
        {order.actual_total ? (
          <Stat label="Paid" value={formatMoney(order.actual_total)} />
        ) : null}
      </div>
      {foreign > 0 ? (
        <p className="text-secondary text-rust">
          {foreign === 1 ? "1 item is" : `${foreign} items are`} in another currency and
          left out of the total.
        </p>
      ) : null}
    </Card>
  );
}

function LineRow({ projectId, line }: { projectId: string; line: PurchaseOrderLine }) {
  return (
    <ListRow
      title={
        <Link
          href={`/projects/${projectId}/requirements/${line.requirement}`}
          className="break-words underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
        >
          {line.description}
        </Link>
      }
      subtitle={`Quantity ${quantityOf(line.quantity, line.unit)}`}
      trailing={
        line.unit_price ? (
          <span className="numeric text-secondary text-ink">
            {formatMoney(line.unit_price)} {line.currency} / {unitLabel(line.unit)}
          </span>
        ) : undefined
      }
    />
  );
}

function DeliveryRow({
  order,
  delivery,
  onReceive,
  onCancel,
}: {
  order: PurchaseOrder;
  delivery: Delivery;
  onReceive?: () => void;
  onCancel?: () => void;
}) {
  const title =
    delivery.status === "received"
      ? `Received ${formatDate(delivery.received_on ?? delivery.expected_on)}`
      : `Expected ${formatDate(delivery.expected_on)}`;
  const open = delivery.status === "scheduled";
  return (
    <ListRow className="flex-wrap" title={title}>
      {delivery.status === "cancelled" ? <Badge className="mt-1">Cancelled</Badge> : null}
      <ul className="mt-1 text-secondary text-slate">
        {delivery.lines.map((line) => {
          const ordered = order.lines.find((entry) => entry.id === line.order_line);
          const expected = quantityOf(line.quantity_expected, ordered?.unit ?? "each");
          const received = quantityOf(
            line.quantity_received ?? "0",
            ordered?.unit ?? "each",
          );
          return (
            <li key={line.id} className="break-words">
              {ordered?.description ?? "Item"}:{" "}
              {delivery.status !== "received" || received === expected
                ? expected
                : `${received} of ${expected}`}
            </li>
          );
        })}
      </ul>
      {open && onReceive && onCancel ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button onClick={onReceive}>Mark as received</Button>
          <Button variant="ghost" onClick={onCancel}>
            Cancel delivery
          </Button>
        </div>
      ) : null}
    </ListRow>
  );
}

export function OrderDetail({
  projectId,
  orderId,
}: {
  projectId: string;
  orderId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "orders.view");
  const canWrite = hasCapability(membership, "orders.write");
  const canUpload = hasCapability(membership, "media.upload");
  const { data: order, error } = useOrder(projectId, orderId, canView);
  const { assets } = useAssetsForTarget(projectId, "purchase_order", orderId, canView);
  const place = usePlaceOrder(projectId);
  const cancel = useCancelOrder(projectId);
  const cancelDelivery = useCancelDelivery(projectId);
  const placeKey = useRef(newKey());
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const close = () => setDialog(null);

  if (project && !canView)
    return <ForbiddenState message="Orders have not been shared with you." />;
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load this order.")} />;
  if (!order) return <LoadingState label="Loading order…" />;

  const status = ORDER_STATUS[order.status];
  const basis = project?.price_basis === "exclusive" ? "ex. tax" : "inc. tax";
  const open = order.status === "ordered" || order.status === "partially_delivered";
  const canSchedule =
    canWrite && open && Object.keys(quantitiesToDeliver(order)).length > 0;
  const canCancel = canWrite && (order.status === "draft" || order.status === "ordered");
  const canSetPaid = canWrite && (open || order.status === "delivered");

  async function confirm(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    close();
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <PageHeader
          title={
            order.supplier_name
              ? `${order.supplier_name}, ${order.reference}`
              : order.reference
          }
          subtitle={
            order.ordered_on ? `Ordered ${formatDate(order.ordered_on)}` : undefined
          }
          actions={
            canWrite && order.status === "draft" ? (
              <Button onClick={() => setDialog({ kind: "place" })}>Place order</Button>
            ) : undefined
          }
          menu={
            canCancel || canSetPaid ? (
              <Menu>
                <MenuTrigger asChild>
                  <Button variant="ghost" iconOnly aria-label="Order options">
                    <MoreHorizontal
                      aria-hidden="true"
                      className="h-5 w-5"
                      strokeWidth={1.75}
                    />
                  </Button>
                </MenuTrigger>
                <MenuContent align="end">
                  {canSetPaid ? (
                    <MenuItem onSelect={() => setDialog({ kind: "paid" })}>
                      Enter amount paid
                    </MenuItem>
                  ) : null}
                  {canCancel ? (
                    <MenuItem onSelect={() => setDialog({ kind: "cancel" })}>
                      Cancel order
                    </MenuItem>
                  ) : null}
                </MenuContent>
              </Menu>
            ) : undefined
          }
        />
        <Badge variant={status.tone}>{status.label}</Badge>
      </div>
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      <Totals order={order} currency={project?.currency ?? ""} basis={basis} />

      <section aria-labelledby="order-items" className="space-y-2">
        <h2 id="order-items" className="text-section-title font-[620] text-ink">
          Items
        </h2>
        <RowGroup>
          {order.lines.map((line) => (
            <LineRow key={line.id} projectId={projectId} line={line} />
          ))}
        </RowGroup>
      </section>

      {order.status === "draft" ? null : (
        <section aria-labelledby="order-deliveries" className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="order-deliveries" className="text-section-title font-[620] text-ink">
              Deliveries
            </h2>
            {canSchedule ? (
              <Button variant="secondary" onClick={() => setDialog({ kind: "schedule" })}>
                Schedule delivery
              </Button>
            ) : null}
          </div>
          {order.deliveries.length === 0 ? (
            <EmptyState message="No deliveries planned." />
          ) : (
            <RowGroup>
              {order.deliveries.map((delivery) => (
                <DeliveryRow
                  key={delivery.id}
                  order={order}
                  delivery={delivery}
                  onReceive={
                    canWrite ? () => setDialog({ kind: "receive", delivery }) : undefined
                  }
                  onCancel={
                    canWrite
                      ? () => setDialog({ kind: "cancel-delivery", delivery })
                      : undefined
                  }
                />
              ))}
            </RowGroup>
          )}
        </section>
      )}

      <Disclosure title="Receipts and files" count={assets.length}>
        <PhotoGallery
          projectId={projectId}
          assets={assets}
          canUpload={canUpload}
          emptyMessage="No receipts or photos yet."
        />
        {canUpload && canWrite ? (
          <AssetUploader
            projectId={projectId}
            linkType="purchase_order"
            linkId={order.id}
          />
        ) : null}
      </Disclosure>

      <Sheet
        open={dialog?.kind === "schedule"}
        onOpenChange={(next) => !next && close()}
        title="Schedule delivery"
      >
        <ScheduleDeliveryForm projectId={projectId} order={order} onDone={close} />
      </Sheet>
      <Sheet
        open={dialog?.kind === "receive"}
        onOpenChange={(next) => !next && close()}
        title="Mark as received"
        description="If something is missing, enter what did arrive. You can schedule the rest again."
      >
        {dialog?.kind === "receive" ? (
          <ReceiveDeliveryForm
            projectId={projectId}
            order={order}
            delivery={dialog.delivery}
            onDone={close}
          />
        ) : null}
      </Sheet>
      <Sheet
        open={dialog?.kind === "paid"}
        onOpenChange={(next) => !next && close()}
        title="Amount paid"
      >
        <AmountPaidForm
          projectId={projectId}
          order={order}
          label={`Amount paid (${project?.currency ?? ""}, ${basis})`}
          onDone={close}
        />
      </Sheet>
      <ConfirmDialog
        open={dialog?.kind === "place"}
        tone="primary"
        title="Place this order?"
        description="Its items are marked as ordered. Nothing is sent to the store: order there yourself. You can still cancel until something has been delivered."
        confirmLabel="Place order"
        pending={place.isPending}
        onConfirm={() =>
          void confirm(async () => {
            await place.mutateAsync({ id: order.id, key: placeKey.current });
            placeKey.current = newKey();
          }, "Could not place the order.")
        }
        onCancel={close}
      />
      <ConfirmDialog
        open={dialog?.kind === "cancel"}
        title="Cancel this order?"
        description="Planned deliveries are cancelled too, and its items can be ordered again."
        confirmLabel="Cancel order"
        cancelLabel="Keep order"
        pending={cancel.isPending}
        onConfirm={() =>
          void confirm(() => cancel.mutateAsync(order.id), "Could not cancel the order.")
        }
        onCancel={close}
      />
      <ConfirmDialog
        open={dialog?.kind === "cancel-delivery"}
        title="Cancel this delivery?"
        description="The order stays open, so you can schedule a new delivery."
        confirmLabel="Cancel delivery"
        cancelLabel="Keep delivery"
        pending={cancelDelivery.isPending}
        onConfirm={() => {
          if (dialog?.kind !== "cancel-delivery") return;
          const { delivery } = dialog;
          void confirm(
            () => cancelDelivery.mutateAsync(delivery.id),
            "Could not cancel the delivery.",
          );
        }}
        onCancel={close}
      />
    </div>
  );
}
