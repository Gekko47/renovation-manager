import Link from "next/link";

import { DesignGalleryGate } from "@/components/design-gallery-gate";

export default function HomePage() {
  return (
    <DesignGalleryGate>
      <main className="mx-auto max-w-2xl p-6">
        <h1 className="text-page-title font-[650] [font-stretch:112%]">Renovation Manager</h1>
        <p className="mt-2 text-body">
          Plan rooms, compare renovation products and track store visits.{" "}
          <Link className="font-medium text-blueprint underline" href="/projects">
            Your projects
          </Link>
        </p>
      </main>
    </DesignGalleryGate>
  );
}
