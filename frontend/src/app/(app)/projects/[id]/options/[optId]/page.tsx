"use client";

import { useRouteParams } from "@/lib/route-params";
import { OptionDetail } from "@/features/products";

export default function OptionDetailPage() {
  const { id, optId } = useRouteParams();
  return <OptionDetail projectId={id} optionId={optId} />;
}
