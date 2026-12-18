import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

const { getMock } = vi.hoisted(() => ({ getMock: vi.fn() }));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() },
  };
});

import { PhotoGallery, contentUrl, type MediaAsset } from "@/features/media";
import { assetPatchSchema, linkSchema, uploadSchema } from "@/features/media/schemas";

afterEach(() => cleanup());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function asset(overrides: Partial<MediaAsset>): MediaAsset {
  return {
    id: "asset-1",
    project: "project-1",
    kind: "photo",
    label: "Kitchen wall",
    caption: "",
    content_type: "image/jpeg",
    size_bytes: 123,
    width: 8,
    height: 6,
    status: "ready",
    reject_reason: "",
    visibility: "internal",
    uploaded_by: "user-1",
    deleted_at: null,
    purge_after: null,
    links: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  } as MediaAsset;
}

describe("media schemas", () => {
  it("upload requires a label and a known kind", () => {
    expect(uploadSchema.safeParse({ label: "X", kind: "photo" }).success).toBe(true);
    expect(uploadSchema.safeParse({ label: "", kind: "photo" }).success).toBe(false);
    expect(uploadSchema.safeParse({ label: "X", kind: "schedule_export" }).success).toBe(false);
    expect(assetPatchSchema.safeParse({ label: "Y" }).success).toBe(true);
    expect(linkSchema.safeParse({ target_type: "room", target_id: "r1" }).success).toBe(true);
    expect(linkSchema.safeParse({ target_type: "supplier", target_id: "s1" }).success).toBe(true);
    expect(linkSchema.safeParse({ target_type: "bogus", target_id: "r1" }).success).toBe(false);
  });
});

describe("contentUrl", () => {
  it("builds authorised content URLs with variant and download", () => {
    expect(contentUrl("p1", "a1", "thumb")).toBe("/api/v1/projects/p1/assets/a1/content/?variant=thumb");
    expect(contentUrl("p1", "a1", "original", true)).toBe(
      "/api/v1/projects/p1/assets/a1/content/?variant=original&download=1",
    );
  });
});

describe("PhotoGallery", () => {
  it("shows ready, pending and rejected states", () => {
    render(
      <PhotoGallery
        projectId="project-1"
        assets={[
          asset({ id: "a-ready", label: "Ready photo" }),
          asset({ id: "a-pending", label: "Pending photo", status: "pending_scan" }),
          asset({ id: "a-rejected", label: "Bad photo", status: "rejected", reject_reason: "malware" }),
          asset({
            id: "a-processing-failed",
            label: "Failed photo",
            status: "rejected",
            reject_reason: "processing_failed",
          }),
        ]}
      />,
      { wrapper },
    );
    expect(screen.getByText("Ready photo")).toBeTruthy();
    expect(screen.getByText(/Processing…/)).toBeTruthy();
    expect(screen.getByText(/malware detected/)).toBeTruthy();
    expect(screen.getByText(/image processing failed after retries/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Download" })).toBeTruthy();
  });

  it("hides write actions without media.upload capability", () => {
    render(<PhotoGallery projectId="project-1" assets={[asset({})]} canUpload={false} />, { wrapper });
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Share externally" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit label" })).toBeNull();
  });

  it("shows write actions with media.upload capability", () => {
    render(<PhotoGallery projectId="project-1" assets={[asset({})]} canUpload canCatalog />, { wrapper });
    expect(screen.getByRole("button", { name: "Delete" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Share externally" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Edit label" })).toBeTruthy();
  });

  it("renders empty state", () => {
    render(<PhotoGallery projectId="project-1" assets={[]} emptyMessage="Nothing here." />, { wrapper });
    expect(screen.getByText("Nothing here.")).toBeTruthy();
  });
});
