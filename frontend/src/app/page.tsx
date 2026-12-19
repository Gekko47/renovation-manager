"use client";

import { useSyncExternalStore } from "react";

import {
  DesignGalleryGate,
  isDesignGalleryEnabled,
  isDesignGalleryRequested,
} from "@/components/design-gallery-gate";
import { HomeRedirect } from "@/components/home-redirect";

const subscribeNoop = () => () => {};
const getClientSnapshot = () => true;
const getServerSnapshot = () => false;

export default function HomePage() {
  // Gallery builds stay route-less at `/?design-gallery=1`; the redirect must
  // not mount useMe there (signed-out gallery would otherwise hit /auth/me).
  const hydrated = useSyncExternalStore(
    subscribeNoop,
    getClientSnapshot,
    getServerSnapshot,
  );

  if (!hydrated) {
    return (
      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto flex min-h-screen max-w-md flex-col justify-center p-4 focus:outline-none"
      >
        <p role="status" className="text-secondary text-slate">
          Loading…
        </p>
      </main>
    );
  }

  const gallery =
    isDesignGalleryEnabled() &&
    isDesignGalleryRequested(window.location.search);
  if (gallery) {
    return <DesignGalleryGate>{null}</DesignGalleryGate>;
  }
  return (
    <DesignGalleryGate>
      <HomeRedirect />
    </DesignGalleryGate>
  );
}
