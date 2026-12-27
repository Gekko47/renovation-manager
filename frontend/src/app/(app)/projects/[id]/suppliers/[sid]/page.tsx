"use client";

import { useRouteParams } from "@/lib/route-params";
import { SupplierDetail } from "@/features/suppliers";
import { StoreVisits } from "@/features/visits";

export default function SupplierDetailPage() {
  const { id, sid } = useRouteParams();
  return (
    <SupplierDetail
      projectId={id}
      supplierId={sid}
      visits={<StoreVisits projectId={id} supplierId={sid} />}
    />
  );
}
