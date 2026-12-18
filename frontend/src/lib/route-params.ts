"use client";

import { usePathname } from "next/navigation";

import routeTable from "./route-table.json";

export interface RouteEntry {
  pattern: string;
  template: string;
}

export interface CompiledRoute {
  pattern: string;
  template: string;
  regex: RegExp;
}

const PARAM_RE = /^\{([A-Za-z_][A-Za-z0-9_]*)\}$/;

function escapeRegex(part: string): string {
  return part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function compilePattern(pattern: string): RegExp {
  const pierced = pattern
    .split(/(\{[A-Za-z_][A-Za-z0-9_]*\})/g)
    .map((part) => {
      const match = PARAM_RE.exec(part);
      return match ? `(?<${match[1]}>[^/]+)` : escapeRegex(part);
    })
    .join("");
  if (pierced === "/") return /^\/$/;
  const base = pierced.endsWith("/") ? pierced.slice(0, -1) : pierced;
  return new RegExp(`^${base}/?$`);
}

export const ROUTES: readonly CompiledRoute[] = routeTable.routes.map((route) => ({
  pattern: route.pattern,
  template: route.template,
  regex: compilePattern(route.pattern),
}));

function decodeParam(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

/**
 * Match a browser pathname against the shared route table (Phase 6A.2).
 * Returns decoded dynamic parameters or null when the path is unknown.
 */
export function matchRoute(pathname: string): { pattern: string; params: Record<string, string> } | null {
  if ((pathname || "/").split("/").includes("..")) return null;
  for (const route of ROUTES) {
    const match = route.regex.exec(pathname || "/");
    if (!match) continue;
    const params: Record<string, string> = {};
    for (const [name, value] of Object.entries(match.groups ?? {})) {
      params[name] = decodeParam(value);
    }
    return { pattern: route.pattern, params };
  }
  return null;
}

/** Static-export safe dynamic params parsed from the browser pathname. */
export function useRouteParams(): Record<string, string> {
  const pathname = usePathname() ?? "/";
  return matchRoute(pathname)?.params ?? {};
}
