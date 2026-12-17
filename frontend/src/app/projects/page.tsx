"use client";

import { AuthGuard } from "@/components/auth-guard";
import { CreateProjectForm, ProjectsList } from "@/features/projects";

export default function ProjectsPage() {
  return (
    <AuthGuard>
      <main className="mx-auto max-w-5xl space-y-6 px-5 py-8 sm:px-8 sm:py-12">
        <header className="border-b border-neutral-200 pb-5">
          <p className="text-sm font-medium text-emerald-900">
            Renovation Manager
          </p>
          <h1 className="mt-2 text-3xl font-medium">Your projects</h1>
          <p className="mt-2 text-sm text-neutral-600">
            Choose a project to continue planning room by room
          </p>
        </header>
        <ProjectsList />
        <CreateProjectForm />
      </main>
    </AuthGuard>
  );
}
