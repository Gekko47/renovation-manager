"use client";

import { useRouteParams } from "@/lib/route-params";
import { SuppliersList } from "@/features/suppliers";

export default function SuppliersPage() {
  const { id } = useRouteParams();
  return <SuppliersList projectId={id} />;
}
