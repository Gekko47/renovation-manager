"use client";

import { useId } from "react";

import { cn } from "@/lib/utils";

export interface ChipOption {
  value: string;
  label: string;
  description?: string;
}

interface ChipGroupBaseProps {
  label: string;
  options: ChipOption[];
  name?: string;
  hint?: string;
  error?: string;
  disabled?: boolean;
  className?: string;
}

type SingleChipGroupProps = ChipGroupBaseProps & {
  multiple?: false;
  value: string;
  onChange: (value: string) => void;
};

type MultiChipGroupProps = ChipGroupBaseProps & {
  multiple: true;
  values: string[];
  onChange: (values: string[]) => void;
};

export type ChipGroupProps = SingleChipGroupProps | MultiChipGroupProps;

/** Single (radio) or multi (checkbox) chip group; native inputs keep keyboard semantics. */
export function ChipGroup(props: ChipGroupProps) {
  const {
    label,
    options,
    name,
    hint,
    error,
    disabled = false,
    className,
  } = props;
  const autoId = useId();
  const groupName = name ?? `chip-group-${autoId}`;
  const hintId = hint ? `${groupName}-hint` : undefined;
  const errorId = error ? `${groupName}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <fieldset
      className={cn("space-y-1.5", className)}
      aria-describedby={describedBy}
      disabled={disabled}
    >
      <legend className="text-secondary font-medium text-ink">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => {
          const checked = props.multiple
            ? props.values.includes(option.value)
            : props.value === option.value;
          const toggle = () => {
            if (props.multiple) {
              props.onChange(
                checked
                  ? props.values.filter((value) => value !== option.value)
                  : [...props.values, option.value],
              );
            } else {
              props.onChange(option.value);
            }
          };
          return (
            <label
              key={option.value}
              className={cn(
                "inline-flex min-h-11 cursor-pointer select-none items-center gap-2 rounded-chip border px-3 py-2 text-secondary transition-colors duration-150 ease-out has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blueprint motion-reduce:transition-none",
                checked
                  ? "border-blueprint bg-blueprint-tint font-medium text-blueprint"
                  : "border-edge bg-surface text-ink hover:bg-plaster",
                disabled && "cursor-not-allowed opacity-60",
              )}
            >
              <input
                type={props.multiple ? "checkbox" : "radio"}
                name={props.multiple ? `${groupName}-${option.value}` : groupName}
                value={option.value}
                checked={checked}
                onChange={toggle}
                disabled={disabled}
                className="sr-only"
              />
              <span>{option.label}</span>
              {option.description ? (
                <span className="text-caption text-slate">
                  {option.description}
                </span>
              ) : null}
            </label>
          );
        })}
      </div>
      {hint && hintId ? (
        <p id={hintId} className="text-secondary text-slate">
          {hint}
        </p>
      ) : null}
      {error && errorId ? (
        <p id={errorId} className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
