import Link from "next/link";

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="text-sm text-neutral-700">
      {label}
    </p>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <p role="status" className="rounded-md border border-dashed border-neutral-300 p-4 text-sm text-neutral-700">
      {message}
    </p>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-800">
      {message}
    </p>
  );
}

export function ForbiddenState({ message = "You do not have permission to view this." }: { message?: string }) {
  return (
    <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-4">
      <p className="font-medium text-amber-900">403 — Access denied</p>
      <p className="mt-1 text-sm text-amber-900">{message}</p>
    </div>
  );
}

export function NotFoundState() {
  return (
    <div role="alert" className="rounded-md border border-neutral-300 bg-white p-4">
      <p className="font-medium">404 — Not found</p>
      <p className="mt-1 text-sm text-neutral-700">
        This project is not available. You may not be a member, or it may have been removed.
      </p>
      <p className="mt-2 text-sm">
        <Link className="underline" href="/projects">
          Back to your projects
        </Link>
      </p>
    </div>
  );
}
