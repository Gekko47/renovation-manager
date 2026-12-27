import { Check } from "lucide-react";

import { TypeIcon } from "@/components/ui/type-icon";
import { contentUrl } from "@/features/media/api";
import { cn } from "@/lib/utils";

/** The photo of an item, or its type on the colour of the room. */
export function ItemPicture({
  projectId,
  assetId,
  kind,
  swatch,
  chosen = false,
  badge = true,
  variant = "thumb",
  className,
}: {
  projectId: string;
  assetId: string | null;
  kind: string | null | undefined;
  /** Colour class of the room. */
  swatch: string;
  chosen?: boolean;
  /** Show the type on the photo; off where the type stands beside it. */
  badge?: boolean;
  variant?: "thumb" | "display";
  className?: string;
}) {
  return (
    <span
      className={cn(
        "relative block shrink-0 overflow-hidden rounded-card",
        swatch,
        className,
      )}
    >
      {assetId ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element -- authorised private content via proxy */}
          <img
            src={contentUrl(projectId, assetId, variant)}
            alt=""
            className="absolute inset-0 h-full w-full object-cover"
            loading="lazy"
          />
          {badge ? (
            <span className="absolute bottom-2 left-2 flex h-9 w-9 items-center justify-center rounded-field bg-surface text-ink">
              <TypeIcon kind={kind} />
            </span>
          ) : null}
        </>
      ) : (
        <span className="absolute inset-0 flex items-center justify-center text-ink">
          <TypeIcon kind={kind} className={badge ? "h-11 w-11" : "h-6 w-6"} />
        </span>
      )}
      {chosen ? (
        <span className="absolute right-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-sage text-surface">
          <Check aria-hidden="true" className="h-4 w-4" strokeWidth={3} />
        </span>
      ) : null}
    </span>
  );
}
