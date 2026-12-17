import { Suspense } from "react";

import { LoginForm } from "@/components/login-form";

export default function LoginPage() {
  return (
    <main className="mx-auto grid min-h-screen max-w-6xl content-center gap-8 px-5 py-12 sm:px-8 lg:grid-cols-[minmax(0,1fr)_26rem] lg:gap-16">
      <section className="flex flex-col justify-center py-4 lg:py-12">
        <p className="text-sm font-medium text-emerald-900">
          Renovation Manager
        </p>
        <h1 className="mt-8 max-w-2xl text-4xl font-medium leading-tight sm:text-5xl">
          Make each room a clear set of choices
        </h1>
        <p className="mt-5 max-w-xl text-base leading-7 text-neutral-600">
          Keep renovation items, product alternatives and store visits together
          as you plan your home.
        </p>
        <p className="mt-8 border-l-2 border-emerald-800 pl-3 text-sm text-neutral-600">
          Rooms <span aria-hidden="true">·</span> Products{" "}
          <span aria-hidden="true">·</span> Store visits
        </p>
      </section>
      <section className="flex items-center">
        <Suspense fallback={<p className="text-sm">Loading sign-in…</p>}>
          <LoginForm />
        </Suspense>
      </section>
    </main>
  );
}
