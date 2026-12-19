"use client";

import { useRouteParams } from "@/lib/route-params";
import { OrderDetail } from "@/features/purchasing";

export default function OrderDetailPage() {
  const { id, oid } = useRouteParams();
  return <OrderDetail projectId={id} orderId={oid} />;
}
