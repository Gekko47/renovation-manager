"use client";

import { CreateProjectForm, ProjectsList } from "@/features/projects";

export default function ProjectsPage() {
  return (
    <div className="mx-auto max-w-5xl space-y-6 px-5 py-8 sm:px-8 sm:py-12">
      <header className="border-b border-line pb-5">
        <p className="text-sm font-medium text-blueprint">Renovation Manager</p>
        <h1 className="mt-2 text-page-title font-[650] [font-stretch:112%] text-ink">
          Your projects
        </h1>
        <p className="mt-2 text-sm text-slate">
          Choose a project to continue planning room by room
        </p>
      </header>
      <ProjectsList />
      <CreateProjectForm />
    </div>
  );
}
