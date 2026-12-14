"use client";

import { AuthGuard } from "@/components/auth-guard";
import { CreateProjectForm, ProjectsList } from "@/features/projects";

export default function ProjectsPage() {
  return (
    <AuthGuard>
      <main className="mx-auto max-w-3xl space-y-4 p-4 sm:p-6">
        <h1 className="text-2xl font-semibold">Your projects</h1>
        <ProjectsList />
        <CreateProjectForm />
      </main>
    </AuthGuard>
  );
}
