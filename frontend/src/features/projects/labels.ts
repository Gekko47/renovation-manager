import type { Membership, Role } from "./api";

export const ROLE_LABELS: Record<Role, string> = {
  owner: "Owner",
  editor: "Editor",
  builder: "Builder",
  viewer: "Viewer",
};

/** One line per role, for the person who hands it out. */
export const ROLE_SUMMARY: Record<Role, string> = {
  owner: "Can do everything, including managing members.",
  editor: "Can add and change rooms, items, stores and orders.",
  builder: "Sees approved selections and shared files, and can comment.",
  viewer: "Sees approved selections and shared files.",
};

/** What a member may do beyond their role, or null when nothing. */
export function extraAccess(member: Membership): string | null {
  if (member.role === "editor") return member.can_approve ? "Approves decisions" : null;
  const sees = [
    member.can_view_prices && "prices",
    member.can_view_budget && "budget",
    member.can_view_orders && "orders",
  ].filter(Boolean);
  return sees.length > 0 ? `Also sees ${sees.join(", ")}` : null;
}

// The server's event names use the words of the data model, not of the screens.
const EVENT_WORDS: Array<[RegExp, string]> = [
  [/^requirement\b/, "item"],
  [/^category\b/, "renovation type"],
  [/^supplier branch\b/, "store branch"],
  [/^supplier\b/, "store"],
  [/^option preferred offer changed$/, "store to buy from changed"],
  [/^option\b/, "alternative"],
  [/^offer price created$/, "price added"],
  [/^offer\b/, "store for a product"],
  [/^visit action\b/, "follow-up"],
  [/^visit\b/, "store visit"],
  [/^decision superseded$/, "decision replaced"],
  [/^decision revoked$/, "decision undone"],
  [/^asset purged$/, "file permanently removed"],
  [/^asset unshared$/, "file no longer shared"],
  [/^asset\b/, "file"],
  [/^revision issued$/, "schedule created"],
  [/^budget allocation changed$/, "budget changed"],
  [/^membership invited$/, "member invited"],
  [/^membership accepted$/, "invitation accepted"],
  [/^membership flags changed$/, "member access changed"],
  [/^membership revoked$/, "member removed"],
  [/^membership expired noted$/, "member access ended"],
  [/^membership\b/, "member"],
  // Projects and schedules are created; everything else is added to a project.
  [/^(?!project|schedule)(.*) created$/, "$1 added"],
];

/** "requirement.status_changed" reads as "Item status changed". */
export function auditEventLabel(type: string): string {
  const text = EVENT_WORDS.reduce(
    (label, [pattern, word]) => label.replace(pattern, word),
    type.replace(/[._]/g, " "),
  );
  return text.charAt(0).toUpperCase() + text.slice(1);
}
