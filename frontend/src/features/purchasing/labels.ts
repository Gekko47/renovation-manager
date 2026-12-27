import type { Delivery, PurchaseOrder } from "./api";

type BadgeTone = "neutral" | "blueprint" | "sage" | "rust" | "danger";

export const ORDER_STATUS: Record<
  PurchaseOrder["status"],
  { label: string; tone: BadgeTone }
> = {
  draft: { label: "Draft", tone: "neutral" },
  ordered: { label: "Ordered", tone: "blueprint" },
  partially_delivered: { label: "Partly delivered", tone: "rust" },
  delivered: { label: "Delivered", tone: "sage" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};

// Quantities have three decimals at most, so they add up exactly in
// thousandths. Money is never calculated here.
const thousandths = (value: string) => Math.round(Number(value) * 1000);

/** What is still to be planned for each order line; lines without any are left out. */
export function quantitiesToDeliver(order: PurchaseOrder): Record<string, string> {
  const planned: Record<string, number> = {};
  const counts = (delivery: Delivery) => delivery.status !== "cancelled";
  for (const delivery of order.deliveries.filter(counts)) {
    for (const line of delivery.lines) {
      const quantity =
        delivery.status === "received"
          ? (line.quantity_received ?? "0")
          : line.quantity_expected;
      planned[line.order_line] = (planned[line.order_line] ?? 0) + thousandths(quantity);
    }
  }
  const left: Record<string, string> = {};
  for (const line of order.lines) {
    const rest = thousandths(line.quantity) - (planned[line.id] ?? 0);
    if (rest > 0) left[line.id] = String(rest / 1000);
  }
  return left;
}
