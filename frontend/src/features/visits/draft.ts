/** The visit being set up, kept for this tab so a reload does not lose it. */
export interface VisitDraft {
  step: "store" | "items" | "rooms";
  supplier: string;
  /** Null until the user picks one; then the store's usual branch is not used. */
  branch: string | null;
  visitedOn: string;
  requirements: string[];
  options: string[];
}

const key = (userId: string, projectId: string) => `rm:visit:${userId}:${projectId}`;

export function readVisitDraft(userId: string, projectId: string): VisitDraft | null {
  try {
    const value = JSON.parse(
      window.sessionStorage.getItem(key(userId, projectId)) ?? "null",
    ) as Partial<VisitDraft> | null;
    if (
      !value ||
      !["store", "items", "rooms"].includes(value.step ?? "") ||
      typeof value.supplier !== "string" ||
      typeof value.visitedOn !== "string" ||
      !Array.isArray(value.requirements) ||
      !Array.isArray(value.options)
    )
      return null;
    return { branch: null, ...value } as VisitDraft;
  } catch {
    return null;
  }
}

export function writeVisitDraft(
  userId: string,
  projectId: string,
  draft: VisitDraft | null,
): void {
  try {
    if (draft) window.sessionStorage.setItem(key(userId, projectId), JSON.stringify(draft));
    else window.sessionStorage.removeItem(key(userId, projectId));
  } catch {
    // Private mode or full storage: only the reload protection is lost.
  }
}
