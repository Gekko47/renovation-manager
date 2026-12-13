import { expect, test } from "@playwright/test";

// Phase 0: e2e deferred (ADR 0004). Journeys added from Phase 1.
test("healthz responds", async ({ request }) => {
  const res = await request.get("/healthz");
  expect(res.ok()).toBeTruthy();
});
