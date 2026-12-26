"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Folder } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useMe } from "@/components/auth-guard";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuSeparator,
  MenuTrigger,
} from "@/components/ui/menu";
import { cn } from "@/lib/utils";

import { fetchProjectList, navigationProjectKeys } from "../api";
import { useOpenProject } from "../hooks";

export function ProjectSwitcher({
  projectId,
  projectName,
  collapsed = false,
}: {
  projectId?: string | null;
  projectName?: string | null;
  collapsed?: boolean;
}) {
  const router = useRouter();
  const { data: me } = useMe();
  const openProject = useOpenProject(me?.id ?? null);
  const [open, setOpen] = useState(false);
  const projectsQuery = useQuery({
    queryKey: navigationProjectKeys.list,
    queryFn: fetchProjectList,
    enabled: open,
  });
  const projects = projectsQuery.data?.results ?? [];

  const switcherLabel = projectName ?? (projectId ? "Project" : "Projects");

  return (
    <Menu open={open} onOpenChange={setOpen}>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label={`${switcherLabel} — project switcher`}
          title={collapsed ? switcherLabel : undefined}
          className={cn(
            "flex min-h-11 w-full items-center gap-2 rounded-field border border-line bg-surface px-3 text-secondary font-medium text-ink hover:bg-plaster focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint focus-visible:ring-offset-2 focus-visible:ring-offset-surface",
            collapsed && "justify-center px-0",
          )}
        >
          <Folder
            aria-hidden="true"
            className="h-5 w-5 shrink-0"
            strokeWidth={1.75}
          />
          <span
            className={cn(
              "min-w-0 flex-1 truncate text-left",
              collapsed && "sr-only",
            )}
          >
            {switcherLabel}
          </span>
          {!collapsed ? (
            <ChevronDown
              aria-hidden="true"
              className="h-4 w-4 shrink-0 text-slate"
              strokeWidth={1.75}
            />
          ) : null}
        </button>
      </MenuTrigger>
      <MenuContent align="start" className="w-64">
        <MenuLabel>Projects</MenuLabel>
        {projects.map((project) => (
          <MenuItem
            key={project.id}
            onSelect={() => {
              setOpen(false);
              void openProject(project.id);
            }}
          >
            <span className="truncate">{project.name}</span>
          </MenuItem>
        ))}
        {projectsQuery.isLoading ? (
          <MenuItem disabled>Loading projects…</MenuItem>
        ) : null}
        <MenuSeparator />
        <MenuItem
          onSelect={() => {
            setOpen(false);
            router.push("/projects");
          }}
        >
          All projects
        </MenuItem>
        <MenuItem
          onSelect={() => {
            setOpen(false);
            router.push("/projects?new=1");
          }}
        >
          New project
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
