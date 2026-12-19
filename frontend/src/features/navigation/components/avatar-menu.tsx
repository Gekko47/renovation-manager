"use client";

import { CircleUser } from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuSeparator,
  MenuTrigger,
} from "@/components/ui/menu";

import type { NavMembership } from "../nav.config";

export function AvatarMenu({
  user,
  membership,
  onSignOut,
}: {
  user?: { display_name?: string | null; email?: string | null } | null;
  membership?: NavMembership | null;
  onSignOut: () => void | Promise<void>;
}) {
  const router = useRouter();
  const role = membership?.role;
  const isExternal = role === "builder" || role === "viewer";

  return (
    <Menu>
      <MenuTrigger asChild>
        <Button
          variant="ghost"
          iconOnly
          aria-label="Account menu"
          className="rounded-full"
        >
          <CircleUser aria-hidden="true" className="h-6 w-6" strokeWidth={1.75} />
        </Button>
      </MenuTrigger>
      <MenuContent align="end" className="w-56">
        <div className="px-3 py-2">
          <p className="truncate text-secondary font-medium text-ink">
            {user?.display_name || user?.email || "Account"}
          </p>
          {user?.email && user?.display_name ? (
            <p className="truncate text-caption text-slate">{user.email}</p>
          ) : null}
          {isExternal && role ? (
            <Badge variant="blueprint" className="mt-1">
              {role}
            </Badge>
          ) : null}
        </div>
        <MenuSeparator />
        <MenuItem
          onSelect={() => {
            router.push("/account");
          }}
        >
          Account settings
        </MenuItem>
        <MenuSeparator />
        <MenuItem
          onSelect={() => {
            void onSignOut();
          }}
        >
          Sign out
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
