"use client";

import { useRouteParams } from "@/lib/route-params";
import { OrdersList } from "@/features/purchasing";

export default function OrdersPage() {
  const { id } = useRouteParams();
  return <OrdersList projectId={id} />;
}
