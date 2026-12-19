import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type PageContainerSize = "narrow" | "standard" | "wide";

const widthClasses: Record<PageContainerSize, string> = {
  narrow: "max-w-narrow",
  standard: "max-w-standard",
  wide: "max-w-wide",
};

interface PageContainerProps {
  size?: PageContainerSize;
  className?: string;
  children: ReactNode;
}

/**
 * Page width wrapper. The single <main id="main-content"> belongs to the app
 * shell (U2); pages use this container inside it.
 */
export function PageContainer({
  size = "standard",
  className,
  children,
}: PageContainerProps) {
  return (
    <div
      data-page-container={size}
      className={cn(
        "mx-auto w-full px-page py-6 md:px-page-md",
        widthClasses[size],
        className,
      )}
    >
      {children}
    </div>
  );
}
