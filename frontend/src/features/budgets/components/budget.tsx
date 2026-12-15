"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatMoney } from "@/lib/money";
import {
  EmptyState,
  ErrorState,
  ForbiddenState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { useCategories, useRooms } from "@/features/requirements";

import {
  apiErrorMessage,
  type BudgetAllocation,
  type BudgetSummary,
  type BudgetSummaryRow,
} from "../api";
import {
  useAllocations,
  useBudgetSummary,
  useCreateAllocation,
  useUpdateAllocation,
} from "../hooks";
import {
  allocationCreateSchema,
  allocationPatchSchema,
  type AllocationCreateValues,
  type AllocationPatchValues,
} from "../schemas";

const selectClass =
  "flex h-11 w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

const textareaClass =
  "flex w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

function basisLabel(priceBasis: string): string {
  return priceBasis === "inclusive" ? "inc. tax" : "ex. tax";
}

function money(value: string | null | undefined): string {
  return formatMoney(value ?? null);
}

function Warnings({ summary }: { summary: BudgetSummary }) {
  return (
    <div className="space-y-1">
      {summary.unpriced_requirements > 0 ? (
        <p role="status" className="text-sm text-neutral-700">
          {summary.unpriced_requirements} requirement
          {summary.unpriced_requirements === 1 ? "" : "s"} without a price —
          counted as 0 in the forecast.
        </p>
      ) : null}
      {summary.foreign_currency_prices > 0 ? (
        <p role="status" className="text-sm text-neutral-700">
          {summary.foreign_currency_prices} price
          {summary.foreign_currency_prices === 1 ? "" : "s"} in a foreign
          currency — excluded from totals.
        </p>
      ) : null}
    </div>
  );
}

function HeadlineCards({ summary }: { summary: BudgetSummary }) {
  const row = summary.project;
  const cards: Array<[string, string | null | undefined]> = [
    ["Planned", row.planned],
    ["Estimated", row.estimated],
    ["Approved", row.approved],
    ["Committed", row.committed],
    ["Actual", row.actual],
    ["Forecast", row.forecast],
    ["Remaining", row.remaining],
    ["Remaining after contingency", row.remaining_after_contingency],
    ["Contingency", row.contingency_amount],
    ["Unallocated", row.unallocated],
  ];
  return (
    <div>
      <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map(([label, value]) => (
          <li key={label} className="rounded-md bg-neutral-50 px-3 py-2">
            <span className="block text-sm text-neutral-600">{label}</span>
            <span className="font-medium">
              {money(value)} {summary.currency}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-neutral-600">
        Amounts in {summary.currency}, {basisLabel(summary.price_basis)}.
      </p>
      <Warnings summary={summary} />
    </div>
  );
}

function BreakdownTable({
  title,
  rows,
  nameOf,
  emptyMessage,
}: {
  title: string;
  rows: BudgetSummaryRow[];
  nameOf: (row: BudgetSummaryRow) => string;
  emptyMessage: string;
}) {
  return (
    <Card>
      <h3 className="font-semibold">{title}</h3>
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-neutral-600">{emptyMessage}</p>
      ) : (
        <div className="mt-2 overflow-x-auto" tabIndex={0}>
          <table className="w-full text-left text-sm">
            <thead>
              <tr>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Name
                </th>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Planned
                </th>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Estimated
                </th>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Approved
                </th>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Committed
                </th>
                <th scope="col" className="py-1 pr-2 font-medium">
                  Forecast
                </th>
                <th scope="col" className="py-1 font-medium">
                  Remaining
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={`${row.scope}-${row.category_id ?? row.room_id ?? "project"}`}
                >
                  <th scope="row" className="py-1 pr-2 font-normal">
                    {nameOf(row)}
                  </th>
                  <td className="py-1 pr-2">{money(row.planned)}</td>
                  <td className="py-1 pr-2">{money(row.estimated)}</td>
                  <td className="py-1 pr-2">{money(row.approved)}</td>
                  <td className="py-1 pr-2">{money(row.committed)}</td>
                  <td className="py-1 pr-2">{money(row.forecast)}</td>
                  <td className="py-1">{money(row.remaining)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function CreateAllocationForm({ projectId }: { projectId: string }) {
  const categories = useCategories(projectId);
  const rooms = useRooms(projectId);
  const create = useCreateAllocation(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<AllocationCreateValues>({
    resolver: zodResolver(allocationCreateSchema),
    defaultValues: {
      scope: "project",
      category: "",
      room: "",
      amount: "",
      contingency_amount: "",
      notes: "",
    },
  });
  const [scope, setScope] = useState<string>("project");

  async function onSubmit(values: AllocationCreateValues) {
    setFormError(null);
    try {
      await create.mutateAsync({
        scope: values.scope,
        category: values.scope === "category" ? values.category || null : null,
        room: values.scope === "room" ? values.room || null : null,
        amount: values.amount.trim(),
        contingency_amount:
          values.scope === "project"
            ? values.contingency_amount?.trim() || "0"
            : "0",
        notes: values.notes?.trim() || "",
      });
      reset({
        scope: "project",
        category: "",
        room: "",
        amount: "",
        contingency_amount: "",
        notes: "",
      });
      setScope("project");
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the allocation."));
    }
  }

  return (
    <Card>
      <h3 className="font-semibold">New allocation</h3>
      <form
        onSubmit={handleSubmit(onSubmit)}
        className="mt-3 space-y-3"
        noValidate
      >
        <div>
          <Label htmlFor="alloc-scope">Scope</Label>
          <select
            id="alloc-scope"
            className={selectClass}
            {...register("scope", {
              onChange: (e) => setScope(e.target.value),
            })}
          >
            <option value="project">Project</option>
            <option value="category">Category</option>
            <option value="room">Room</option>
          </select>
          {errors.scope ? (
            <p className="mt-1 text-sm text-red-700">{errors.scope.message}</p>
          ) : null}
        </div>
        {scope === "category" ? (
          <div>
            <Label htmlFor="alloc-category">Category</Label>
            <select
              id="alloc-category"
              className={selectClass}
              {...register("category")}
            >
              <option value="">Choose a category</option>
              {(categories.data?.results ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            {errors.category ? (
              <p className="mt-1 text-sm text-red-700">
                {errors.category.message}
              </p>
            ) : null}
          </div>
        ) : null}
        {scope === "room" ? (
          <div>
            <Label htmlFor="alloc-room">Room</Label>
            <select
              id="alloc-room"
              className={selectClass}
              {...register("room")}
            >
              <option value="">Choose a room</option>
              {(rooms.data?.results ?? []).map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
            {errors.room ? (
              <p className="mt-1 text-sm text-red-700">{errors.room.message}</p>
            ) : null}
          </div>
        ) : null}
        <div>
          <Label htmlFor="alloc-amount">Amount</Label>
          <Input
            id="alloc-amount"
            inputMode="decimal"
            {...register("amount")}
          />
          {errors.amount ? (
            <p className="mt-1 text-sm text-red-700">{errors.amount.message}</p>
          ) : null}
        </div>
        {scope === "project" ? (
          <div>
            <Label htmlFor="alloc-contingency">Contingency amount</Label>
            <Input
              id="alloc-contingency"
              inputMode="decimal"
              {...register("contingency_amount")}
            />
            {errors.contingency_amount ? (
              <p className="mt-1 text-sm text-red-700">
                {errors.contingency_amount.message}
              </p>
            ) : null}
          </div>
        ) : null}
        <div>
          <Label htmlFor="alloc-notes">Notes</Label>
          <textarea
            id="alloc-notes"
            className={textareaClass}
            rows={3}
            {...register("notes")}
          />
        </div>
        {formError ? <p className="text-sm text-red-700">{formError}</p> : null}
        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? "Saving…" : "Save allocation"}
        </Button>
      </form>
    </Card>
  );
}

function EditAllocationForm({
  projectId,
  allocation,
}: {
  projectId: string;
  allocation: BudgetAllocation;
}) {
  const update = useUpdateAllocation(projectId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<AllocationPatchValues>({
    resolver: zodResolver(allocationPatchSchema),
    defaultValues: {
      amount: allocation.amount,
      contingency_amount: allocation.contingency_amount,
      notes: allocation.notes ?? "",
    },
  });
  const suffix = allocation.id;

  async function onSubmit(values: AllocationPatchValues) {
    setFormError(null);
    try {
      await update.mutateAsync({
        id: allocation.id,
        body: {
          amount: values.amount.trim(),
          contingency_amount:
            allocation.scope === "project"
              ? values.contingency_amount?.trim() || "0"
              : undefined,
          notes: values.notes?.trim() || "",
        },
      });
    } catch (err) {
      setFormError(apiErrorMessage(err, "Could not save the allocation."));
    }
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      className="mt-2 space-y-3"
      noValidate
    >
      <div>
        <Label htmlFor={`alloc-amount-${suffix}`}>
          Amount ({allocation.scope})
        </Label>
        <Input
          id={`alloc-amount-${suffix}`}
          inputMode="decimal"
          {...register("amount")}
        />
        {errors.amount ? (
          <p className="mt-1 text-sm text-red-700">{errors.amount.message}</p>
        ) : null}
      </div>
      {allocation.scope === "project" ? (
        <div>
          <Label htmlFor={`alloc-contingency-${suffix}`}>
            Contingency amount
          </Label>
          <Input
            id={`alloc-contingency-${suffix}`}
            inputMode="decimal"
            {...register("contingency_amount")}
          />
          {errors.contingency_amount ? (
            <p className="mt-1 text-sm text-red-700">
              {errors.contingency_amount.message}
            </p>
          ) : null}
        </div>
      ) : null}
      <div>
        <Label htmlFor={`alloc-notes-${suffix}`}>Notes</Label>
        <textarea
          id={`alloc-notes-${suffix}`}
          className={textareaClass}
          rows={3}
          {...register("notes")}
        />
      </div>
      {formError ? <p className="text-sm text-red-700">{formError}</p> : null}
      <Button type="submit" disabled={update.isPending}>
        {update.isPending ? "Saving…" : "Save allocation"}
      </Button>
    </form>
  );
}

export function BudgetPage({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "budget.view");
  const canManage = hasCapability(membership, "budget.manage");
  const summary = useBudgetSummary(projectId, canView);
  const allocLimit = 50;
  const [allocOffset, setAllocOffset] = useState(0);
  const allocations = useAllocations(
    projectId,
    { limit: allocLimit, offset: allocOffset },
    canView,
  );

  if (project && !canView) {
    return (
      <ForbiddenState message="You do not have permission to view the budget." />
    );
  }
  if (summary.isLoading) return <LoadingState label="Loading budget…" />;
  if (summary.error) {
    return (
      <ErrorState
        message={apiErrorMessage(summary.error, "Could not load the budget.")}
      />
    );
  }
  if (!summary.data) return <ErrorState message="Could not load the budget." />;

  const data = summary.data;
  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Budget</h2>
      <HeadlineCards summary={data} />
      <BreakdownTable
        title="By category"
        rows={data.categories}
        nameOf={(row) => row.category_name ?? "Category"}
        emptyMessage="No category figures yet."
      />
      <BreakdownTable
        title="By room"
        rows={data.rooms}
        nameOf={(row) => row.room_name ?? "No room"}
        emptyMessage="No room figures yet."
      />
      {canManage ? (
        <div className="space-y-4">
          <CreateAllocationForm projectId={projectId} />
          {(allocations.data?.results ?? []).map((allocation) => (
            <Card key={allocation.id}>
              <h3 className="font-semibold">Allocation — {allocation.scope}</h3>
              <p className="mt-1 text-sm text-neutral-600">
                Planned {money(allocation.amount)} {data.currency}
              </p>
              <EditAllocationForm
                projectId={projectId}
                allocation={allocation}
              />
            </Card>
          ))}
          {allocations.data && allocations.data.results.length === 0 ? (
            <EmptyState message="No allocations yet." />
          ) : null}
          {allocations.data && allocations.data.count > allocLimit ? (
            <div className="flex items-center gap-3 text-sm">
              <Button
                variant="outline"
                disabled={allocOffset === 0}
                onClick={() =>
                  setAllocOffset(Math.max(0, allocOffset - allocLimit))
                }
              >
                Previous
              </Button>
              <span>{allocations.data.count} allocations</span>
              <Button
                variant="outline"
                disabled={allocOffset + allocLimit >= allocations.data.count}
                onClick={() => setAllocOffset(allocOffset + allocLimit)}
              >
                Next
              </Button>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="text-sm text-neutral-600">
          You can view the budget but not change allocations.
        </p>
      )}
    </div>
  );
}

export function DashboardBudgetBlock({
  projectId,
  enabled,
}: {
  projectId: string;
  enabled: boolean;
}) {
  const summary = useBudgetSummary(projectId, enabled);
  if (!enabled || summary.isLoading || summary.error || !summary.data)
    return null;
  const row = summary.data.project;
  return (
    <Card>
      <h3 className="font-semibold">Budget</h3>
      <dl className="mt-2 grid grid-cols-1 gap-1 text-sm sm:grid-cols-3">
        <div className="flex justify-between rounded-md bg-neutral-50 px-3 py-2">
          <dt>Planned</dt>
          <dd className="font-medium">{money(row.planned)}</dd>
        </div>
        <div className="flex justify-between rounded-md bg-neutral-50 px-3 py-2">
          <dt>Forecast</dt>
          <dd className="font-medium">{money(row.forecast)}</dd>
        </div>
        <div className="flex justify-between rounded-md bg-neutral-50 px-3 py-2">
          <dt>Remaining</dt>
          <dd className="font-medium">{money(row.remaining)}</dd>
        </div>
      </dl>
      <p className="mt-2 text-sm text-neutral-600">
        {summary.data.currency}, {basisLabel(summary.data.price_basis)}.
      </p>
      <Warnings summary={summary.data} />
    </Card>
  );
}
