"use client";

import { ScanText } from "lucide-react";
import { useState } from "react";

import { useMe } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { FormDetails } from "@/components/ui/form-details";
import { ListRow, RowGroup } from "@/components/ui/list-row";
import { LoadingState } from "@/components/ui/states";
import { PhotoField } from "@/features/media";
import { getMyMembership, hasCapability, useProject } from "@/features/projects";

import { isSlowDown, readPhoto, type OcrSuggestion, type OcrTarget } from "../api";

export type SuggestionKind = OcrSuggestion["kind"];

const LABELS: Record<SuggestionKind, string> = {
  name: "Name",
  price: "Price",
  model_number: "Model number",
  sku: "Product code",
  barcode: "Barcode",
  size: "Size",
  phone: "Phone",
  email: "Email",
  website: "Website",
};

/** Below this the reading is often wrong, so it asks for a second look. */
const UNSURE = 70;

function shown({ kind, values }: OcrSuggestion): string {
  if (kind === "price") return [values.currency, values.amount].filter(Boolean).join(" ");
  if (kind === "size") {
    const sides = (["width", "height", "depth"] as const)
      .filter((side) => values[side])
      .map((side) => `${side} ${values[side]}`);
    return `${sides.join(", ")} ${values.dimension_unit ?? ""}`.trim();
  }
  return Object.values(values).join(" ");
}

export function useCanRead(projectId: string): boolean {
  const { data: me } = useMe();
  const { data: project } = useProject(projectId);
  const membership = project ? getMyMembership(project) : undefined;
  return Boolean(
    me?.features?.ocr_import &&
    hasCapability(membership, "media.upload") &&
    hasCapability(membership, "catalog.write"),
  );
}

interface ReaderProps {
  projectId: string;
  target: OcrTarget;
  /** The suggestions this form has a field for. */
  kinds: readonly SuggestionKind[];
  /** Fills in the form. Only ever called by a tap; nothing is saved. */
  onUse: (suggestion: OcrSuggestion) => void;
}

/** Reads the text on a chosen photo and offers it field by field. */
export function PhotoReader({ photo, ...props }: ReaderProps & { photo: Blob | null }) {
  const canRead = useCanRead(props.projectId);
  const [seen, setSeen] = useState({ photo, turn: 0 });
  // Another photo starts afresh, also when the last one is still being read.
  if (seen.photo !== photo) setSeen({ photo, turn: seen.turn + 1 });
  if (!canRead || !photo) return null;
  return <Reading key={seen.turn} photo={photo} {...props} />;
}

function Reading({
  projectId,
  photo,
  target,
  kinds,
  onUse,
}: ReaderProps & { photo: Blob }) {
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [found, setFound] = useState<OcrSuggestion[] | null>(null);
  const [used, setUsed] = useState<OcrSuggestion[]>([]);

  async function read() {
    setReading(true);
    setError(null);
    setFound(null);
    setUsed([]);
    try {
      const all = await readPhoto(projectId, photo, target);
      setFound(all.filter(({ kind }) => kinds.includes(kind)));
    } catch (err) {
      setError(
        isSlowDown(err)
          ? "Too many photos read in a short time. Try again later, or type the details."
          : "We couldn't read this photo. Try again closer to the label, or type the details.",
      );
    } finally {
      setReading(false);
    }
  }

  function use(suggestions: OcrSuggestion[]) {
    suggestions.forEach(onUse);
    // One value per field: another choice replaces the earlier one.
    const kinds = suggestions.map(({ kind }) => kind);
    setUsed([...used.filter(({ kind }) => !kinds.includes(kind)), ...suggestions]);
  }

  // The best choice for each field comes first.
  const best = (found ?? []).filter(
    ({ kind }, index, all) => all.findIndex((other) => other.kind === kind) === index,
  );

  return (
    <div className="space-y-3">
      <Button variant="secondary" disabled={reading} onClick={() => void read()}>
        <ScanText aria-hidden="true" className="h-5 w-5" strokeWidth={1.75} />
        Read text from photo
      </Button>
      {reading ? <LoadingState label="Reading the photo…" rows={1} /> : null}
      {error ? (
        <p role="alert" className="text-secondary font-medium text-danger">
          {error}
        </p>
      ) : null}
      {found?.length === 0 ? (
        <p role="status" className="text-secondary text-slate">
          No details were found. Try again closer to the label, or type them.
        </p>
      ) : null}
      {found && found.length > 0 ? (
        <>
          <p className="text-secondary text-slate">
            Read by the computer and often wrong. Check each value before you save.
          </p>
          <RowGroup>
            {found.map((suggestion) => {
              const label = LABELS[suggestion.kind];
              const value = shown(suggestion);
              const isOnly = !found.some(
                (other) => other !== suggestion && other.kind === suggestion.kind,
              );
              return (
                <ListRow
                  key={`${suggestion.kind} ${value}`}
                  title={best.includes(suggestion) ? label : `Or ${label.toLowerCase()}`}
                  subtitle={
                    <span className="break-words">
                      <span className="text-ink">{value}</span>
                      {suggestion.source_text === value ? null : (
                        <span className="block">
                          On the photo: {suggestion.source_text}
                        </span>
                      )}
                      {suggestion.confidence < UNSURE ? (
                        <span className="block font-medium text-rust">Hard to read</span>
                      ) : null}
                    </span>
                  }
                  trailing={
                    <Button
                      variant="secondary"
                      aria-label={`Use this for ${label}${isOnly ? "" : `: ${value}`}`}
                      onClick={() => use([suggestion])}
                    >
                      {used.includes(suggestion) ? "Used" : "Use this"}
                    </Button>
                  }
                />
              );
            })}
          </RowGroup>
          {best.length > 1 ? (
            <Button variant="ghost" onClick={() => use(best)}>
              {best.length < found.length ? "Use the first of each" : "Use all"}
            </Button>
          ) : null}
        </>
      ) : null}
      <p role="status" className={used.length ? "text-secondary text-ink" : "sr-only"}>
        {used.length
          ? `Filled in: ${used.map(({ kind }) => LABELS[kind].toLowerCase()).join(", ")}. Not saved yet.`
          : ""}
      </p>
    </div>
  );
}

/** For forms without a photo of their own: this one is read, not kept. */
export function FillFromPhoto({ hint, ...props }: ReaderProps & { hint: string }) {
  const canRead = useCanRead(props.projectId);
  const [photo, setPhoto] = useState<Blob | null>(null);
  if (!canRead) return null;
  return (
    <FormDetails summary="Fill in from a photo">
      <p className="text-secondary text-slate">{hint} The photo is not kept.</p>
      <PhotoField value={photo} onChange={setPhoto} />
      <PhotoReader photo={photo} {...props} />
    </FormDetails>
  );
}
