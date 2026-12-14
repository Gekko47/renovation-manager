import { describe, expect, it } from "vitest";

import {
  acceptInvitationSchema,
  acceptNewAccountSchema,
  changeMemberSchema,
  inviteSchema,
} from "@/features/projects/schemas";

describe("inviteSchema cross-field rules", () => {
  it("accepts a builder with view flags", () => {
    const result = inviteSchema.safeParse({
      email: "builder@example.com",
      role: "builder",
      can_view_prices: true,
      can_view_budget: true,
    });
    expect(result.success).toBe(true);
  });

  it("accepts an editor with can_approve", () => {
    const result = inviteSchema.safeParse({
      email: "editor@example.com",
      role: "editor",
      can_approve: true,
    });
    expect(result.success).toBe(true);
  });

  it("rejects can_approve for non-editor roles", () => {
    const result = inviteSchema.safeParse({
      email: "builder@example.com",
      role: "builder",
      can_approve: true,
    });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues.some((i) => i.path.join(".") === "can_approve")).toBe(true);
    }
  });

  it("rejects can_view_* flags for editor and owner roles", () => {
    for (const role of ["editor", "owner"] as const) {
      const result = inviteSchema.safeParse({
        email: "person@example.com",
        role,
        can_view_prices: true,
      });
      expect(result.success).toBe(false);
      if (!result.success) {
        expect(result.error.issues.some((i) => i.path.join(".") === "can_view_prices")).toBe(true);
      }
    }
  });

  it("rejects an invalid email", () => {
    const result = inviteSchema.safeParse({ email: "not-an-email", role: "viewer" });
    expect(result.success).toBe(false);
  });
});

describe("changeMemberSchema cross-field rules", () => {
  it("rejects can_approve when role is viewer", () => {
    const result = changeMemberSchema.safeParse({ role: "viewer", can_approve: true });
    expect(result.success).toBe(false);
  });

  it("accepts editor with can_approve", () => {
    expect(changeMemberSchema.safeParse({ role: "editor", can_approve: true }).success).toBe(true);
  });
});

describe("accept invitation schemas", () => {
  it("new-account schema requires display name and a 12+ character password", () => {
    expect(acceptNewAccountSchema.safeParse({ display_name: "", password: "short" }).success).toBe(false);
    expect(
      acceptNewAccountSchema.safeParse({ display_name: "Sam", password: "long-enough-password" }).success,
    ).toBe(true);
  });

  it("acceptInvitationSchema requires both fields together", () => {
    expect(acceptInvitationSchema.safeParse({ display_name: "Sam" }).success).toBe(false);
    expect(acceptInvitationSchema.safeParse({ password: "long-enough-password" }).success).toBe(false);
    expect(acceptInvitationSchema.safeParse({}).success).toBe(true);
  });
});
