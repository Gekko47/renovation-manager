"use client";

import { Plus } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useAdd } from "@/features/capture/add-context";

import { canAdd, type NavMembership } from "../nav.config";

/**
 * The one Add button. It opens the Add sheet with the room or item of the page
 * already chosen. Members who cannot add anything do not see it.
 */
export function AddButton({
  membership,
  large = false,
}: {
  membership: NavMembership | null | undefined;
  /** The round button in the phone's bottom bar. */
  large?: boolean;
}) {
  const openAdd = useAdd();
  if (!canAdd(membership)) return null;
  if (large)
    return (
      <Button
        variant="add"
        iconOnly
        aria-label="Add"
        className="h-13 w-13"
        onClick={() => openAdd()}
      >
        <Plus aria-hidden="true" className="h-7 w-7" strokeWidth={1.75} />
      </Button>
    );
  return (
    <Button variant="add" size="compact" onClick={() => openAdd()}>
      <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
      Add
    </Button>
  );
}
