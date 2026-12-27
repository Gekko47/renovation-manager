"use client";

import { Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/disclosure";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Sheet } from "@/components/ui/sheet";
import { Stat } from "@/components/ui/stat";
import { ErrorState, LoadingState } from "@/components/ui/states";
import {
  ForbiddenState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatMoney } from "@/lib/money";

import { apiErrorMessage, type BudgetSummary, type BudgetSummaryRow } from "../api";
import { useAllocations, useBudgetSummary } from "../hooks";
import { BudgetForm, type BudgetTarget } from "./budget-form";

// Signs and zeros are read from the text; amounts are never calculated here.
const isZero = (value: string) => /^-?0+(\.0+)?$/.test(value);
const isOver = (value: string) => value.startsWith("-") && !isZero(value);

function amountsNote(summary: BudgetSummary): string {
  const basis = summary.price_basis === "inclusive" ? "inc. tax" : "ex. tax";
  return `Amounts in ${summary.currency}, ${basis}.`;
}

/** Planned, expected and what is left: the three figures that matter. */
function Headline({ summary }: { summary: BudgetSummary }) {
  const row = summary.project;
  const over = isOver(row.remaining);
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      <Stat
        label="Planned"
        value={isZero(row.planned) ? "Not set" : formatMoney(row.planned)}
      />
      <Stat
        label="Expected cost"
        value={formatMoney(row.forecast)}
        hint="Orders and approved prices, plus estimates for the rest"
      />
      {isZero(row.planned) ? null : (
        <Stat
          label={over ? "Over budget" : "Left"}
          value={
            <span className={over ? "text-danger" : undefined}>
              {formatMoney(over ? row.remaining.slice(1) : row.remaining)}
            </span>
          }
        />
      )}
    </div>
  );
}

function Warnings({ summary }: { summary: BudgetSummary }) {
  const unpriced = summary.unpriced_requirements;
  const foreign = summary.foreign_currency_prices;
  if (unpriced === 0 && foreign === 0) return null;
  return (
    <div role="status" className="space-y-1 text-secondary text-rust">
      {unpriced > 0 ? (
        <p>
          {unpriced === 1 ? "1 item has" : `${unpriced} items have`} no price yet and
          {unpriced === 1 ? " counts" : " count"} as 0.
        </p>
      ) : null}
      {foreign > 0 ? (
        <p>
          {foreign === 1 ? "1 price is" : `${foreign} prices are`} in another currency and
          left out of the totals.
        </p>
      ) : null}
    </div>
  );
}

function Breakdown({ summary }: { summary: BudgetSummary }) {
  const row = summary.project;
  const figures: Array<[string, string, string | null | undefined]> = [
    ["Estimated", "Items with nothing chosen yet", row.estimated],
    ["Approved", "Chosen, not ordered yet", row.approved],
    ["Committed", "Orders placed", row.committed],
    ["Paid", "Actual totals entered on orders", row.actual],
    ["Reserve", "Kept back for surprises", row.contingency_amount],
    ["Left after the reserve", "", row.remaining_after_contingency],
    ["Not divided yet", "Planned, but not given to a room or type", row.unallocated],
  ];
  return (
    <Disclosure title="How this adds up">
      <dl className="divide-y divide-line">
        {figures.map(([label, hint, value]) => (
          <div key={label} className="flex items-baseline justify-between gap-4 py-2">
            <dt className="text-secondary text-ink">
              {label}
              {hint ? (
                <span className="block text-caption text-slate">{hint}</span>
              ) : null}
            </dt>
            <dd className="numeric text-secondary font-semibold text-ink">
              {formatMoney(value)}
            </dd>
          </div>
        ))}
      </dl>
    </Disclosure>
  );
}

function BudgetRows({
  title,
  empty,
  rows,
  targetOf,
  onEdit,
}: {
  title: string;
  empty: string;
  rows: BudgetSummaryRow[];
  targetOf: (row: BudgetSummaryRow) => BudgetTarget;
  onEdit?: (target: BudgetTarget, allocationId: string | null) => void;
}) {
  const titleId = `budget-${title.toLowerCase().replaceAll(" ", "-")}`;
  return (
    <section aria-labelledby={titleId} className="space-y-2">
      <h2 id={titleId} className="text-section-title font-[620] text-ink">
        {title}
      </h2>
      {rows.length === 0 ? (
        <p className="text-secondary text-slate">{empty}</p>
      ) : (
        <RowGroup>
          {rows.map((row) => {
            const target = targetOf(row);
            const planned = !isZero(row.planned);
            const over = planned && isOver(row.remaining);
            return (
              <ListRow
                key={target.id ?? "none"}
                title={<span className="break-words">{target.name}</span>}
                subtitle={
                  <span className="numeric">
                    {planned
                      ? `Expected ${formatMoney(row.forecast)} of ${formatMoney(row.planned)}`
                      : `Expected ${formatMoney(row.forecast)}, no budget set`}
                  </span>
                }
                trailing={
                  <>
                    {planned ? (
                      <span
                        className={`numeric text-right text-secondary font-semibold ${over ? "text-danger" : "text-ink"}`}
                      >
                        {over
                          ? `${formatMoney(row.remaining.slice(1))} over`
                          : `${formatMoney(row.remaining)} left`}
                      </span>
                    ) : null}
                    {onEdit && target.id ? (
                      <Button
                        variant="ghost"
                        iconOnly
                        aria-label={`Set budget for ${target.name}`}
                        onClick={() => onEdit(target, row.allocation_id)}
                      >
                        <Pencil
                          aria-hidden="true"
                          className="h-5 w-5"
                          strokeWidth={1.75}
                        />
                      </Button>
                    ) : null}
                  </>
                }
              />
            );
          })}
        </RowGroup>
      )}
    </section>
  );
}

