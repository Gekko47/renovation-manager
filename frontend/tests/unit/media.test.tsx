import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

const { getMock, postMock, deleteMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
  deleteMock: vi.fn(),
}));

vi.mock("@/lib/api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/client")>();
  return {
    ...actual,
    api: { GET: getMock, POST: postMock, PATCH: vi.fn(), DELETE: deleteMock },
  };
});

import { AssetUploader, PhotoGallery, contentUrl, type MediaAsset } from "@/features/media";
import { assetPatchSchema, linkSchema, uploadSchema } from "@/features/media/schemas";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

beforeAll(() => {
  // jsdom does not implement <dialog> showModal/close or object URLs.
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
  URL.createObjectURL = () => "blob:preview";
  URL.revokeObjectURL = () => undefined;
});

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
  const open = (name: string) => {
    fireEvent.click(screen.getByRole("button", { name }));
    return within(screen.getByRole("dialog", { name }));
  };

  it("shows ready, processing and rejected photos", () => {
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
    expect(screen.getByText(/Processing…/)).toBeTruthy();
    expect(screen.getByText(/malware detected/)).toBeTruthy();
    expect(screen.getByText(/image processing failed after retries/)).toBeTruthy();
    const link = open("Ready photo").getByRole("link", { name: "Download" });
    expect(link.getAttribute("href")).toContain("a-ready");
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(open("Bad photo").queryByRole("link", { name: "Download" })).toBeNull();
  });

  it("offers only the download without the upload permission", () => {
    render(<PhotoGallery projectId="project-1" assets={[asset({})]} canUpload={false} />, { wrapper });
    const details = open("Kitchen wall");
    expect(details.getByRole("link", { name: "Download" })).toBeTruthy();
    for (const name of ["Delete", "Share", "Rename", "Add"]) {
      expect(details.queryByRole("button", { name })).toBeNull();
    }
    // Whether something is shared is the household's business.
    expect(details.queryByText(/household/)).toBeNull();
  });

  it("asks before sharing and before deleting", () => {
    render(<PhotoGallery projectId="project-1" assets={[asset({})]} canUpload canCatalog />, { wrapper });
    const details = open("Kitchen wall");
    expect(details.getByRole("button", { name: "Rename" })).toBeTruthy();
    fireEvent.click(details.getByRole("button", { name: "Share" }));
    const share = screen.getByRole("dialog", { name: "Share this photo?" });
    fireEvent.click(within(share).getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog", { name: "Delete this photo?" })).toBeTruthy();
    expect(postMock).not.toHaveBeenCalled();
    expect(deleteMock).not.toHaveBeenCalled();
  });

  it("says what a photo belongs to and attaches it to something else", async () => {
    postMock.mockResolvedValue({ data: {}, error: undefined, response: { ok: true, status: 201 } });
    render(
      <PhotoGallery
        projectId="project-1"
        canUpload
        canCatalog
        rooms={[{ id: "room-1", name: "Kitchen" }]}
        requirements={[{ id: "req-1", name: "Worktop" }]}
        assets={[
          asset({
            links: [
              { id: "l1", target_type: "room", target_id: "room-1", sort_order: 0, is_cover: false },
            ] as unknown as MediaAsset["links"],
          }),
        ]}
      />,
      { wrapper },
    );
    const details = open("Kitchen wall");
    expect(details.getByText("Room: Kitchen")).toBeTruthy();
    fireEvent.change(details.getByLabelText("Renovation item"), { target: { value: "req-1" } });
    fireEvent.click(details.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(postMock).toHaveBeenCalledTimes(1));
    expect(postMock.mock.calls[0][1].body).toMatchObject({
      target_type: "requirement",
      target_id: "req-1",
    });
  });

  it("renders empty state", () => {
    render(<PhotoGallery projectId="project-1" assets={[]} emptyMessage="Nothing here." />, { wrapper });
    expect(screen.getByText("Nothing here.")).toBeTruthy();
  });
});

describe("AssetUploader", () => {
  it("needs a photo and starts with its file name", async () => {
    render(<AssetUploader projectId="project-1" />, { wrapper });
    fireEvent.click(screen.getByRole("button", { name: "Add photo" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByText("Choose a photo first.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Choose photo"), {
      target: { files: [new File(["x"], "hall ceiling.png", { type: "image/png" })] },
    });
    await waitFor(() =>
      expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("hall ceiling"),
    );
    expect(screen.queryByText("Choose a photo first.")).toBeNull();
  });
});
