"use client";

import { useState, type InputHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

import { Input } from "./input";

/** Password field with a show/hide switch. */
export function PasswordInput({
  className,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type">) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <Input
        {...props}
        type={shown ? "text" : "password"}
        className={cn("pr-18", className)}
      />
      <button
        type="button"
        onClick={() => setShown((value) => !value)}
        className="absolute inset-y-0 right-0 rounded-field px-4 text-secondary font-medium text-blueprint hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
      >
        {shown ? "Hide " : "Show "}
        <span className="sr-only">password</span>
      </button>
    </div>
  );
}
