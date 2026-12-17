import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-2xl p-6">
      <h1 className="text-2xl font-semibold">Renovation Manager</h1>
      <p className="mt-2 text-sm">
        Plan rooms, compare renovation products and track store visits.{" "}
        <Link className="underline" href="/projects">
          Your projects
        </Link>
      </p>
    </main>
  );
}
