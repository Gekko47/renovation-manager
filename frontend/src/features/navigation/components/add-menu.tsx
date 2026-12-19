"use client";

import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuTrigger,
} from "@/components/ui/menu";
import { Sheet } from "@/components/ui/sheet";

import { buildAddMenuItems, type NavMembership } from "../nav.config";

/**
 * Capability-filtered add menu. External members (builder/viewer) are a no-op:
 * no trigger, no items and no requests. Entries currently open the existing
 * create destination as the U2 temporary compatible path; U4/U5/U7 replace the
 * selection with the shared QuickAdd pop-ups.
 */
export function AddMenu({
  projectId,
  membership,
  presentation = "menu",
}: {
  projectId: string;
  membership: NavMembership | null | undefined;
  presentation?: "menu" | "sheet";
}) {
  const router = useRouter();
  const [sheetOpen, setSheetOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const items = buildAddMenuItems(membership);
  if (items.length === 0) return null;

  function open(item: (typeof items)[number]) {
    setSheetOpen(false);
    router.push(item.href(projectId));
  }

  if (presentation === "sheet") {
    return (
      <>
        <Button
          ref={triggerRef}
          variant="add"
          iconOnly
          aria-label="Add"
          onClick={() => setSheetOpen(true)}
        >
          <Plus aria-hidden="true" className="h-6 w-6" strokeWidth={1.75} />
        </Button>
        <Sheet
          open={sheetOpen}
          onOpenChange={setSheetOpen}
          title="Add"
          description="Choose what to add to this project."
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            triggerRef.current?.focus();
          }}
        >
          <ul className="space-y-2">
            {items.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.id}>
                  <Button
                    variant="secondary"
                    className="w-full justify-start"
                    onClick={() => open(item)}
                  >
                    <Icon
                      aria-hidden="true"
                      className="h-5 w-5"
                      strokeWidth={1.75}
                    />
                    {item.label}
                  </Button>
                </li>
              );
            })}
          </ul>
        </Sheet>
      </>
    );
  }

  return (
    <Menu>
      <MenuTrigger asChild>
        <Button variant="add" size="compact" aria-label="Add">
          <Plus aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
          <span>Add</span>
        </Button>
      </MenuTrigger>
      <MenuContent align="end" className="w-56">
        <MenuLabel>Add</MenuLabel>
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <MenuItem key={item.id} onSelect={() => open(item)}>
              <Icon aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
              {item.label}
            </MenuItem>
          );
        })}
      </MenuContent>
    </Menu>
  );
}
