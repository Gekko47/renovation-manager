import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  DesignGalleryGate,
  isDesignGalleryEnabled,
  isDesignGalleryRequested,
} from "@/components/design-gallery-gate";

const ORIGINAL_URL = window.location.href;

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
  window.history.replaceState({}, "", ORIGINAL_URL);
});

describe("Design gallery gate", () => {
  it("is disabled unless NEXT_PUBLIC_DESIGN_GALLERY=1", () => {
    vi.stubEnv("NEXT_PUBLIC_DESIGN_GALLERY", "");
    expect(isDesignGalleryEnabled()).toBe(false);
    vi.stubEnv("NEXT_PUBLIC_DESIGN_GALLERY", "1");
    expect(isDesignGalleryEnabled()).toBe(true);
  });

  it("only requests the gallery with ?design-gallery=1", () => {
    expect(isDesignGalleryRequested("")).toBe(false);
    expect(isDesignGalleryRequested("?design-gallery=0")).toBe(false);
    expect(isDesignGalleryRequested("?design-gallery=1")).toBe(true);
  });

  it("renders existing children when the flag is off", () => {
    vi.stubEnv("NEXT_PUBLIC_DESIGN_GALLERY", "");
    window.history.replaceState({}, "", "/?design-gallery=1");
    render(
      <DesignGalleryGate>
        <p>Home content</p>
      </DesignGalleryGate>,
    );
    expect(screen.getByText("Home content")).toBeTruthy();
  });

  it("renders the gallery when flag and query are set", async () => {
    vi.stubEnv("NEXT_PUBLIC_DESIGN_GALLERY", "1");
    window.history.replaceState({}, "", "/?design-gallery=1");
    render(
      <DesignGalleryGate>
        <p>Home content</p>
      </DesignGalleryGate>,
    );
    expect(
      await screen.findByRole("heading", { level: 1, name: "Design gallery" }),
    ).toBeTruthy();
    // The route-less gallery is a full page and owns the skip-link target.
    const main = document.querySelector("main#main-content");
    expect(main).toBeTruthy();
    expect(main?.getAttribute("tabindex")).toBe("-1");
    expect(screen.queryByText("Home content")).toBeNull();
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Typography" })).toBeTruthy(),
    );
  });
});
