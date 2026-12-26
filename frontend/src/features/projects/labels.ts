import type { Role } from "./api";

export const ROLE_LABELS: Record<Role, string> = {
  owner: "Owner",
  editor: "Editor",
  builder: "Builder",
  viewer: "Viewer",
};
