import { getRoomSwatch, type RoomTypeValue } from "@/lib/ui/tone";
import { cn } from "@/lib/utils";

interface SwatchProps {
  roomType: RoomTypeValue;
  label?: string;
  className?: string;
}

/** Paint-chart chip derived from RoomType; ink text stays high contrast. */
export function Swatch({ roomType, label, className }: SwatchProps) {
  const swatch = getRoomSwatch(roomType);
  return (
    <span
      data-swatch={roomType}
      className={cn(
        "inline-flex items-center rounded-chip px-2.5 py-1 text-caption font-medium text-ink",
        swatch.className,
        className,
      )}
    >
      {label ?? swatch.label}
    </span>
  );
}
