"use client";

import { ChevronRight } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { useMe } from "@/components/auth-guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/disclosure";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { PageHeader } from "@/components/ui/page-header";
import { Progress } from "@/components/ui/progress";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { ProjectEntryLink } from "@/features/navigation";
import { readPreferences } from "@/features/navigation/storage";
import {
  apiErrorMessage,
  ROLE_LABELS,
  useProjects,
  type Project,
} from "@/features/projects";
import { useDashboard } from "@/features/requirements";

import { NewProjectSheet } from "./new-project-sheet";

const SEARCH_FROM = 7;

const rowLinkClassName =
  "after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:rounded-card focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-blueprint";

/** The project opened last on this device, with how much is decided. */
function ContinueCard({ project }: { project: Project }) {
  const { data } = useDashboard(project.id);
  const rows = data?.by_room ?? [];
  const total = rows.reduce((sum, row) => sum + row.total, 0);
  const decided = rows.reduce((sum, row) => sum + row.decided, 0);
  const waiting = rows.reduce((sum, row) => sum + row.needs_decision, 0);
  return (
    <Card className="relative hover:bg-plaster">
      <p className="text-secondary text-slate">Continue with</p>
      <div className="mt-1 flex items-center justify-between gap-3">
        <h2 className="min-w-0 text-section-title font-[620] text-ink">
          <ProjectEntryLink projectId={project.id} className={rowLinkClassName}>
            {project.name}
          </ProjectEntryLink>
        </h2>
        <ChevronRight
          aria-hidden="true"
          className="h-5 w-5 shrink-0 text-slate"
          strokeWidth={1.75}
        />
      </div>
      {total > 0 ? (
        <>
          <Progress
            className="mt-3"
            label="Items decided"
            value={decided}
            max={total}
          />
          {waiting > 0 ? (
            <p className="mt-2 text-secondary font-medium text-rust">
              {waiting} {waiting === 1 ? "item needs" : "items need"} a decision
            </p>
          ) : null}
        </>
      ) : null}
    </Card>
  );
}

function ProjectRows({ projects }: { projects: Project[] }) {
  return (
    <RowGroup>
      {projects.map((project) => (
        <ListRow
          key={project.id}
          className="relative hover:bg-plaster"
          title={
            <ProjectEntryLink
              projectId={project.id}
              className={rowLinkClassName}
            >
              {project.name}
            </ProjectEntryLink>
          }
          subtitle={project.description || project.address || undefined}
          trailing={
            <>
              {project.my_role ? (
                <Badge>{ROLE_LABELS[project.my_role]}</Badge>
              ) : null}
              <ChevronRight
                aria-hidden="true"
                className="h-5 w-5 text-slate"
                strokeWidth={1.75}
              />
            </>
          }
        />
      ))}
    </RowGroup>
  );
}

export function ProjectsHome() {
  const router = useRouter();
  const createRequested = useSearchParams()?.get("new") === "1";
  const { data: me } = useMe();
  const { data, isLoading, error } = useProjects();
  const [creating, setCreating] = useState(false);
  const [search, setSearch] = useState("");
  const canCreate = Boolean(me?.can_create_projects);

  const all = data?.results ?? [];
  const active = all.filter((project) => project.status !== "archived");
  const archived = all.filter((project) => project.status === "archived");
  const lastId = readPreferences(me?.id).lastProjectId;
  const last =
    active.length > 1 ? active.find((project) => project.id === lastId) : null;
  const query = search.trim().toLowerCase();
  const shown = active.filter((project) =>
    query
      ? [project.name, project.address, project.description].some((text) =>
          text?.toLowerCase().includes(query),
        )
      : project !== last,
  );

  const newProjectButton = (
    <Button onClick={() => setCreating(true)}>
      {active.length > 0 ? "New project" : "Create your first project"}
    </Button>
  );

  return (
    <div className="mx-auto w-full max-w-narrow space-y-5">
      <PageHeader
        title="Your projects"
        actions={canCreate && active.length > 0 ? newProjectButton : undefined}
      />
      {isLoading ? (
        <LoadingState label="Loading your projects…" />
      ) : error ? (
        <ErrorState
          message={apiErrorMessage(error, "Could not load your projects.")}
        />
      ) : active.length === 0 ? (
        canCreate ? (
          <EmptyState
            title="Welcome"
            message="A project holds the rooms you are renovating, what each one needs, and what you decide to buy."
            action={newProjectButton}
          />
        ) : (
          <EmptyState message="You have not been added to a project yet. Ask the project owner for an invitation link." />
        )
      ) : (
        <>
          {last && !query ? <ContinueCard key={last.id} project={last} /> : null}
          {active.length >= SEARCH_FROM ? (
            <Field id="project-search" label="Find a project">
              <Input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </Field>
          ) : null}
          {shown.length > 0 ? (
            <ProjectRows projects={shown} />
          ) : (
            <EmptyState message="No project matches your search." />
          )}
        </>
      )}
      {archived.length > 0 ? (
        <Disclosure title="Archived projects" count={archived.length}>
          <ProjectRows projects={archived} />
        </Disclosure>
      ) : null}
      {canCreate ? (
        <NewProjectSheet
          open={creating || createRequested}
          onOpenChange={(open) => {
            setCreating(open);
            if (!open && createRequested) router.replace("/projects");
          }}
        />
      ) : null}
    </div>
  );
}
