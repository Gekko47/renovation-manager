/** Calendar dates as YYYY-MM-DD in the browser's own time zone. */

function toIso(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function todayIso(): string {
  return toIso(new Date());
}

export function daysFromToday(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return toIso(date);
}

/** "26 Dec 2026"; anything that is not a date is returned unchanged. */
export function formatDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** The local day of a timestamp, as "26 Dec 2026". */
export function formatDay(timestamp: string): string {
  return new Date(timestamp).toLocaleDateString("en-GB", { dateStyle: "medium" });
}
