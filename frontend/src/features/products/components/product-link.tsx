import { safeHttpUrl } from "@/features/suppliers";

/** Only http(s) addresses may become links; anything else stays plain text. */
export function ProductUrlLink({ url }: { url?: string | null }) {
  if (!url) return null;
  const safe = safeHttpUrl(url);
  if (!safe) return <span className="break-all">{url}</span>;
  return (
    <a
      className="break-all text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
      href={safe}
      target="_blank"
      rel="noopener noreferrer"
    >
      {url}
    </a>
  );
}