const PROJECT: BudgetTarget = { scope: "project", id: null, name: "the whole project" };

export function BudgetPage({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canView = hasCapability(membership, "budget.view");
  const canManage = hasCapability(membership, "budget.manage");
  const summary = useBudgetSummary(projectId, canView);
  const allocations = useAllocations(projectId, { limit: 200 }, canManage);
  const [editing, setEditing] = useState<{
    target: BudgetTarget | null;
    allocationId: string | null;
  } | null>(null);

  if (project && !canView)
    return <ForbiddenState message="The budget has not been shared with you." />;
  if (summary.error)
    return (
      <ErrorState
        message={apiErrorMessage(summary.error, "Could not load the budget.")}
      />
    );
  if (!summary.data) return <LoadingState label="Loading budget…" />;

  const data = summary.data;
  const allocation = allocations.data?.results.find(
    (entry) => entry.id === editing?.allocationId,
  );
  const edit = canManage
    ? (target: BudgetTarget, allocationId: string | null) =>
        setEditing({ target, allocationId })
    : undefined;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Budget"
        subtitle={amountsNote(data)}
        actions={
          edit ? (
            <>
              <Button onClick={() => edit(PROJECT, data.project.allocation_id)}>
                {data.project.allocation_id ? "Change total budget" : "Set total budget"}
              </Button>
              <Button
                variant="secondary"
                onClick={() => setEditing({ target: null, allocationId: null })}
              >
                Add room or type
              </Button>
            </>
          ) : undefined
        }
      />
      <Card className="space-y-4">
        <Headline summary={data} />
        <Warnings summary={data} />
      </Card>
      <BudgetRows
        title="By room"
        empty="Rooms appear here once they have items or a budget."
        rows={data.rooms}
        targetOf={(row) => ({
          scope: "room",
          id: row.room_id,
          name: row.room_name ?? "No room",
        })}
        onEdit={edit}
      />
      <BudgetRows
        title="By type"
        empty="Types appear here once they have items or a budget."
        rows={data.categories}
        targetOf={(row) => ({
          scope: "category",
          id: row.category_id,
          name: row.category_name ?? "Other",
        })}
        onEdit={edit}
      />
      <Breakdown summary={data} />
      {canManage ? (
        <Sheet
          open={editing !== null}
          onOpenChange={(open) => {
            if (!open) setEditing(null);
          }}
          title={editing?.target ? `Budget for ${editing.target.name}` : "Add a budget"}
        >
          {/* The saved amount has to be there before the form copies it. */}
          {editing && (!editing.allocationId || allocation) ? (
            <BudgetForm
              projectId={projectId}
              currency={data.currency}
              target={editing.target}
              allocation={allocation}
              onDone={() => setEditing(null)}
            />
          ) : (
            <LoadingState label="Loading budget…" rows={1} />
          )}
        </Sheet>
      ) : null}
    </div>
  );
}

/** The budget in one strip on the overview. */
export function DashboardBudgetBlock({
  projectId,
  enabled,
}: {
  projectId: string;
  enabled: boolean;
}) {
  const summary = useBudgetSummary(projectId, enabled);
  if (!enabled || !summary.data) return null;
  return (
    <section aria-labelledby="overview-budget" className="space-y-2">
      <div className="flex items-center justify-between gap-4">
        <h2 id="overview-budget" className="text-section-title font-[620] text-ink">
          Budget
        </h2>
        <Link
          href={`/projects/${projectId}/budget`}
          className="inline-flex min-h-11 items-center text-secondary font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
        >
          Open budget
        </Link>
      </div>
      <Card className="space-y-4">
        <Headline summary={summary.data} />
        <Warnings summary={summary.data} />
        <p className="text-caption text-slate">{amountsNote(summary.data)}</p>
      </Card>
    </section>
  );
}
