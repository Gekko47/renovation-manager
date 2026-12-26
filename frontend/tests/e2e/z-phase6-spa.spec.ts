import { expect, test, type Page } from "@playwright/test";

// Phase 6B (ADR 0048): single-origin Django serving, CSP nonce, deep-link
// refresh for compare/capture/static-child-under-dynamic-parent,
// reset-password/confirm and direct untrusted forwarded-header spoofing.
const EMAIL = process.env.E2E_SPA_EMAIL ?? "spa@example.com";
const PASSWORD = process.env.E2E_SPA_PASSWORD ?? "spa-password-12345";

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/projects/);
}

async function apiRequest<T>(
  page: Page,
  method: "GET" | "POST" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  return page.evaluate(
    async ({ method, path, body }) => {
      const cookie = document.cookie
        .split(";")
        .map((part) => part.trim())
        .find((part) => part.startsWith("csrftoken="));
      const csrf = cookie
        ? decodeURIComponent(cookie.split("=").slice(1).join("="))
        : "";
      const headers: Record<string, string> = {};
      if (csrf) headers["X-CSRFToken"] = csrf;
      if (body !== undefined) headers["Content-Type"] = "application/json";
      const init: RequestInit = { method, credentials: "include", headers };
      if (body !== undefined) init.body = JSON.stringify(body);
      const response = await fetch(path, init);
      const text = await response.text();
      const parsed = text ? JSON.parse(text) : null;
      if (!response.ok) {
        throw new Error(`${method} ${path} failed (${response.status}): ${text}`);
      }
      return parsed;
    },
    { method, path, body },
  ) as Promise<T>;
}

function scriptNonces(html: string): string[] {
  return [...html.matchAll(/<script\b[^>]*\bnonce="([^"]+)"/g)].map((m) => m[1]);
}

test("phase 6: SPA shell, CSP nonce and API/health boundaries", async ({
  page,
  request,
}) => {
  // Health aliases and canonical endpoints are Django JSON, never SPA HTML.
  for (const path of ["/healthz", "/api/v1/health/live", "/api/v1/health/ready"]) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(200);
    expect(response.headers()["content-type"]).toContain("application/json");
    expect(await response.json()).toEqual({ status: "ok" });
  }
  const apiUnknown = await request.get("/api/v1/does-not-exist/");
  expect(apiUnknown.status()).toBe(404);
  expect((await apiUnknown.json()).error.code).toBe("not_found");
  expect((await request.get("/does-not-exist/")).status()).toBe(404);
  expect((await request.get("/media/secret.png")).status()).toBe(404);

  // Unknown dynamic route returns the shell only for known shapes; CSP nonce
  // is fresh per response and every script carries it.
  const first = await request.get("/projects/not-real/rooms/");
  expect(first.status()).toBe(200);
  const csp = first.headers()["content-security-policy"] ?? "";
  const nonce = csp.match(/'nonce-([A-Za-z0-9_-]+)'/)?.[1] ?? "";
  expect(nonce).not.toBe("");
  expect(csp).toContain("'strict-dynamic'");
  expect(csp.split("style-src")[0]).not.toContain("'unsafe-inline'");
  const html = await first.text();
  expect(html).not.toContain("__CSP_NONCE__");
  const nonces = scriptNonces(html);
  expect(nonces.length).toBeGreaterThan(0);
  expect(nonces.every((value) => value === nonce)).toBe(true);
  expect(first.headers()["permissions-policy"]).toBe("camera=(self)");
  expect(first.headers()["cache-control"]).toBe("no-store");
  expect(first.headers()["x-content-type-options"]).toBe("nosniff");
  const second = await request.get("/projects/not-real/rooms/");
  const secondCsp = second.headers()["content-security-policy"] ?? "";
  expect(secondCsp).not.toBe(csp);

  // reset-password/confirm deep link and refresh (no auth required).
  await page.goto("/reset-password/confirm/?token=fictional-token");
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();

});

test("phase 6: CSP blocks an injected inline script without a nonce (s37)", async ({
  page,
}) => {
  const target = "/reset-password/confirm/";
  await page.route(`**${target}`, async (route) => {
    const response = await route.fetch();
    const body = await response.text();
    const injected = body.replace(
      "</body>",
      "<script>window.__cspInjected = true;</script></body>",
    );
    await route.fulfill({ response, body: injected });
  });
  await page.goto(target);
  const injected = await page.evaluate(() => {
    const scope = window as unknown as { __cspInjected?: boolean };
    return scope.__cspInjected ?? false;
  });
  expect(injected).toBe(false);
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
});

