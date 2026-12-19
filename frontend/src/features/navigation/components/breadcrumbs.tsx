"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

import { displayBreadcrumbs } from "../breadcrumbs";
import { useBreadcrumbs } from "../hooks";

/**
 * Trail of where you are, in the form
 * `Projects › Hillside House › Rooms › Kitchen`. The last crumb is plain text
 * with aria-current="page"; phones show a single `← Parent` link.
 */
export function Breadcrumbs() {
  const crumbs = useBreadcrumbs();
  if (crumbs.length === 0) return null;
  const visible = displayBreadcrumbs(crumbs);
  const parent = crumbs.length > 1 ? crumbs[crumbs.length - 2] : null;

  return (
    <>
      <nav aria-label="Breadcrumb" className="hidden min-w-0 md:block">
        <ol className="flex min-w-0 items-center gap-1 text-secondary text-slate">
          {visible.map((item, index) => {
            const isLast = index === visible.length - 1;
            if ("ellipsis" in item) {
              return (
                <li
                  key="ellipsis"
                  aria-hidden="true"
                  className="px-1 text-slate"
                >
                  …
                </li>
              );
            }
            return (
              <li
                key={`${item.label}-${index}`}
                className="flex min-w-0 items-center gap-1"
              >
                {index > 0 ? (
                  <span aria-hidden="true" className="text-slate">
                    /
                  </span>
                ) : null}
                {isLast ? (
                  <span
                    aria-current="page"
                    className="truncate font-medium text-ink"
                  >
                    {item.label}
                  </span>
                ) : item.href ? (
                  <Link
                    href={item.href}
                    className="truncate rounded-field hover:text-ink hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
                  >
                    {item.label}
                  </Link>
                ) : (
                  <span className="truncate text-slate">{item.label}</span>
                )}
              </li>
            );
          })}
        </ol>
      </nav>
      <div className="flex min-w-0 items-center md:hidden">
        {parent?.href ? (
          <Link
            href={parent.href}
            className="inline-flex min-h-11 min-w-0 items-center gap-1 rounded-field px-1 text-secondary font-medium text-blueprint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          >
            <ArrowLeft
              aria-hidden="true"
              className="h-5 w-5 shrink-0"
              strokeWidth={1.75}
            />
            <span className="truncate">{parent.label}</span>
          </Link>
        ) : (
          <span
            aria-current="page"
            className={cn(
              "truncate text-secondary font-medium text-ink",
            )}
          >
            {crumbs[crumbs.length - 1]?.label}
          </span>
        )}
      </div>
    </>
  );
}
