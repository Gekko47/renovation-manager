import {
  Ban,
  Check,
  CheckCircle2,
  Circle,
  CircleAlert,
  Layers,
  ListChecks,
  PackageCheck,
  PackageOpen,
  Pause,
  Search,
  ShoppingCart,
  Truck,
  type LucideIcon,
} from "lucide-react";

import {
  OPTION_STATUS_TONES,
  REQUIREMENT_STATUS_TONES,
  type OptionStatusValue,
  type RequirementStatusValue,
  type StatusIcon,
} from "@/lib/ui/tone";
import { cn } from "@/lib/utils";

const STATUS_ICONS: Record<StatusIcon, LucideIcon> = {
  circle: Circle,
  search: Search,
  layers: Layers,
  listChecks: ListChecks,
  alert: CircleAlert,
  checkCircle: CheckCircle2,
  cart: ShoppingCart,
  truck: Truck,
  packageOpen: PackageOpen,
  packageCheck: PackageCheck,
  check: Check,
  pause: Pause,
  ban: Ban,
};

type StatusChipProps = {
  className?: string;
} & (
  | { kind?: "requirement"; status: RequirementStatusValue }
  | { kind: "option"; status: OptionStatusValue }
);

function capitalizeStatus(status: string): string {
  return status
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

/** Text + icon status chip (never colour alone). */
export function StatusChip({
  kind = "requirement",
  status,
  className,
}: StatusChipProps) {
  const tone =
    kind === "option"
      ? OPTION_STATUS_TONES[status as OptionStatusValue]
      : REQUIREMENT_STATUS_TONES[status as RequirementStatusValue];
  if (!tone) {
    return (
      <span
        className={cn(
          "inline-flex items-center rounded-chip border border-edge bg-surface px-2 py-0.5 text-caption font-medium text-slate",
          className,
        )}
      >
        {capitalizeStatus(String(status))}
      </span>
    );
  }
  const Icon = STATUS_ICONS[tone.icon];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-chip px-2 py-0.5 text-caption font-medium",
        tone.className,
        className,
      )}
    >
      <Icon aria-hidden="true" className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
      <span className={tone.strike ? "line-through" : undefined}>
        {tone.label}
      </span>
    </span>
  );
}
