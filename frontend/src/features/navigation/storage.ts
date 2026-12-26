import { isRememberedTab, type RememberedTab } from "./landing";

const PREFS_PREFIX = "rm:prefs:";
const UI_PREFIX = "rm:ui:";

export interface LocalPreferences {
  sidebarCollapsed?: boolean;
  /** Skip the project list when there is only one project. Default on. */
  openOnlyProject?: boolean;
  lastProjectId?: string;
}

export interface ProjectUiState {
  lastTab?: RememberedTab;
  lastRoomId?: string;
}

export function preferencesKey(userId: string): string {
  return `${PREFS_PREFIX}${userId}`;
}

export function projectUiKey(userId: string, projectId: string): string {
  return `${UI_PREFIX}${userId}:${projectId}`;
}

function safeStorage(kind: "local" | "session"): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    return null;
  }
}

function parseJson(raw: string | null): unknown {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

export function readPreferences(
  userId: string | null | undefined,
  storage: Storage | null = safeStorage("local"),
): LocalPreferences {
  if (!userId || !storage) return {};
  const raw = parseJson(storage.getItem(preferencesKey(userId)));
  if (!raw || typeof raw !== "object") return {};
  const value = raw as Record<string, unknown>;
  return {
    sidebarCollapsed:
      typeof value.sidebarCollapsed === "boolean"
        ? value.sidebarCollapsed
        : undefined,
    openOnlyProject:
      typeof value.openOnlyProject === "boolean"
        ? value.openOnlyProject
        : undefined,
    lastProjectId:
      typeof value.lastProjectId === "string" && value.lastProjectId
        ? value.lastProjectId
        : undefined,
  };
}

export function writePreferences(
  userId: string | null | undefined,
  patch: LocalPreferences,
  storage: Storage | null = safeStorage("local"),
): void {
  if (!userId || !storage) return;
  const current = readPreferences(userId, storage);
  const next = { ...current, ...patch };
  try {
    storage.setItem(preferencesKey(userId), JSON.stringify(next));
  } catch {
    // Storage quota/private mode: preferences are non-essential.
  }
}

export function readProjectUiState(
  userId: string | null | undefined,
  projectId: string | null | undefined,
  storage: Storage | null = safeStorage("local"),
): ProjectUiState {
  if (!userId || !projectId || !storage) return {};
  const raw = parseJson(storage.getItem(projectUiKey(userId, projectId)));
  if (!raw || typeof raw !== "object") return {};
  const value = raw as Record<string, unknown>;
  const state: ProjectUiState = {};
  if (isRememberedTab(value.lastTab)) state.lastTab = value.lastTab;
  if (typeof value.lastRoomId === "string" && value.lastRoomId) {
    state.lastRoomId = value.lastRoomId;
  }
  return state;
}

function patchProjectUiState(
  userId: string | null | undefined,
  projectId: string | null | undefined,
  patch: ProjectUiState,
  storage: Storage | null,
): void {
  if (!userId || !projectId || !storage) return;
  const current = readProjectUiState(userId, projectId, storage);
  try {
    storage.setItem(
      projectUiKey(userId, projectId),
      JSON.stringify({ ...current, ...patch }),
    );
  } catch {
    // Storage quota/private mode: remembered navigation is non-essential.
  }
}

export function writeRememberedTab(
  userId: string | null | undefined,
  projectId: string | null | undefined,
  tab: RememberedTab,
  storage: Storage | null = safeStorage("local"),
): void {
  patchProjectUiState(userId, projectId, { lastTab: tab }, storage);
}

export function writeLastRoom(
  userId: string | null | undefined,
  projectId: string | null | undefined,
  roomId: string,
  storage: Storage | null = safeStorage("local"),
): void {
  patchProjectUiState(userId, projectId, { lastRoomId: roomId }, storage);
}

export function readRememberedTab(
  userId: string | null | undefined,
  projectId: string | null | undefined,
  storage: Storage | null = safeStorage("local"),
): RememberedTab | null {
  return readProjectUiState(userId, projectId, storage).lastTab ?? null;
}
