"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { ChipGroup } from "@/components/ui/chip-group";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { reportUrl } from "@/features/schedules";
import { formatDate } from "@/lib/dates";
import { formatMoney } from "@/lib/money";
import { plainQuantity, unitLabel } from "@/lib/quantity";

import { apiErrorMessage, type Comparison, type ComparisonOption } from "../api";
import { useComparison } from "../hooks";
import { asSpecifications, sizeText, taxBasisLabel } from "../labels";
import { ProductUrlLink } from "./product-link";

interface CompareRow {
  label: string;
  /** null when there is nothing to show for this alternative. */
  render: (option: ComparisonOption) => ReactNode;
}

function priceRows(data: Comparison): CompareRow[] {
  const basis = taxBasisLabel(data.price_basis);
  const quantity = `${plainQuantity(data.quantity)} ${unitLabel(data.unit)}`;
  return [
    {
      label: `Price per ${unitLabel(data.unit)}`,
      render: (option) => {
        if (option.converted_unit_price)
          return (
            <span className="numeric font-semibold">
              {formatMoney(option.converted_unit_price)} {data.project_currency} {basis}
            </span>
          );
        if (option.price)
          return (
            <>
              <span className="numeric font-semibold">
                {formatMoney(option.price.amount)} {option.price.currency}{" "}
                {taxBasisLabel(option.price.tax_basis)}
              </span>
              <span className="block text-rust">Another currency, not in the totals</span>
            </>
          );
        return <span className="text-slate">No price yet</span>;
      },
    },
    {
      label: `Total for ${quantity}`,
      render: (option) =>
        option.line_total ? (
          <span className="numeric font-semibold">
            {formatMoney(option.line_total)} {data.project_currency}
          </span>
        ) : null,
    },
    {
      label: "Price seen on",
      render: (option) => (option.price ? formatDate(option.price.captured_on) : null),
    },
  ];
}

/** One row per specification name, so the values stand side by side. */
function specificationRows(options: ComparisonOption[]): CompareRow[] {
  const names = new Map<string, string>();
  for (const option of options)
    for (const { name } of asSpecifications(option.specifications))
      if (!names.has(name.trim().toLowerCase())) names.set(name.trim().toLowerCase(), name);
  return [...names].map(([key, label]) => ({
    label,
    render: (option) =>
      asSpecifications(option.specifications)
        .filter((entry) => entry.name.trim().toLowerCase() === key)
        .map((entry) => (entry.unit ? `${entry.value} ${entry.unit}` : entry.value))
        .join(", ") || null,
  }));
}

function CompareTable({
  projectId,
  options,
  rows,
}: {
  projectId: string;
  options: ComparisonOption[];
  rows: CompareRow[];
}) {
  const shown = rows.filter((row) => options.some((option) => row.render(option)));
  const label =
    "sticky left-0 z-10 w-28 min-w-28 border-r border-line bg-plaster p-3 text-left align-top font-medium text-slate";
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label="Comparison table"
      className="overflow-x-auto rounded-card border border-line bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
    >
      <table className="min-w-full border-collapse text-secondary text-ink">
        <thead>
          <tr>
            <th scope="col" className={label}>
              <span className="sr-only">Property</span>
            </th>
            {options.map((option) => (
              <th
                key={option.id}
                scope="col"
                className="min-w-44 p-3 text-left align-top text-row-title font-semibold"
              >
                <Link
                  className="break-words text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
                  href={`/projects/${projectId}/options/${option.id}`}
                >
                  {option.name}
                </Link>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((row) => (
            <tr key={row.label} className="border-t border-line">
              <th scope="row" className={label}>
                {row.label}
              </th>
              {options.map((option) => (
                <td key={option.id} className="min-w-44 break-words p-3 align-top">
                  {row.render(option) ?? <span className="text-slate">Not known</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The alternatives for one item side by side. */
export function ComparisonView({ projectId, reqId }: { projectId: string; reqId: string }) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canRead = hasCapability(membership, "project.view");
  const canViewPrices = hasCapability(membership, "prices.view");
  const canReport = hasCapability(membership, "reports.export");
  const canWrite = hasCapability(membership, "catalog.write");
  const [includeRejected, setIncludeRejected] = useState(false);
  const [hidden, setHidden] = useState<string[]>([]);
  const { data, error } = useComparison(projectId, reqId, includeRejected, canRead);

  if (error)
    return (
      <ErrorState message={apiErrorMessage(error, "Could not load the comparison.")} />
    );
  if (!project || !data) return <LoadingState label="Loading comparison…" />;

  const options = data.options;
  const visible = options.filter((option) => !hidden.includes(option.id));
  const rows: CompareRow[] = [
    {
      label: "Status",
      render: (option) => <StatusChip kind="option" status={option.status} />,
    },
    ...(canViewPrices ? priceRows(data) : []),
    {
      label: "Store",
      render: (option) =>
        [option.supplier?.name, option.branch?.name].filter(Boolean).join(", ") || null,
    },
    { label: "Size", render: (option) => sizeText(option) },
    ...specificationRows(visible),
    { label: "Manufacturer", render: (option) => option.manufacturer || null },
    { label: "Model number", render: (option) => option.model_number || null },
    {
      label: "Web page",
      render: (option) =>
        option.product_url ? <ProductUrlLink url={option.product_url} /> : null,
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Compare alternatives"
        subtitle={data.requirement_name}
        actions={
          canReport && options.length > 0 ? (
            <a
              className="inline-flex min-h-11 items-center gap-2 rounded-field border border-edge bg-surface px-4 text-sm font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
              href={reportUrl(projectId, "comparison", reqId)}
            >
              <Download aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              Download CSV
            </a>
          ) : undefined
        }
      />
      {canViewPrices ? null : (
        <p role="status" className="text-secondary text-slate">
          Prices have not been shared with you.
        </p>
      )}
      {options.length > 2 ? (
        <ChipGroup
          multiple
          label="Show"
          options={options.map((option) => ({ value: option.id, label: option.name }))}
          values={visible.map((option) => option.id)}
          onChange={(values) =>
            setHidden(
              options.map((option) => option.id).filter((id) => !values.includes(id)),
            )
          }
        />
      ) : null}
      {canWrite ? (
        <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
          <input
            type="checkbox"
            className="h-5 w-5 accent-blueprint"
            checked={includeRejected}
            onChange={(event) => setIncludeRejected(event.target.checked)}
          />
          Include rejected alternatives
        </label>
      ) : null}
      {options.length === 0 ? (
        <EmptyState message="Nothing to compare yet. Add alternatives to the item first." />
      ) : visible.length === 0 ? (
        <EmptyState message="Choose at least one alternative above." />
      ) : (
        <CompareTable projectId={projectId} options={visible} rows={rows} />
      )}
    </div>
  );
}