test("phase 6: deep-link refresh for compare, capture and static child routes", async ({
  page,
}) => {
  await signIn(page);
  const stamp = Date.now();
  const project = await apiRequest<{ id: string; name: string }>(
    page,
    "POST",
    "/api/v1/projects/",
    { name: `E2E Phase6 Project ${stamp}` },
  );
  const categories = await apiRequest<{ results: Array<{ id: string }> }>(
    page,
    "GET",
    `/api/v1/projects/${project.id}/categories/`,
  );
  const roomName = `E2E Phase6 Room ${stamp}`;
  const room = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${project.id}/rooms/`,
    { name: roomName, room_type: "kitchen" },
  );
  const requirement = await apiRequest<{ id: string }>(
    page,
    "POST",
    `/api/v1/projects/${project.id}/requirements/`,
    {
      name: `E2E Phase6 Requirement ${stamp}`,
      category: categories.results[0]?.id,
      room: room.id,
      quantity: "1",
      unit: "each",
      priority: "normal",
    },
  );

  // Direct deep link plus refresh: static child under dynamic parent.
  await page.goto(`/projects/${project.id}/rooms`);
  // `/rooms` opens a room; that room's own link then survives a refresh.
  await expect(page).toHaveURL(new RegExp(`/rooms/${room.id}/?$`));
  await expect(page.getByRole("heading", { name: roomName, exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: roomName, exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  // Direct deep link plus refresh: compare route shape.
  await page.goto(
    `/projects/${project.id}/requirements/${requirement.id}/compare/`,
  );
  await expect(
    page.getByRole("heading", { name: /Compare alternatives/ }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: /Compare alternatives/ }),
  ).toBeVisible();

  // Direct deep link plus refresh: capture route shape with searchParams.
  await page.goto(
    `/projects/${project.id}/capture/?requirement=${requirement.id}`,
  );
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Capture an alternative" }),
  ).toBeVisible();
});

test("phase 6: published server body cap returns 413 envelope (s38)", async ({
  request,
}) => {
  const oversize = await request.post("/api/v1/auth/login/", {
    headers: { "Content-Type": "application/json" },
    data: "x".repeat(27262977),
  });
  expect(oversize.status()).toBe(413);
  expect((await oversize.json()).error.code).toBe("payload_too_large");
});


test("phase 6: direct untrusted forwarded headers share one login throttle bucket", async ({
  page,
}) => {
  // A successful login clears the seeded SPA user's IP bucket; then 30 failures
  // with rotating untrusted X-Forwarded-For must share one bucket and the 31st
  // with a fresh spoofed address is still throttled (trust-nothing direct edge).
  await signIn(page);
  const contextRequest = page.request;
  const csrfCookie = (await page.context().cookies()).find(
    (cookie) => cookie.name === "csrftoken",
  );
  expect(csrfCookie).toBeTruthy();
  const csrf = decodeURIComponent(csrfCookie?.value ?? "");
  const stamp = Date.now();
  for (let index = 1; index <= 30; index += 1) {
    const response = await contextRequest.post("/api/v1/auth/login/", {
      headers: {
        "X-CSRFToken": csrf,
        "X-Forwarded-For": `203.0.113.${index}`,
        "X-Forwarded-Proto": "https",
        "X-Forwarded-Host": "evil.example.invalid",
      },
      data: {
        email: `spoof-${stamp}-${index}@example.invalid`,
        password: "wrong-password",
      },
    });
    expect(response.status(), `attempt ${index}`).toBe(401);
  }
  const throttled = await contextRequest.post("/api/v1/auth/login/", {
    headers: {
      "X-CSRFToken": csrf,
      "X-Forwarded-For": "203.0.113.250",
      "X-Forwarded-Proto": "https",
    },
    data: { email: `spoof-${stamp}-31@example.invalid`, password: "wrong-password" },
  });
  expect(throttled.status()).toBe(429);
  expect((await throttled.json()).error.code).toBe("throttled");
});
