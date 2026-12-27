"use client";

import { useRef, useState, type FormEvent } from "react";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useProject } from "@/features/projects";
import { useSuppliers } from "@/features/suppliers";
import { plainQuantity, unitLabel } from "@/lib/quantity";

import { apiErrorMessage, type ApprovedItem, type PurchaseOrder } from "../api";
import { useApprovedItems, useCreateOrder } from "../hooks";
import { createOrderSchema, positiveDecimal, unitPriceSchema } from "../schemas";

export function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `key-${Date.now()}`;
}

interface LineDraft {
  included?: boolean;
  quantity?: string;
  price?: string;
}

function ItemLine({
  item,
  draft,
  fromStore,
  currency,
  errors,
  onChange,
}: {
  item: ApprovedItem;
  draft: Required<LineDraft>;
  fromStore: boolean;
  currency: string;
  errors: { quantity?: string; price?: string };
  onChange: (change: LineDraft) => void;
}) {
  const id = item.decision;
  return (
    <li className="space-y-3 py-3">
      <label className="flex min-h-11 items-center gap-3">
        <input
          type="checkbox"
          className="h-5 w-5 shrink-0 accent-blueprint"
          checked={draft.included}
          onChange={(event) => onChange({ included: event.target.checked })}
        />
        <span className="min-w-0">
          <span className="block break-words font-semibold text-ink">
            {item.requirement_name}
          </span>
          <span className="block break-words text-secondary text-slate">
            {item.option_name}
            {!fromStore && item.supplier_name ? `, priced at ${item.supplier_name}` : ""}
          </span>
        </span>
      </label>
      {draft.included ? (
        <div className="grid grid-cols-2 gap-3 pl-8">
          <Field
            id={`qty-${id}`}
            label={
              item.unit === "each" ? "Quantity" : `Quantity (${unitLabel(item.unit)})`
            }
            error={errors.quantity}
          >
            <Input
              inputMode="decimal"
              value={draft.quantity}
              onChange={(event) => onChange({ quantity: event.target.value })}
            />
          </Field>
          <Field
            id={`price-${id}`}
            label={`Unit price (${(fromStore && item.currency) || currency})`}
            error={errors.price}
          >
            <Input
              inputMode="decimal"
              value={draft.price}
              onChange={(event) => onChange({ price: event.target.value })}
            />
          </Field>
        </div>
      ) : null}
    </li>
  );
}

/** One order per store, made from approved products that still have to be bought. */
export function OrderForm({
  projectId,
  onCreated,
}: {
  projectId: string;
  onCreated: (order: PurchaseOrder) => void;
}) {
  const { data: project } = useProject(projectId);
  const stores = useSuppliers(projectId, { ordering: "name", limit: 200 });
  const approved = useApprovedItems(projectId);
  const create = useCreateOrder(projectId);
  // One key per form: sending the same order twice still creates one.
  const createKey = useRef(newKey());
  const { error, submit } = useSubmit("Could not create the order.");
  const [storeId, setStoreId] = useState("");
  const [drafts, setDrafts] = useState<Record<string, LineDraft>>({});
  const [charge, setCharge] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});

  if (approved.isLoading || stores.isLoading)
    return <LoadingState label="Loading items…" />;
  const loadError = approved.error ?? stores.error;
  if (loadError)
    return (
      <ErrorState message={apiErrorMessage(loadError, "Could not load the items.")} />
    );
  const items = approved.data ?? [];
  if (items.length === 0)
    return (
      <EmptyState message="Nothing to order. Choose an alternative for an item first; it then shows up here." />
    );

  const currency = project?.currency ?? "";
  const fromStore = (item: ApprovedItem) => Boolean(storeId) && item.supplier === storeId;
  // The store's own items start ticked, at the store's price. Elsewhere the
  // price has to be entered: another store's price does not apply.
  const draftOf = (item: ApprovedItem): Required<LineDraft> => ({
    included: fromStore(item),
    quantity: plainQuantity(item.remaining_quantity),
    price:
      (fromStore(item) && item.unit_price ? plainQuantity(item.unit_price) : "") || "",
    ...drafts[item.decision],
  });
  const sorted = [...items].sort((a, b) => Number(fromStore(b)) - Number(fromStore(a)));

  function save(event: FormEvent) {
    event.preventDefault();
    const found: Record<string, string> = {};
    const check = (
      key: string,
      result: { success: boolean; error?: { issues: { message: string }[] } },
    ) => {
      if (!result.success)
        found[key] = result.error?.issues[0]?.message ?? "Check this value.";
    };
    check("store", createOrderSchema.shape.supplier.safeParse(storeId));
    if (charge.trim()) check("charge", unitPriceSchema.safeParse(charge));
    const chosen = items.filter((item) => draftOf(item).included);
    for (const item of chosen) {
      check(`qty-${item.decision}`, positiveDecimal.safeParse(draftOf(item).quantity));
      check(`price-${item.decision}`, unitPriceSchema.safeParse(draftOf(item).price));
    }
    if (storeId && chosen.length === 0) found.items = "Tick at least one item.";
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    void submit(async () => {
      const order = await create.mutateAsync({
        key: createKey.current,
        body: {
          supplier: storeId,
          delivery_charge: charge.trim() || undefined,
          lines: chosen.map((item) => {
            const draft = draftOf(item);
            const own = fromStore(item);
            return {
              decision: item.decision,
              offer: own ? (item.offer ?? undefined) : undefined,
              quantity: draft.quantity.trim(),
              unit_price: draft.price.trim(),
              tax_basis: ((own && item.tax_basis) ||
                project?.price_basis ||
                "inclusive") as "inclusive" | "exclusive",
              tax_rate: (own && item.tax_rate) || undefined,
              description: "",
              unit: item.unit,
            };
          }),
        },
      });
      createKey.current = newKey();
      onCreated(order);
    });
  }

  return (
    <form className="space-y-4" noValidate onSubmit={save}>
      <Field id="order-store" label="Store" error={errors.store}>
        <Select
          value={storeId}
          onChange={(event) => {
            setStoreId(event.target.value);
            setDrafts({});
          }}
        >
          <option value="">Choose a store</option>
          {(stores.data?.results ?? []).map((store) => (
            <option key={store.id} value={store.id}>
              {store.name}
            </option>
          ))}
        </Select>
      </Field>
      {storeId ? (
        <>
          <fieldset>
            <legend className="text-secondary font-medium text-ink">
              Items to order
            </legend>
            <ul className="divide-y divide-line">
              {sorted.map((item) => (
                <ItemLine
                  key={item.decision}
                  item={item}
                  draft={draftOf(item)}
                  fromStore={fromStore(item)}
                  currency={currency}
                  errors={{
                    quantity: errors[`qty-${item.decision}`],
                    price: errors[`price-${item.decision}`],
                  }}
                  onChange={(change) =>
                    setDrafts((previous) => ({
                      ...previous,
                      [item.decision]: { ...previous[item.decision], ...change },
                    }))
                  }
                />
              ))}
            </ul>
          </fieldset>
          <Field
            id="order-delivery-charge"
            label={`Delivery charge (${currency}, optional)`}
            error={errors.charge}
          >
            <Input
              inputMode="decimal"
              value={charge}
              onChange={(event) => setCharge(event.target.value)}
            />
          </Field>
        </>
      ) : null}
      <FormFooter
        error={errors.items ?? error}
        label="Create order"
        pending={create.isPending}
      />
    </form>
  );
}
