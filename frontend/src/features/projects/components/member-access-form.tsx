"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { FormFooter, useSubmit } from "@/components/form-submit";
import { ChipGroup } from "@/components/ui/chip-group";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { daysFromToday, todayIso } from "@/lib/dates";

import type { Membership, Role } from "../api";
import { ROLE_LABELS, ROLE_SUMMARY } from "../labels";
import { changeMemberSchema, inviteSchema, type InviteValues } from "../schemas";

const EDITOR_RIGHTS = [["can_approve", "Can approve decisions"]] as const;
const EXTERNAL_RIGHTS = [
  ["can_view_prices", "Can see prices"],
  ["can_view_budget", "Can see the budget"],
  ["can_view_orders", "Can see orders"],
] as const;

const ROLES: Role[] = ["builder", "viewer", "editor", "owner"];

/** The last moment of a calendar day, in the browser's time zone. */
const endOfDay = (day: string) => new Date(`${day}T23:59:59`).toISOString();

/** Local calendar day of a timestamp, for a date field. */
function dayOf(iso: string): string {
  const date = new Date(iso);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export interface AccessBody {
  role: Role;
  can_approve: boolean;
  can_view_prices: boolean;
  can_view_budget: boolean;
  can_view_orders: boolean;
  require_mfa: boolean;
  expires_at: string | null;
}

/** Role, extra rights and end date; with an email address for an invitation. */
export function MemberAccessForm({
  member,
  submitLabel,
  failure,
  onSubmit,
}: {
  /** Change this member; without one the form is an invitation. */
  member?: Membership;
  submitLabel: string;
  failure: string;
  onSubmit: (body: AccessBody, email: string) => Promise<void>;
}) {
  const { error, submit } = useSubmit(failure);
  const {
    register,
    handleSubmit,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<InviteValues>({
    resolver: zodResolver(member ? changeMemberSchema : inviteSchema) as never,
    defaultValues: {
      email: "",
      role: member?.role ?? "builder",
      can_approve: member?.can_approve ?? false,
      can_view_prices: member?.can_view_prices ?? false,
      can_view_budget: member?.can_view_budget ?? false,
      can_view_orders: member?.can_view_orders ?? false,
      require_mfa: member?.require_mfa ?? false,
    },
  });
  // eslint-disable-next-line react-hooks/incompatible-library -- react-hook-form
  const role = watch("role");
  const [until, setUntil] = useState(member?.expires_at ? "date" : "none");
  const [day, setDay] = useState(member?.expires_at ? dayOf(member.expires_at) : "");
  const rights =
    role === "editor" ? EDITOR_RIGHTS : role === "owner" ? [] : EXTERNAL_RIGHTS;

  function chooseRole(next: Role) {
    setValue("role", next);
    // Rights that do not fit the new role are not carried over.
    if (next !== "editor") setValue("can_approve", false);
    if (next !== "builder" && next !== "viewer") {
      for (const [name] of EXTERNAL_RIGHTS) setValue(name, false);
    }
  }

  function expiresAt(): string | null {
    if (until === "none") return null;
    if (until !== "date") return endOfDay(daysFromToday(Number(until)));
    if (!day) return null;
    // An unchanged day keeps its exact time.
    if (member?.expires_at && dayOf(member.expires_at) === day) return member.expires_at;
    return endOfDay(day);
  }

  const save = (values: InviteValues) =>
    submit(() =>
      onSubmit(
        {
          role: values.role,
          can_approve: values.can_approve ?? false,
          can_view_prices: values.can_view_prices ?? false,
          can_view_budget: values.can_view_budget ?? false,
          can_view_orders: values.can_view_orders ?? false,
          require_mfa: values.require_mfa ?? false,
          expires_at: expiresAt(),
        },
        values.email?.trim() ?? "",
      ),
    );

  return (
    <form className="space-y-5" noValidate onSubmit={handleSubmit(save)}>
      {member ? null : (
        <Field id="invite-email" label="Email address" error={errors.email?.message}>
          <Input type="email" autoComplete="off" {...register("email")} />
        </Field>
      )}
      <ChipGroup
        label="Role"
        options={ROLES.map((value) => ({ value, label: ROLE_LABELS[value] }))}
        value={role}
        onChange={(value) => chooseRole(value as Role)}
        hint={ROLE_SUMMARY[role]}
      />
      {rights.length > 0 ? (
        <fieldset>
          <legend className="text-secondary font-medium text-ink">Extra access</legend>
          {rights.map(([name, label]) => (
            <label
              key={name}
              className="flex min-h-11 items-center gap-2 text-secondary text-ink"
            >
              <input
                type="checkbox"
                className="h-5 w-5 accent-blueprint"
                {...register(name)}
              />
              {label}
            </label>
          ))}
        </fieldset>
      ) : null}
      <label className="flex min-h-11 items-start gap-2 text-secondary text-ink">
        <input
          type="checkbox"
          className="mt-0.5 h-5 w-5 shrink-0 accent-blueprint"
          {...register("require_mfa")}
        />
        <span>
          Must use two-factor authentication
          <span className="block text-slate">
            This project stays closed to them until they set it up.
          </span>
        </span>
      </label>
      <ChipGroup
        label="Access ends"
        options={[
          { value: "none", label: "Never" },
          { value: "30", label: "After 30 days" },
          { value: "90", label: "After 90 days" },
          { value: "date", label: "On a date" },
        ]}
        value={until}
        onChange={setUntil}
      />
      {until === "date" ? (
        <Field id="access-until" label="Last day">
          <Input
            type="date"
            required
            min={todayIso()}
            value={day}
            onChange={(event) => setDay(event.target.value)}
          />
        </Field>
      ) : null}
      <FormFooter
        error={until === "date" && !day ? "Choose the last day of access." : error}
        label={submitLabel}
        pending={isSubmitting || (until === "date" && !day)}
      />
    </form>
  );
}
