import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { ConfirmDialog } from "@/features/projects";

afterEach(() => cleanup());

beforeAll(() => {
  // jsdom does not implement <dialog> showModal/close; stub the open flag only.
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

describe("ConfirmDialog", () => {
  it("gives each instance distinct title/description IDs wired to aria attributes", () => {
    const { container } = render(
      <>
        <ConfirmDialog
          open
          title="Revoke this member's access?"
          description="The member will immediately lose access."
          confirmLabel="Revoke access"
          onConfirm={vi.fn()}
          onCancel={vi.fn()}
        />
        <ConfirmDialog
          open
          title="Revoke this invitation?"
          description="The invitation link will stop working immediately."
          confirmLabel="Revoke invitation"
          onConfirm={vi.fn()}
          onCancel={vi.fn()}
        />
      </>,
    );

    const dialogs = Array.from(container.querySelectorAll("dialog"));
    expect(dialogs).toHaveLength(2);

    const titleIds = dialogs.map((dialog) => dialog.getAttribute("aria-labelledby"));
    const descriptionIds = dialogs.map((dialog) => dialog.getAttribute("aria-describedby"));

    // Distinct, non-empty, and not the old hard-coded IDs.
    for (const id of [...titleIds, ...descriptionIds]) {
      expect(id).toBeTruthy();
      expect(id).not.toBe("confirm-dialog-title");
      expect(id).not.toBe("confirm-dialog-description");
    }
    expect(new Set(titleIds).size).toBe(2);
    expect(new Set(descriptionIds).size).toBe(2);

    // Every aria reference resolves to the element inside its own dialog.
    const expectedTitles = ["Revoke this member's access?", "Revoke this invitation?"];
    const expectedDescriptions = [
      "The member will immediately lose access.",
      "The invitation link will stop working immediately.",
    ];
    dialogs.forEach((dialog, index) => {
      const titleEl = document.getElementById(titleIds[index] ?? "");
      const descriptionEl = document.getElementById(descriptionIds[index] ?? "");
      expect(titleEl?.textContent).toBe(expectedTitles[index]);
      expect(descriptionEl?.textContent).toBe(expectedDescriptions[index]);
      expect(dialog.contains(titleEl)).toBe(true);
      expect(dialog.contains(descriptionEl)).toBe(true);
    });

    // No duplicate IDs anywhere on the page (axe duplicate-id rule).
    const allIds = Array.from(container.querySelectorAll("[id]")).map((el) => el.id);
    expect(new Set(allIds).size).toBe(allIds.length);

    // Accessible names come from the per-instance labelledby targets.
    expect(screen.getByRole("dialog", { name: "Revoke this member's access?" })).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "Revoke this invitation?" })).toBeTruthy();
  });
});
