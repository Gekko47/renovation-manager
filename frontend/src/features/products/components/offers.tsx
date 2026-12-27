"use client";

import { MoreHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { Sheet } from "@/components/ui/sheet";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import {
  ConfirmDialog,
  getMyMembership,
  hasCapability,
  type ProjectDetail,
} from "@/features/projects";
import { formatDate } from "@/lib/dates";
import { formatMoney } from "@/lib/money";

import { apiErrorMessage, type Offer, type OfferPrice, type ProductOption } from "../api";
import {
  useArchiveOffer,
  useOfferPrices,
  useOffers,
  useRestoreOffer,
  useSetPreferredOffer,
} from "../hooks";
import { AVAILABILITY_LABELS, PRICE_SOURCE_LABELS, taxBasisLabel } from "../labels";
import { OfferForm, PriceForm } from "./offer-forms";

const priceText = (price: OfferPrice) =>
  `${formatMoney(price.amount)} ${price.currency} ${taxBasisLabel(price.tax_basis)}`;

function PriceFacts({ price }: { price: OfferPrice }) {
  return (
    <span className="text-slate">
      {[
        `Seen ${formatDate(price.captured_on)}`,
        price.source && price.source !== "manual"
          ? PRICE_SOURCE_LABELS[price.source]
          : "",
        price.valid_until ? `valid until ${formatDate(price.valid_until)}` : "",
        price.source_reference,
      ]
        .filter(Boolean)
        .join(", ")}
    </span>
  );
}

/** The current price, with older ones one tap away. */
function Prices({
  projectId,
  offer,
  currency,
}: {
  projectId: string;
  offer: Offer;
  currency?: string;
}) {
  const { data, isLoading, error } = useOfferPrices(
    projectId,
    offer.option,
    offer.id,
    true,
  );
  if (error)
    return <ErrorState message={apiErrorMessage(error, "Could not load the prices.")} />;
  if (isLoading) return <p className="text-secondary text-slate">Loading price…</p>;
  const [current, ...older] = data?.results ?? [];
  if (!current) return <p className="text-secondary text-slate">No price yet</p>;
  return (
    <div className="text-secondary">
      <p className="numeric text-row-title font-semibold text-ink">
        {priceText(current)}
      </p>
      <PriceFacts price={current} />
      {currency && current.currency !== currency ? (
        <p className="text-rust">In another currency, so left out of totals.</p>
      ) : null}
      {older.length > 0 ? (
        <details>
          <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint">
            Earlier prices ({older.length})
          </summary>
          <ul className="space-y-2">
            {older.map((price) => (
              <li key={price.id}>
                <span className="numeric text-ink">{priceText(price)}</span>
                <br />
                <PriceFacts price={price} />
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

const storeName = (offer: Offer) =>
  [offer.supplier_summary?.name ?? "Store", offer.branch_summary?.name]
    .filter(Boolean)
    .join(", ");

type OfferDialog = { kind: "form" | "price" | "archive"; offer?: Offer };

/** The stores that sell one product, and what they ask for it. */
export function Offers({
  project,
  option,
}: {
  project: ProjectDetail;
  option: ProductOption;
}) {
  const projectId = project.id;
  const membership = getMyMembership(project);
  const canWrite = hasCapability(membership, "catalog.write") && !option.archived_at;
  const canViewPrices = hasCapability(membership, "prices.view");
  // Store pages are internal; external members see the store name only.
  const canOpenStore = hasCapability(membership, "internal.view");
  const [showArchived, setShowArchived] = useState(false);
  const [dialog, setDialog] = useState<OfferDialog | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const { data, isLoading, error } = useOffers(projectId, option.id, {
    archived: showArchived || undefined,
    ordering: "created_at",
  });
  const setPreferred = useSetPreferredOffer(projectId);
  const archiveOffer = useArchiveOffer(projectId);
  const restoreOffer = useRestoreOffer(projectId);
  const offers = data?.results ?? [];
  const activeCount = offers.filter((offer) => !offer.archived_at).length;
  const close = () => setDialog(null);

  async function run(action: () => Promise<unknown>, fallback: string) {
    setActionError(null);
    try {
      await action();
    } catch (err) {
      setActionError(apiErrorMessage(err, fallback));
    }
    close();
  }

  return (
    <section aria-labelledby="offers-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="offers-heading" className="text-section-title font-[620] text-ink">
          Stores and prices
        </h2>
        {canWrite ? (
          <Button variant="secondary" onClick={() => setDialog({ kind: "form" })}>
            Add store
          </Button>
        ) : null}
      </div>
      {actionError ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {actionError}
        </p>
      ) : null}
      {error ? (
        <ErrorState message={apiErrorMessage(error, "Could not load the stores.")} />
      ) : isLoading ? (
        <LoadingState label="Loading stores…" rows={1} />
      ) : offers.length === 0 ? (
        <EmptyState
          message={
            canWrite
              ? "Add a store that sells this, and its price."
              : "No stores listed yet."
          }
        />
      ) : (
        <RowGroup>
          {offers.map((offer) => {
            const preferred = option.preferred_offer === offer.id;
            const facts = [
              offer.availability && offer.availability !== "unknown"
                ? AVAILABILITY_LABELS[offer.availability]
                : "",
              offer.lead_time_days != null ? `${offer.lead_time_days} days delivery` : "",
              offer.supplier_sku ? `code ${offer.supplier_sku}` : "",
            ].filter(Boolean);
            return (
              <ListRow
                key={offer.id}
                className="items-start"
                title={
                  canOpenStore ? (
                    <Link
                      href={`/projects/${projectId}/suppliers/${offer.supplier}`}
                      className="break-words underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
                    >
                      {storeName(offer)}
                    </Link>
                  ) : (
                    <span className="break-words">{storeName(offer)}</span>
                  )
                }
                trailing={
                  canWrite ? (
                    <Menu>
                      <MenuTrigger asChild>
                        <Button
                          variant="ghost"
                          iconOnly
                          aria-label={`Options for ${storeName(offer)}`}
                        >
                          <MoreHorizontal
                            aria-hidden="true"
                            className="h-5 w-5"
                            strokeWidth={1.75}
                          />
                        </Button>
                      </MenuTrigger>
                      <MenuContent align="end">
                        {offer.archived_at ? (
                          <MenuItem
                            onSelect={() =>
                              void run(
                                () =>
                                  restoreOffer.mutateAsync({
                                    optionId: option.id,
                                    id: offer.id,
                                  }),
                                "Could not restore the store.",
                              )
                            }
                          >
                            Restore
                          </MenuItem>
                        ) : (
                          <>
                            {preferred ? null : (
                              <MenuItem
                                onSelect={() =>
                                  void run(
                                    () =>
                                      setPreferred.mutateAsync({
                                        id: option.id,
                                        offer: offer.id,
                                      }),
                                    "Could not change the store to buy from.",
                                  )
                                }
                              >
                                Buy from this store
                              </MenuItem>
                            )}
                            <MenuItem onSelect={() => setDialog({ kind: "form", offer })}>
                              Edit
                            </MenuItem>
                            {preferred ? null : (
                              <MenuItem
                                onSelect={() => setDialog({ kind: "archive", offer })}
                              >
                                Archive
                              </MenuItem>
                            )}
                          </>
                        )}
                      </MenuContent>
                    </Menu>
                  ) : undefined
                }
              >
                <div className="mt-1 space-y-2">
                  {offer.archived_at ? <Badge>Archived</Badge> : null}
                  {preferred && activeCount > 1 ? (
                    <Badge variant="sage">Buying from this store</Badge>
                  ) : null}
                  {canViewPrices ? (
                    <Prices
                      projectId={projectId}
                      offer={offer}
                      currency={project.currency}
                    />
                  ) : null}
                  {facts.length > 0 ? (
                    <p className="text-secondary text-slate">{facts.join(", ")}</p>
                  ) : null}
                  {offer.internal_notes ? (
                    <p className="whitespace-pre-line text-secondary text-slate">
                      {offer.internal_notes}
                    </p>
                  ) : null}
                  {canWrite && canViewPrices && !offer.archived_at ? (
                    <Button
                      variant="secondary"
                      size="compact"
                      onClick={() => setDialog({ kind: "price", offer })}
                    >
                      New price
                    </Button>
                  ) : null}
                </div>
              </ListRow>
            );
          })}
        </RowGroup>
      )}
      {canWrite ? (
        <>
          <label className="flex min-h-11 items-center gap-2 text-secondary text-ink">
            <input
              type="checkbox"
              className="h-5 w-5 accent-blueprint"
              checked={showArchived}
              onChange={(event) => setShowArchived(event.target.checked)}
            />
            Show archived stores
          </label>
          <Sheet
            open={dialog?.kind === "form"}
            onOpenChange={(open) => !open && close()}
            title={dialog?.offer ? storeName(dialog.offer) : "Add store"}
          >
            <OfferForm
              project={project}
              optionId={option.id}
              offer={dialog?.offer}
              onDone={close}
            />
          </Sheet>
          <Sheet
            open={dialog?.kind === "price"}
            onOpenChange={(open) => !open && close()}
            title="New price"
            description="It becomes the current price. Earlier prices are kept."
          >
            {dialog?.offer ? (
              <PriceForm
                project={project}
                optionId={option.id}
                offerId={dialog.offer.id}
                onDone={close}
              />
            ) : null}
          </Sheet>
          <ConfirmDialog
            open={dialog?.kind === "archive"}
            title="Archive this store for this alternative?"
            description="It no longer shows here. Its prices are kept and you can restore it."
            confirmLabel="Archive"
            pending={archiveOffer.isPending}
            onCancel={close}
            onConfirm={() => {
              const id = dialog?.offer?.id;
              if (id)
                void run(
                  () => archiveOffer.mutateAsync({ optionId: option.id, id }),
                  "Could not archive the store.",
                );
            }}
          />
        </>
      ) : null}
    </section>
  );
}
