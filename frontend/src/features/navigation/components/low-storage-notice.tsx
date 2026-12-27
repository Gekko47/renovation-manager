import { useMe } from "@/components/auth-guard";
import { formatBytes } from "@/lib/bytes";

/** The server sends this only to people who can create projects (ADR 0067). */
export function LowStorageNotice() {
  const { data: me } = useMe();
  if (!me?.low_storage) return null;
  return (
    <p
      role="status"
      className="mb-5 rounded-card border border-rust bg-rust-tint p-4 text-secondary text-ink"
    >
      <strong className="font-semibold">The server is running out of space.</strong>{" "}
      {formatBytes(me.low_storage.free_bytes)} left for photos and backups. New photos are
      refused when it is full.
    </p>
  );
}
