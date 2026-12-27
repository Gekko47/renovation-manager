import { ITEM_KINDS, itemKind } from "@/lib/ui/item-types";
import { cn } from "@/lib/utils";

/** The icon of an item type. The type's name always stands beside it as text. */
export function TypeIcon({
  kind,
  className,
}: {
  kind: string | null | undefined;
  className?: string;
}) {
  const Icon = ITEM_KINDS[itemKind(kind)].icon;
  return (
    <Icon
      aria-hidden="true"
      data-kind={itemKind(kind)}
      className={cn("h-5 w-5 shrink-0", className)}
      strokeWidth={1.75}
    />
  );
}

/** The icon on a small sample of the room's colour. */
export function TypeChip({
  kind,
  className,
}: {
  kind: string | null | undefined;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-field bg-swatch-chalk text-ink",
        className,
      )}
    >
      <TypeIcon kind={kind} />
    </span>
  );
}
