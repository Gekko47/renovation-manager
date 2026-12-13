export default function HomePage() {
  return (
    <main className="mx-auto max-w-2xl p-6">
      <h1 className="text-2xl font-semibold">Renovation Manager</h1>
      <p className="mt-2 text-sm">
        Self-hosted renovation planning.{" "}
        <a className="underline" href="/account">
          Go to your account
        </a>
      </p>
    </main>
  );
}
