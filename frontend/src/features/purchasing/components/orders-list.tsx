"use client";

import { ChevronRight, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDate } from "@/lib/dates";
import { formatMoney } from "@/lib/money";

import { apiErrorMessage, type PurchaseOrder } from "../api";
import { useOrders } from "../hooks";
import { ORDER_STATUS } from "../labels";
import { OrderForm } from "./order-form";

function OrderRow({
  projectId,
  order,
  currency,
}: {
  projectId: string;
  order: PurchaseOrder;
  currency: string;
}) {
  const status = ORDER_STATUS[order.status];
  const items = order.lines.length === 1 ? "1 item" : `${order.lines.length} items`;
  return (
    <ListRow
      className="relative hover:bg-plaster"
      title={
        <Link
          href={`/projects/${projectId}/orders/${order.id}`}
          className="break-words after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint"
        >
          {/* The store name is only sent to internal members. */}
          {order.supplier_name ?? order.reference}
        </Link>
      }
      trailing={
        <>
          {order.effective_total ? (
            <span className="numeric text-secondary font-semibold text-ink">
              {formatMoney(order.effective_total)} {currency}
            </span>
          ) : null}
          <ChevronRight
            aria-hidden="true"
            className="h-5 w-5 text-slate"
            strokeWidth={1.75}
          />
        </>
      }
    >
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-secondary text-slate">
        <Badge variant={status.tone}>{status.label}</Badge>
        {order.supplier_name ? <span>{order.reference}</span> : null}
        <span>{items}</span>
        {order.ordered_on ? <span>{formatDate(order.ordered_on)}</span> : null}
      </div>
    </ListRow>
  );
}

export function OrdersList({ projectId }: { projectId: string }) {
  const router = useRouter();
  const [creating, setCreating] = useState(false);
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "orders.view");
  const canWrite = hasCapability(membership, "orders.write");
  const orders = useOrders(projectId, canView);

  if (project && !canView)
    return <ForbiddenState message="Orders have not been shared with you." />;

  const add = canWrite ? (
    <Button onClick={() => setCreating(true)}>
      <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
      New order
    </Button>
  ) : null;

  return (
    <div className="space-y-6">
      <PageHeader title="Orders" actions={add} />
      {orders.error ? (
        <ErrorState
          message={apiErrorMessage(orders.error, "Could not load the orders.")}
        />
      ) : !orders.data ? (
        <LoadingState label="Loading orders…" />
      ) : orders.data.results.length === 0 ? (
        <EmptyState
          message={
            canWrite
              ? "No orders yet. Once something is chosen, order it here, one store at a time."
              : "No orders yet."
          }
        />
      ) : (
        <RowGroup>
          {orders.data.results.map((order) => (
            <OrderRow
              key={order.id}
              projectId={projectId}
              order={order}
              currency={project?.currency ?? ""}
            />
          ))}
        </RowGroup>
      )}
      <Sheet
        open={creating}
        onOpenChange={setCreating}
        title="New order"
        description="It starts as a draft. Nothing is sent to the store."
      >
        <OrderForm
          projectId={projectId}
          onCreated={(order) => {
            setCreating(false);
            router.push(`/projects/${projectId}/orders/${order.id}`);
          }}
        />
      </Sheet>
    </div>
  );
}
