"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Check, ChevronDown, X } from "lucide-react";
import { Fragment, useId, useMemo, useRef, useState, type ReactNode } from "react";

import { controlClassName } from "./input";
import { cn } from "@/lib/utils";

export interface ComboboxOption {
  value: string;
  label: string;
  description?: string;
  icon?: ReactNode;
  /** Options with the same group stand together under this heading. */
  group?: string;
}

export interface ComboboxProps {
  id?: string;
  label: string;
  options: ComboboxOption[];
  value: string;
  onValueChange: (value: string) => void;
  placeholder?: string;
  searchPlaceholder?: string;
  hint?: string;
  error?: string;
  disabled?: boolean;
  className?: string;
  name?: string;
  /** A last entry that changes the list instead of choosing something. */
  more?: { label: string; onSelect: () => void };
  /** Set both to open the list from outside, such as after the field before it. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

/**
 * Searchable select. Opens a bottom sheet under 768px and a centred dialog
 * above it; the search input uses ARIA combobox/listbox semantics.
 */
export function Combobox({
  id,
  label,
  options,
  value,
  onValueChange,
  placeholder = "Select…",
  searchPlaceholder = "Search…",
  hint,
  error,
  disabled = false,
  className,
  name,
  more,
  open: openFromOutside,
  onOpenChange,
}: ComboboxProps) {
  const autoId = useId().replace(/:/g, "");
  const fieldId = id ?? `combobox-${autoId}`;
  const searchId = `${fieldId}-search`;
  const listboxId = `${fieldId}-listbox`;
  const hintId = hint ? `${fieldId}-hint` : undefined;
  const errorId = error ? `${fieldId}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  const [openHere, setOpenHere] = useState(false);
  const open = openFromOutside ?? openHere;
  const setOpen = (next: boolean) => {
    setOpenHere(next);
    onOpenChange?.(next);
  };
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const selected = options.find((option) => option.value === value);
  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return options;
    return options.filter(
      (option) =>
        option.label.toLowerCase().includes(normalized) ||
        option.description?.toLowerCase().includes(normalized),
    );
  }, [options, query]);

  const activeOption = filtered[activeIndex];
  const activeId = activeOption ? `${fieldId}-option-${activeIndex}` : undefined;

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    if (next) {
      setQuery("");
      const index = options.findIndex((option) => option.value === value);
      setActiveIndex(index >= 0 ? index : 0);
    }
  };

  const selectOption = (option: ComboboxOption) => {
    onValueChange(option.value);
    setOpen(false);
  };

  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={fieldId} className="block text-secondary font-medium text-ink">
        {label}
      </label>
      <DialogPrimitive.Root open={open} onOpenChange={handleOpenChange}>
        <DialogPrimitive.Trigger asChild>
          <button
            id={fieldId}
            type="button"
            disabled={disabled}
            aria-haspopup="dialog"
            aria-expanded={open}
            aria-describedby={describedBy}
            className={cn(
              controlClassName,
              "items-center justify-between text-left",
              error && "border-danger",
              disabled && "cursor-not-allowed opacity-60",
            )}
          >
            <span className="flex min-w-0 items-center gap-3">
              {selected?.icon}
              <span className={cn("truncate", !selected && "text-slate")}>
                {selected?.label ?? placeholder}
              </span>
            </span>
            <ChevronDown
              aria-hidden="true"
              className="h-5 w-5 shrink-0 text-slate"
              strokeWidth={1.75}
            />
          </button>
        </DialogPrimitive.Trigger>
        {name ? <input type="hidden" name={name} value={value} /> : null}
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-ink/40 motion-safe:animate-menu-in" />
          <DialogPrimitive.Content
            data-variant="sheet"
            onOpenAutoFocus={(event) => {
              event.preventDefault();
              inputRef.current?.focus();
            }}
            className="fixed inset-x-0 bottom-0 z-50 max-h-[90dvh] w-full overflow-y-auto rounded-t-sheet border-t border-line bg-surface p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] shadow-sheet focus:outline-none motion-safe:animate-sheet-in md:inset-x-auto md:bottom-auto md:left-1/2 md:top-1/2 md:w-[min(32rem,calc(100%-2rem))] md:-translate-x-1/2 md:-translate-y-1/2 md:rounded-card md:border md:border-line"
          >
            <div className="flex items-center justify-between gap-2">
              <DialogPrimitive.Title className="text-section-title font-[620] [font-stretch:106%] text-ink">
                {label}
              </DialogPrimitive.Title>
              <DialogPrimitive.Close
                aria-label="Close"
                className="inline-flex h-11 w-11 items-center justify-center rounded-field text-slate hover:bg-blueprint-tint hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
              >
                <X aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              </DialogPrimitive.Close>
            </div>
            <DialogPrimitive.Description className="sr-only">
              Search and choose a {label.toLowerCase()}.
            </DialogPrimitive.Description>
            <label htmlFor={searchId} className="sr-only">
              {searchPlaceholder}
            </label>
            <input
              ref={inputRef}
              id={searchId}
              type="text"
              role="combobox"
              aria-expanded="true"
              aria-controls={listboxId}
              aria-autocomplete="list"
              aria-activedescendant={activeId}
              placeholder={searchPlaceholder}
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setActiveIndex(0);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowDown") {
                  event.preventDefault();
                  setActiveIndex((index) =>
                    Math.min(index + 1, Math.max(filtered.length - 1, 0)),
                  );
                } else if (event.key === "ArrowUp") {
                  event.preventDefault();
                  setActiveIndex((index) => Math.max(index - 1, 0));
                } else if (event.key === "Enter" && activeOption) {
                  event.preventDefault();
                  selectOption(activeOption);
                }
              }}
              className={cn(controlClassName, "mt-3")}
            />
            {filtered.length > 0 ? (
              <ul
                id={listboxId}
                role="listbox"
                aria-label={label}
                className="mt-2 max-h-[45dvh] overflow-y-auto rounded-field border border-line bg-surface"
              >
                {filtered.map((option, index) => {
                  const isSelected = option.value === value;
                  const isActive = index === activeIndex;
                  return (
                    <Fragment key={option.value}>
                      {option.group && option.group !== filtered[index - 1]?.group ? (
                        <li
                          role="presentation"
                          className="px-3 pb-1 pt-3 text-caption font-medium text-slate"
                        >
                          {option.group}
                        </li>
                      ) : null}
                      <li
                        id={`${fieldId}-option-${index}`}
                        role="option"
                        aria-selected={isSelected}
                        className={cn(
                          "flex min-h-11 cursor-pointer items-center gap-2 px-3 py-2 text-secondary",
                          isActive
                            ? "bg-blueprint-tint text-blueprint"
                            : "text-ink hover:bg-plaster",
                        )}
                        onMouseEnter={() => setActiveIndex(index)}
                        onMouseDown={(event) => {
                          event.preventDefault();
                          selectOption(option);
                        }}
                      >
                        {option.icon}
                        <span className="min-w-0 flex-1">
                          <span className="block">{option.label}</span>
                          {option.description ? (
                            <span className="block text-caption text-slate">
                              {option.description}
                            </span>
                          ) : null}
                        </span>
                        {isSelected ? (
                          <Check
                            aria-hidden="true"
                            className="h-4 w-4 shrink-0"
                            strokeWidth={1.75}
                          />
                        ) : null}
                      </li>
                    </Fragment>
                  );
                })}
              </ul>
            ) : (
              <p role="status" className="mt-3 text-secondary text-slate">
                No matches.
              </p>
            )}
            {more ? (
              <button
                type="button"
                onClick={() => {
                  more.onSelect();
                  inputRef.current?.focus();
                }}
                className="mt-2 inline-flex min-h-11 items-center rounded-field px-3 text-secondary font-medium text-blueprint hover:bg-blueprint-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
              >
                {more.label}
              </button>
            ) : null}
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>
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
    </div>
  );
}
