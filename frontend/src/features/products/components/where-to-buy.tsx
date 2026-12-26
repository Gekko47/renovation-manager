"use client";

import Link from "next/link";

import { ListRow, RowGroup } from "@/components/ui/list-row";
import { ErrorState } from "@/components/ui/states";
import { StatusChip } from "@/components/ui/status-chip";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";
import { formatMoney } from "@/lib/money";

import { apiErrorMessage } from "../api";
import { useComparison } from "../hooks";

const linkClass =
  "rounded-field text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint";

/** Prices for this item's alternatives, grouped by the store that sells them. */
export function WhereToBuy({
  projectId,
  requirementId,
  unit,
}: {
  projectId: string;
  requirementId: string;
  unit: string;
}) {
  const { data: project } = useProject(projectId);
  // Store pages are internal; external members see the store name only.
  const canOpenStore = hasCapability(getMyMembership(project), "internal.view");
  const { data, error } = useComparison(projectId, requirementId);
  if (error)
    return (
      <ErrorState
        message={apiErrorMessage(error, "Could not load the stores for this item.")}
      />
    );
  const stores = data?.where_to_buy ?? [];
  if (!data || stores.length === 0) return null;
  return (
    <section aria-labelledby="where-to-buy-heading" className="space-y-3">
      <h2
        id="where-to-buy-heading"
        className="text-section-title font-[620] text-ink"
      >
        Where to buy
      </h2>
      <RowGroup aria-labelledby="where-to-buy-heading">
        {stores.map((store) => (
          <ListRow
            key={`${store.supplier.id}-${store.branch?.id ?? ""}`}
            title={
              <>
                {canOpenStore ? (
                  <Link
                    href={`/projects/${projectId}/suppliers/${store.supplier.id}`}
                    className={linkClass}
                  >
                    {store.supplier.name}
                  </Link>
                ) : (
                  store.supplier.name
                )}
                {store.branch ? (
                  <span className="font-normal text-slate">, {store.branch.name}</span>
                ) : null}
              </>
            }
          >
            <ul className="mt-2 space-y-2 text-secondary text-ink">
              {store.offers.map((offer) => (
                <li
                  key={offer.offer_id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1"
                >
                  <Link
                    href={`/projects/${projectId}/options/${offer.option_id}`}
                    className={linkClass}
                  >
                    {offer.option_name}
                  </Link>
                  <StatusChip kind="option" status={offer.option_status} />
                  {offer.converted_unit_price ? (
                    <span className="numeric font-semibold">
                      {formatMoney(offer.converted_unit_price)}{" "}
                      {data.project_currency}
                      <span className="font-normal text-slate"> / {unit}</span>
                    </span>
                  ) : offer.unpriced ? (
                    <span className="text-slate">No price yet</span>
                  ) : null}
                  {offer.availability && offer.availability !== "unknown" ? (
                    <span className="text-slate">
                      {offer.availability.replaceAll("_", " ")}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </ListRow>
        ))}
      </RowGroup>
    </section>
  );
}
