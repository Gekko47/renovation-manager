"use client";

import { CloudUpload } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { ConfirmDialog } from "@/features/projects";

import { useCaptureQueue } from "../queue";
import type { QueuedCapture } from "../queue-store";
import { captureTitle } from "../send";

/** Everything kept on this device until they reach the server. Empty when none. */
export function PendingUploads({ projectId }: { projectId: string }) {
  const { items, sendingId, retry, discard } = useCaptureQueue();
  const [discarding, setDiscarding] = useState<QueuedCapture | null>(null);
  const waiting = items.filter((item) => item.projectId === projectId);

  return (
    <div role="status">
      {waiting.length > 0 ? (
        <section aria-labelledby="pending-uploads-title" className="space-y-2">
          <h2
            id="pending-uploads-title"
            className="text-section-title font-[620] text-ink"
          >
            {waiting.length === 1
              ? "1 waiting to upload"
              : `${waiting.length} waiting to upload`}
          </h2>
          <p className="text-secondary text-slate">
            Saved on this device. Uploads when the connection returns and this app is
            open.
          </p>
          <RowGroup>
            {waiting.map((item) => {
              const name = captureTitle(item.capture);
              return (
                <ListRow
                  key={item.id}
                  className="flex-wrap"
                  leading={
                    <CloudUpload
                      aria-hidden="true"
                      className="h-5 w-5 text-slate"
                      strokeWidth={1.75}
                    />
                  }
                  title={<span className="break-words">{name}</span>}
                  subtitle={
                    sendingId === item.id ? (
                      "Uploading…"
                    ) : item.problem ? (
                      <span className="font-medium text-danger">{item.problem}</span>
                    ) : (
                      "Waiting for a connection"
                    )
                  }
                  trailing={
                    <>
                      <Button
                        variant="secondary"
                        size="compact"
                        disabled={sendingId !== null}
                        aria-label={`Retry ${name}`}
                        onClick={() => void retry(item.id)}
                      >
                        Retry
                      </Button>
                      <Button
                        variant="ghost"
                        size="compact"
                        disabled={sendingId === item.id}
                        aria-label={`Discard ${name}`}
                        onClick={() => setDiscarding(item)}
                      >
                        Discard
                      </Button>
                    </>
                  }
                />
              );
            })}
          </RowGroup>
        </section>
      ) : null}
      <ConfirmDialog
        open={discarding !== null}
        title="Discard this?"
        description={`${discarding ? captureTitle(discarding.capture) : "It"} is removed, with its photos, from this device. This cannot be undone.`}
        confirmLabel="Discard"
        onCancel={() => setDiscarding(null)}
        onConfirm={() => {
          if (discarding) void discard(discarding.id);
          setDiscarding(null);
        }}
      />
    </div>
  );
}
