import { uploadAssetXhr } from "@/features/media/api";
import {
  completeOption,
  createOffer,
  createOfferPrice,
  createOption,
  updateOption,
  type OfferPrice,
} from "@/features/products/api";
import { addSortPhoto } from "@/features/sorting/api";
import { getVisit, updateVisit } from "@/features/visits/api";
import { ApiError } from "@/lib/api/client";

/** What was entered, fixed at the moment of saving. */
export interface CaptureFields {
  name: string;
  description: string;
  barcode: string;
  requirementId: string;
  supplierId: string;
  /** Decimal string exactly as typed; the server validates it. */
  amount: string;
  currency: string;
  taxBasis: "inclusive" | "exclusive";
  capturedOn: string;
}

/** Steps the server has confirmed, so a retry continues where it stopped. */
export interface CaptureProgress {
  /** Only for a photo to sort: the uploaded photo. */
  assetId?: string | null;
  optionId: string | null;
  /** The product exists but its text still has to be updated. */
  textChanged: boolean;
  photoSent: boolean;
  offerId: string | null;
  priceSent: boolean;
  completed: boolean;
}

export interface Capture {
  /** Also the prefix of every idempotency key, so a repeat is never a duplicate. */
  id: string;
  projectId: string;
  visitId: string;
  fields: CaptureFields;
  photo: Blob | null;
  progress: CaptureProgress;
  /** Not a product yet: a photo that the server sorts first. */
  sort?: { takenAt: string };
}

export function newProgress(): CaptureProgress {
  return {
    optionId: null,
    textChanged: false,
    photoSent: false,
    offerId: null,
    priceSent: false,
    completed: false,
  };
}

/** crypto.randomUUID is missing on plain http, so build the UUID ourselves. */
export function newCaptureId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** No answer, a server fault or "slow down": the same request may work later. */
export function isTemporary(error: unknown): boolean {
  if (!(error instanceof ApiError)) return true;
  return error.status >= 500 || error.status === 408 || error.status === 429;
}

const STEP_TIMEOUT_MS = 20_000;
const PHOTO_TIMEOUT_MS = 90_000;

/** Shop signal often hangs rather than fails. Keys make giving up safe. */
function withTimeout<T>(work: Promise<T>, ms: number): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("No answer from the server.")), ms);
    work.then(resolve, reject).finally(() => clearTimeout(timer));
  });
}

/** Add the product (and its item) to the visit, keeping everything already there. */
async function attachToVisit(capture: Capture, optionId: string): Promise<void> {
  try {
    const visit = await getVisit(capture.projectId, capture.visitId);
    const options = new Set([...(visit.options ?? []), optionId]);
    const requirements = new Set(visit.requirements ?? []);
    if (capture.fields.requirementId) requirements.add(capture.fields.requirementId);
    await updateVisit(capture.projectId, capture.visitId, {
      options: [...options],
      requirements: [...requirements],
    });
  } catch (error) {
    // The visit was archived meanwhile. The product itself is saved.
    if (error instanceof ApiError && [404, 409].includes(error.status)) return;
    throw error;
  }
}

/**
 * Send one capture: product, photo, price at the store, item, visit. Reports
 * progress after each confirmed step; throws on the first failure.
 */
export async function sendCapture(
  capture: Capture,
  {
    onStep,
    onPhotoProgress,
  }: {
    onStep?: (capture: Capture) => void | Promise<void>;
    onPhotoProgress?: (percent: number) => void;
  } = {},
): Promise<string> {
  const { projectId, fields, photo } = capture;
  const progress = { ...capture.progress };
  const key = (step: string) => `${capture.id}:${step}`;
  const done = async (update: Partial<CaptureProgress>) => {
    Object.assign(progress, update);
    await onStep?.({ ...capture, progress: { ...progress } });
  };
  if (capture.sort && photo) {
    if (!progress.assetId) {
      const asset = await withTimeout(
        uploadAssetXhr(
          projectId,
          new File([photo], photoName(photo), { type: photo.type }),
          { kind: "photo", label: fields.name, visibility: "internal" },
          onPhotoProgress,
          key("photo"),
        ),
        PHOTO_TIMEOUT_MS,
      );
      await done({ assetId: asset.id });
    }
    const added = await withTimeout(
      addSortPhoto(
        projectId,
        {
          asset: progress.assetId as string,
          supplier: fields.supplierId || null,
          requirement: fields.requirementId || null,
          taken_at: capture.sort.takenAt,
        },
        key("sort"),
      ),
      STEP_TIMEOUT_MS,
    );
    return added.id;
  }

  const text = {
    name: fields.name,
    description: fields.description,
    barcode: fields.barcode,
  };

  if (!progress.optionId) {
    const created = await withTimeout(
      createOption(projectId, { ...text, is_draft: true }, key("product")),
      STEP_TIMEOUT_MS,
    );
    await done({ optionId: created.id });
  } else if (progress.textChanged) {
    await withTimeout(
      updateOption(projectId, progress.optionId, text),
      STEP_TIMEOUT_MS,
    );
    await done({ textChanged: false });
  }
  const optionId = progress.optionId as string;

  if (photo && !progress.photoSent) {
    await withTimeout(
      uploadAssetXhr(
        projectId,
        new File([photo], photoName(photo), { type: photo.type }),
        {
          kind: "photo",
          label: fields.name,
          visibility: "internal",
          link_type: "product_option",
          link_id: optionId,
        },
        onPhotoProgress,
        key("photo"),
      ),
      PHOTO_TIMEOUT_MS,
    );
    await done({ photoSent: true });
  }

  if (fields.supplierId && !progress.offerId) {
    const offer = await withTimeout(
      createOffer(
        projectId,
        optionId,
        { supplier: fields.supplierId, availability: "unknown" },
        key("offer"),
      ),
      STEP_TIMEOUT_MS,
    );
    await done({ offerId: offer.id });
  }

  if (progress.offerId && fields.amount && !progress.priceSent) {
    await withTimeout(
      createOfferPrice(
        projectId,
        optionId,
        progress.offerId,
        {
          amount: fields.amount,
          currency: fields.currency,
          tax_basis: fields.taxBasis,
          tax_rate: null,
          captured_on: fields.capturedOn,
          valid_until: null,
          source: "manual",
          source_reference: "",
        } as OfferPrice,
        key("price"),
      ),
      STEP_TIMEOUT_MS,
    );
    await done({ priceSent: true });
  }

  if (fields.requirementId && !progress.completed) {
    await withTimeout(
      completeOption(
        projectId,
        optionId,
        { requirement: fields.requirementId },
        key("complete"),
      ),
      STEP_TIMEOUT_MS,
    );
    await done({ completed: true });
  }

  if (capture.visitId) {
    await withTimeout(attachToVisit(capture, optionId), STEP_TIMEOUT_MS);
  }
  return optionId;
}

function photoName(photo: Blob): string {
  const extension = { "image/png": "png", "image/webp": "webp" }[photo.type] ?? "jpg";
  return `photo.${extension}`;
}
