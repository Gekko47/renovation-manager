/**
 * The AGPL asks that everyone who uses the app over a network can get its source.
 * Point this at your own repository when you run a changed version.
 */
const SOURCE_URL = "https://github.com/Gekko47/renovation-manager";

export function SourceLink() {
  return (
    <p className="text-secondary text-slate print:hidden">
      Free software under the AGPL-3.0.{" "}
      <a
        href={SOURCE_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex min-h-11 items-center rounded-sm font-medium text-blueprint underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blueprint"
      >
        Source code
      </a>
    </p>
  );
}
