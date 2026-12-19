"use client";

import { useRouteParams } from "@/lib/route-params";
import { BudgetPage } from "@/features/budgets";

export default function BudgetRoutePage() {
  const { id } = useRouteParams();
  return <BudgetPage projectId={id} />;
}
