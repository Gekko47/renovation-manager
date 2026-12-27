import type { Capture } from "./send";

const DB_NAME = "renovation-manager-capture-queue";
const DB_VERSION = 1;
const STORE = "captures";

export const MAX_ITEMS = 20;
export const MAX_BYTES = 100 * 1024 * 1024;
export const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

/** One capture waiting on this device for one signed-in user. */
export interface QueuedCapture {
  id: string;
  userId: string;
  projectId: string;
  capture: Capture;
  createdAt: number;
  attempts: number;
  nextAttemptAt: number;
  /** Set when retrying by itself cannot help; the user has to decide. */
  problem: string | null;
}

export class QueueFullError extends Error {}

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("This browser cannot keep photos on the device."));
      return;
    }
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) {
        request.result.createObjectStore(STORE, { keyPath: "id" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

/** Resolves only once the change is committed to disk. */
async function run<T>(
  mode: IDBTransactionMode,
  work: (store: IDBObjectStore) => IDBRequest<T> | void,
): Promise<T | undefined> {
  const db = await openDb();
  try {
    return await new Promise<T | undefined>((resolve, reject) => {
      const transaction = db.transaction(STORE, mode);
      const request = work(transaction.objectStore(STORE));
      transaction.oncomplete = () => resolve(request ? request.result : undefined);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}

function isQueued(value: unknown): value is QueuedCapture {
  const item = value as Partial<QueuedCapture> | null;
  return Boolean(
    item &&
      typeof item.id === "string" &&
      typeof item.userId === "string" &&
      typeof item.projectId === "string" &&
      typeof item.createdAt === "number" &&
      typeof item.capture?.fields?.name === "string" &&
      item.capture.progress,
  );
}

/** Only this user's captures, oldest first. */
export async function listQueued(userId: string): Promise<QueuedCapture[]> {
  const all = (await run<unknown[]>("readonly", (store) => store.getAll())) ?? [];
  return all
    .filter(isQueued)
    .filter((item) => item.userId === userId)
    .sort((a, b) => a.createdAt - b.createdAt);
}

export async function addQueued(item: QueuedCapture): Promise<void> {
  const same = (await listQueued(item.userId)).filter(
    (other) => other.projectId === item.projectId && other.id !== item.id,
  );
  const bytes = [...same, item].reduce(
    (total, { capture }) =>
      total +
      (capture.photo?.size ?? 0) +
      (capture.morePhotos ?? []).reduce((sum, photo) => sum + photo.size, 0),
    0,
  );
  if (same.length >= MAX_ITEMS || bytes > MAX_BYTES) {
    throw new QueueFullError(
      "This device is already holding as much unsent work as it can. Retry or discard some first.",
    );
  }
  await putQueued(item);
}

export async function putQueued(item: QueuedCapture): Promise<void> {
  await run("readwrite", (store) => store.put(item));
}

export async function removeQueued(id: string): Promise<void> {
  await run("readwrite", (store) => store.delete(id));
}

export async function clearQueued(userId: string): Promise<void> {
  const items = await listQueued(userId);
  await run("readwrite", (store) => {
    for (const item of items) store.delete(item.id);
  });
}
