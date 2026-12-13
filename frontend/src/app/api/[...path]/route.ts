import { NextRequest, NextResponse } from "next/server";

import {
  buildTargetUrl,
  filterRequestHeaders,
  filterResponseHeaders,
  isAllowedApiPath,
  isOversize,
  resolveRequestId,
  timeoutMsForPath,
} from "@/lib/proxy";

// Streaming proxy must run on Node.js runtime (plan 3.2).
export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const METHODS = ["GET", "POST", "PATCH", "DELETE"] as const;

function backendUrl(): string {
  const url = process.env.BACKEND_INTERNAL_URL ?? "http://backend:8000";
  // Validate at request time (startup validation in Phase 1 shell); never build from request data.
  const parsed = new URL(url);
  if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("Invalid BACKEND_INTERNAL_URL");
  return url;
}

function maxBodyBytes(): number {
  const upload = Number(process.env.UPLOAD_MAX_BYTES ?? "26214400");
  return (Number.isFinite(upload) ? upload : 26214400) + 1024 * 1024;
}

async function handle(request: NextRequest): Promise<NextResponse> {
  const { pathname, search } = request.nextUrl;
  if (!isAllowedApiPath(pathname)) {
    return NextResponse.json({ error: { code: "not_found", message: "Not found." } }, { status: 404 });
  }
  if (isOversize(request.headers.get("content-length"), maxBodyBytes())) {
    return NextResponse.json(
      { error: { code: "payload_too_large", message: "Payload too large." } },
      { status: 413 },
    );
  }
  const requestId = resolveRequestId(request.headers.get("x-request-id"), () => crypto.randomUUID());
  const headers = filterRequestHeaders(request.headers, {
    requestId,
    publicAppUrl: process.env.PUBLIC_APP_URL ?? "http://localhost:3000",
    forwardedFor: request.headers.get("x-forwarded-for"),
  });
  const hasBody = request.method !== "GET" && request.method !== "DELETE";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMsForPath(pathname));
  try {
    const upstream = await fetch(buildTargetUrl(backendUrl(), pathname, search), {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      redirect: "manual",
      signal: controller.signal,
      // @ts-expect-error duplex is required for streaming in Node fetch
      duplex: "half",
    });
    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: filterResponseHeaders(upstream.headers),
    });
  } finally {
    clearTimeout(timer);
  }
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const DELETE = handle;
export { METHODS };
