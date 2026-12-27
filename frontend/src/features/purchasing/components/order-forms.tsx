"use client";

import { useState, type FormEvent } from "react";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { daysFromToday, todayIso } from "@/lib/dates";
import { plainQuantity } from "@/lib/quantity";

import type { Delivery, PurchaseOrder } from "../api";
import { useCreateDelivery, useReceiveDelivery, useUpdateOrder } from "../hooks";
import { quantitiesToDeliver } from "../labels";

const isNone = (value: string) => !value.trim() || Number(value) === 0;

function QuantityFields({
  order,
  lines,
  values,
  onChange,
}: {
  order: PurchaseOrder;
  /** Field key and the order line it is about. */
  lines: Array<{ key: string; orderLine: string }>;
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
}) {
  return lines.map(({ key, orderLine }) => (
    <Field
      key={key}
      id={`quantity-${key}`}
      label={order.lines.find((line) => line.id === orderLine)?.description ?? "Item"}
    >
      <Input
        inputMode="decimal"
        value={values[key] ?? ""}
        onChange={(event) => onChange({ ...values, [key]: event.target.value })}
      />
    </Field>
  ));
}

/** Plans a delivery for what has not been planned or received yet. */
export function ScheduleDeliveryForm({
  projectId,
  order,
  onDone,
}: {
  projectId: string;
  order: PurchaseOrder;
  onDone: () => void;
}) {
  const [quantities, setQuantities] = useState(() => quantitiesToDeliver(order));
  const [expectedOn, setExpectedOn] = useState(() => order.expected_on ?? daysFromToday(1));
  const [invalid, setInvalid] = useState<string | null>(null);
  const create = useCreateDelivery(projectId);
  const { error, submit } = useSubmit("Could not schedule the delivery.");
  const lines = order.lines.filter((line) => line.id in quantities);

  function save(event: FormEvent) {
    event.preventDefault();
    const included = lines.filter((line) => !isNone(quantities[line.id]));
    const problem = !expectedOn
      ? "Enter the day you expect it."
      : included.length === 0
        ? "Enter a quantity for at least one item."
        : null;
    setInvalid(problem);
    if (problem) return;
    void submit(async () => {
      await create.mutateAsync({
        order: order.id,
        expected_on: expectedOn,
        lines: included.map((line) => ({
          order_line: line.id,
          quantity_expected: quantities[line.id].trim(),
        })),
      });
      onDone();
    });
  }

  return (
    <form className="space-y-4" noValidate onSubmit={save}>
      <Field id="delivery-expected" label="Expected on">
        <Input
          type="date"
          value={expectedOn}
          onChange={(event) => setExpectedOn(event.target.value)}
        />
      </Field>
      <fieldset className="space-y-3">
        <legend className="mb-2 text-secondary text-slate">How much is coming</legend>
        <QuantityFields
          order={order}
          lines={lines.map((line) => ({ key: line.id, orderLine: line.id }))}
          values={quantities}
          onChange={setQuantities}
        />
      </fieldset>
      <FormFooter
        error={invalid ?? error}
        label="Schedule delivery"
        pending={create.isPending}
      />
    </form>
  );
}

/** Records what arrived. Anything missing can be scheduled again. */
export function ReceiveDeliveryForm({
  projectId,
  order,
  delivery,
  onDone,
}: {
  projectId: string;
  order: PurchaseOrder;
  delivery: Delivery;
  onDone: () => void;
}) {
  const [quantities, setQuantities] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      delivery.lines.map((line) => [line.id, plainQuantity(line.quantity_expected)]),
    ),
  );
  const [receivedOn, setReceivedOn] = useState(todayIso);
  const [invalid, setInvalid] = useState<string | null>(null);
  const receive = useReceiveDelivery(projectId);
  const { error, submit } = useSubmit("Could not save the delivery.");

  function save(event: FormEvent) {
    event.preventDefault();
    const arrived = delivery.lines.filter((line) => !isNone(quantities[line.id]));
    if (arrived.length === 0) {
      setInvalid("Enter what arrived. If nothing did, cancel the delivery instead.");
      return;
    }
    setInvalid(null);
    void submit(async () => {
      await receive.mutateAsync({
        id: delivery.id,
        body: {
          received_on: receivedOn || null,
          lines: arrived.map((line) => ({
            delivery_line: line.id,
            quantity_received: quantities[line.id].trim(),
          })),
        },
      });
      onDone();
    });
  }

  return (
    <form className="space-y-4" noValidate onSubmit={save}>
      <fieldset className="space-y-3">
        <legend className="mb-2 text-secondary text-slate">How much arrived</legend>
        <QuantityFields
          order={order}
          lines={delivery.lines.map((line) => ({ key: line.id, orderLine: line.order_line }))}
          values={quantities}
          onChange={setQuantities}
        />
      </fieldset>
      <Field id="delivery-received" label="Received on">
        <Input
          type="date"
          max={todayIso()}
          value={receivedOn}
          onChange={(event) => setReceivedOn(event.target.value)}
        />
      </Field>
      <FormFooter
        error={invalid ?? error}
        label="Save delivery"
        pending={receive.isPending}
      />
    </form>
  );
}

/** The amount really paid; it replaces the order total in the budget. */
export function AmountPaidForm({
  projectId,
  order,
  label,
  onDone,
}: {
  projectId: string;
  order: PurchaseOrder;
  label: string;
  onDone: () => void;
}) {
  const [amount, setAmount] = useState(order.actual_total ?? "");
  const update = useUpdateOrder(projectId);
  const { error, submit } = useSubmit("Could not save the amount.");
  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(async () => {
          await update.mutateAsync({
            id: order.id,
            body: { actual_total: amount.trim() || null },
          });
          onDone();
        });
      }}
    >
      <Field
        id="order-paid"
        label={label}
        hint="The budget uses this instead of the order total. Leave it empty to use the order total."
      >
        <Input
          inputMode="decimal"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
      </Field>
      <FormFooter error={error} label="Save amount" pending={update.isPending} />
    </form>
  );
}
