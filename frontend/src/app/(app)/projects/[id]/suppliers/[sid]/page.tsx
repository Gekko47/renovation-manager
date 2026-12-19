"use client";

import { useRouteParams } from "@/lib/route-params";
import { SupplierDetail } from "@/features/suppliers";

export default function SupplierDetailPage() {
  const { id, sid } = useRouteParams();
  return <SupplierDetail projectId={id} supplierId={sid} />;
}
