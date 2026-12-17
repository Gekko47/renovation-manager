"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingState,
  getMyMembership,
  hasCapability,
  useProject,
} from "@/features/projects";
import { formatDecimalString } from "@/lib/money";

import { apiErrorMessage, type ComparisonOption } from "../api";
import { useComparison } from "../hooks";
import { ProductUrlLink, taxBasisLabel } from "./products";

function specsText(option: ComparisonOption): string[] {
  if (!Array.isArray(option.specifications)) return [];
  return option.specifications
    .filter(
      (e): e is { name: string; value: string; unit?: string } =>
        typeof e === "object" && e !== null && "name" in e && "value" in e,
    )
    .map((e) => `${e.name}: ${e.value}${e.unit ? ` ${e.unit}` : ""}`);
}

function dimensionsText(option: ComparisonOption): string {
  const parts = [
    option.width ? `W ${formatDecimalString(option.width, 3)}` : "",
    option.height ? `H ${formatDecimalString(option.height, 3)}` : "",
    option.depth ? `D ${formatDecimalString(option.depth, 3)}` : "",
  ].filter(Boolean);
  return parts.length ? `${parts.join(" · ")} ${option.dimension_unit}` : "—";
}

export function ComparisonView({
  projectId,
  reqId,
}: {
  projectId: string;
  reqId: string;
}) {
  const { data: project } = useProject(projectId);
  const membership = getMyMembership(project);
  const canRead = hasCapability(membership, "project.view");
  const canViewPrices = hasCapability(membership, "prices.view");
  const [includeRejected, setIncludeRejected] = useState(false);
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(new Set());
  const { data, isLoading, error } = useComparison(
    projectId,
    reqId,
    includeRejected,
    canRead,
  );

  const options = useMemo(() => data?.options ?? [], [data]);
  const visibleOptions = useMemo(
    () => options.filter((o) => !hiddenIds.has(o.id)),
    [options, hiddenIds],
  );

  if (!project) return <LoadingState label="Loading comparison…" />;
  if (isLoading) return <LoadingState label="Loading comparison…" />;
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load the comparison.")}
      />
    );
  if (!data) return <ErrorState message="Comparison not found." />;

  const basisLabel = taxBasisLabel(data.price_basis);

  function toggleOption(id: string, shown: boolean) {
    setHiddenIds((prev) => {
      const next = new Set(prev);
      if (shown) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const rows: {
    label: string;
    render: (o: ComparisonOption) => React.ReactNode;
  }[] = [
    {
      label: "Status",
      render: (o) => String(o.status).replaceAll("_", " "),
    },
    { label: "Manufacturer", render: (o) => o.manufacturer || "—" },
    { label: "Model number", render: (o) => o.model_number || "—" },
    { label: "SKU", render: (o) => o.sku || "—" },
    { label: "Barcode", render: (o) => o.barcode || "—" },
    { label: "Dimensions", render: (o) => dimensionsText(o) },
    { label: "Supplier", render: (o) => o.supplier?.name ?? "—" },
    { label: "Branch", render: (o) => o.branch?.name ?? "—" },
    {
      label: "Product URL",
      render: (o) =>
        o.product_url ? <ProductUrlLink url={o.product_url} /> : "—",
    },
    {
      label: "Specifications",
      render: (o) => {
        const specs = specsText(o);
        return specs.length ? (
          <ul className="space-y-1">
            {specs.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        ) : (
          "—"
        );
      },
    },
    {
      label: "Unit price",
      render: (o) => {
        if (!canViewPrices) return "—";
        if (o.unpriced || !o.converted_unit_price) {
          return (
            <span>
              <span className="rounded bg-neutral-200 px-2 py-0.5 text-xs font-medium">
                Unpriced
              </span>
            </span>
          );
        }
        return (
          <span>
            {formatDecimalString(o.converted_unit_price, 4)}{" "}
            {data.project_currency} ({basisLabel})
          </span>
        );
      },
    },
    {
      label: "Line total",
      render: (o) => {
        if (!canViewPrices) return "—";
        if (o.unpriced || !o.line_total) {
          return (
            <span className="rounded bg-neutral-200 px-2 py-0.5 text-xs font-medium">
              Unpriced
            </span>
          );
        }
        return (
          <span>
            {formatDecimalString(o.line_total, 2)} {data.project_currency} (
            {basisLabel})
          </span>
        );
      },
    },
    {
      label: "Current price",
      render: (o) => {
        if (!canViewPrices) return "—";
        if (!o.price) {
          return (
            <span className="rounded bg-neutral-200 px-2 py-0.5 text-xs font-medium">
              Unpriced
            </span>
          );
        }
        const foreign = o.price.currency !== data.project_currency;
        return (
          <span>
            {formatDecimalString(o.price.amount, 4)} {o.price.currency} (
            {taxBasisLabel(o.price.tax_basis)}) · captured {o.price.captured_on}{" "}
            · {String(o.price.source).replaceAll("_", " ")}
            {foreign ? (
              <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                Foreign currency
              </span>
            ) : null}
          </span>
        );
      },
    },
  ];

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">
        Compare alternatives — {data.requirement_name}
      </h2>
      <p className="text-sm text-neutral-600">
        Quantity: {formatDecimalString(data.quantity, 3)} {data.unit} · Project
        currency: {data.project_currency} · Prices shown {basisLabel}
        {data.foreign_currency_prices > 0
          ? ` · ${data.foreign_currency_prices} foreign-currency price${data.foreign_currency_prices === 1 ? "" : "s"} excluded from totals`
          : ""}
      </p>
      {!canViewPrices ? (
        <p
          role="status"
          className="rounded-md border border-neutral-300 bg-white p-3 text-sm text-neutral-700"
        >
          Price information is not available for your role.
        </p>
      ) : null}
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={includeRejected}
          onChange={(e) => setIncludeRejected(e.target.checked)}
        />{" "}
        Include rejected options
      </label>

      {options.length === 0 ? (
        <EmptyState message="No options to compare yet. Add options on the requirement page first." />
      ) : (
        <>
          <fieldset className="space-y-2 rounded-md border border-neutral-200 p-3">
            <legend className="px-1 font-medium">Options to show</legend>
            {options.map((o) => (
              <label
                key={o.id}
                className="flex min-h-11 items-center gap-2 text-sm"
              >
                <input
                  type="checkbox"
                  checked={!hiddenIds.has(o.id)}
                  onChange={(e) => toggleOption(o.id, e.target.checked)}
                />
                {o.name}
              </label>
            ))}
          </fieldset>

          {visibleOptions.length === 0 ? (
            <EmptyState message="No options selected. Choose at least one option above." />
          ) : (
            <div
              tabIndex={0}
              role="region"
              aria-label="Comparison table"
              className="overflow-x-auto rounded-md border border-neutral-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            >
              <table className="min-w-full border-collapse text-sm">
                <thead>
                  <tr>
                    <th
                      scope="col"
                      className="sticky left-0 z-10 min-w-36 bg-neutral-100 p-3 text-left font-medium"
                    >
                      <span className="sr-only">Field</span>
                    </th>
                    {visibleOptions.map((o) => (
                      <th
                        key={o.id}
                        scope="col"
                        className="min-w-48 p-3 text-left align-top"
                      >
                        <Link
                          className="font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
                          href={`/projects/${projectId}/options/${o.id}`}
                        >
                          {o.name}
                        </Link>
                        {o.unpriced && canViewPrices ? (
                          <span className="ml-2 rounded bg-neutral-200 px-2 py-0.5 text-xs font-medium">
                            Unpriced
                          </span>
                        ) : null}
                        {canViewPrices &&
                        o.price &&
                        o.price.currency !== data.project_currency ? (
                          <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                            Foreign currency
                          </span>
                        ) : null}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.label} className="border-t border-neutral-200">
                      <th
                        scope="row"
                        className="sticky left-0 z-10 bg-neutral-100 p-3 text-left font-medium"
                      >
                        {row.label}
                      </th>
                      {visibleOptions.map((o) => (
                        <td key={o.id} className="min-w-48 p-3 align-top">
                          {row.render(o)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      <p className="text-sm">
        <Link
          className="underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
          href={`/projects/${projectId}/requirements/${reqId}`}
        >
          Back to requirement
        </Link>
      </p>
    </div>
  );
}
