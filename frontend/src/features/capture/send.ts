import { createAssetLink, uploadAssetXhr } from "@/features/media/api";
import {
  completeOption,
  createOffer,
  createOfferPrice,
  createOption,
  updateOption,
  type OfferPrice,
} from "@/features/products/api";
import { createRequirement } from "@/features/requirements/api";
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

/** Where it goes. Missing on captures kept by a version before `v1.0.0-rc4`. */
export interface CapturePlace {
  /** Empty only for a photo without any place yet. */
  roomId: string;
  /** The type of an item to make first; empty when the item exists or is not known. */
  categoryId: string;
  itemName: string;
  /**
   * - `alternative`: a new alternative of the item
   * - `item`: only the item, nothing to compare yet
   * - `room`: a photo of the room itself
   * - `later`: the photo waits under Photos until someone chooses its item
   */
  as: "alternative" | "item" | "room" | "later";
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
  /** The item made for this capture. */
  itemId?: string | null;
  /** How many of the further photos have arrived. */
  morePhotosSent?: number;
  /** The photo that was on the server already has moved here. */
  photoMoved?: boolean;
}

export interface Capture {
  /** Also the prefix of every idempotency key, so a repeat is never a duplicate. */
  id: string;
  projectId: string;
  visitId: string;
  fields: CaptureFields;
  photo: Blob | null;
  /** Further photos of the same thing. */
  morePhotos?: Blob[];
  /** A photo that is on the server already and gets its place now. */
  uploadedPhotoId?: string;
  place?: CapturePlace;
  /** What to call it while it has no name, such as "Kitchen, Flooring". */
  title?: string;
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

/** The name typed in, or else where it goes. */
export function captureTitle({ fields, title }: Capture): string {
  return fields.name || title || "Photo";
}

/** What was saved, to open it afterwards. */
export interface SentCapture {
  itemId: string;
  optionId: string;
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

/** Add the alternative and its item to the visit, keeping everything already there. */
async function attachToVisit(
  capture: Capture,
  optionId: string,
  itemId: string,
): Promise<void> {
  try {
    const visit = await getVisit(capture.projectId, capture.visitId);
    const options = new Set(visit.options ?? []);
    if (optionId) options.add(optionId);
    const requirements = new Set(visit.requirements ?? []);
    if (itemId) requirements.add(itemId);
    await updateVisit(capture.projectId, capture.visitId, {
      options: [...options],
      requirements: [...requirements],
    });
  } catch (error) {
    // The visit was archived meanwhile. The alternative itself is saved.
    if (error instanceof ApiError && [404, 409].includes(error.status)) return;
    throw error;
  }
}

/**
 * Send one capture: item, alternative, photos, price at the store, visit.
 * Reports progress after each confirmed step; throws on the first failure.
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
): Promise<SentCapture> {
  const { projectId, fields, place } = capture;
  const progress = { ...capture.progress };
  const key = (step: string) => `${capture.id}:${step}`;
  const done = async (update: Partial<CaptureProgress>) => {
    Object.assign(progress, update);
    await onStep?.({ ...capture, progress: { ...progress } });
  };
  const upload = (
    photo: Blob,
    step: string,
    link: Partial<Parameters<typeof uploadAssetXhr>[2]> = {},
  ) =>
    withTimeout(
      uploadAssetXhr(
        projectId,
        new File([photo], photoName(photo), { type: photo.type }),
        { kind: "photo", label: captureTitle(capture), visibility: "internal", ...link },
        onPhotoProgress,
        key(step),
      ),
      PHOTO_TIMEOUT_MS,
    );
  /** Sends every photo that has not arrived yet, each linked to the same place. */
  const sendPhotos = async (link?: {
    link_type: "room" | "product_option";
    link_id: string;
    needs_place?: boolean;
  }) => {
    if (capture.uploadedPhotoId && link && !progress.photoMoved) {
      await withTimeout(
        movePhoto(projectId, capture.uploadedPhotoId, link),
        STEP_TIMEOUT_MS,
      );
      await done({ photoMoved: true });
    }
    if (capture.photo && !progress.photoSent) {
      await upload(capture.photo, "photo", link);
      await done({ photoSent: true });
    }
    const more = capture.morePhotos ?? [];
    for (let index = progress.morePhotosSent ?? 0; index < more.length; index += 1) {
      await upload(more[index], `photo${index + 2}`, link);
      await done({ morePhotosSent: index + 1 });
    }
  };

  if (capture.sort && capture.photo) {
    if (!progress.assetId) {
      const asset = await upload(capture.photo, "photo");
      await done({ assetId: asset.id });
    }
    await withTimeout(
      addSortPhoto(
        projectId,
        {
          asset: progress.assetId as string,
          supplier: fields.supplierId || null,
          requirement: fields.requirementId || null,
          // Older captures did not know the room; keep their request as it was.
          ...(place?.roomId ? { room: place.roomId } : {}),
          taken_at: capture.sort.takenAt,
        },
        key("sort"),
      ),
      STEP_TIMEOUT_MS,
    );
    return { itemId: "", optionId: "" };
  }

  if (place?.as === "room" || place?.as === "later") {
    await sendPhotos(
      place.roomId
        ? {
            link_type: "room",
            link_id: place.roomId,
            ...(place.as === "later" ? { needs_place: true } : {}),
          }
        : undefined,
    );
    return { itemId: "", optionId: "" };
  }

  let itemId = fields.requirementId || progress.itemId || "";
  if (place && !itemId) {
    const item = await withTimeout(
      createRequirement(
        projectId,
        {
          room: place.roomId,
          category: place.categoryId,
          quantity: "1",
          ...(place.itemName ? { name: place.itemName } : {}),
        },
        key("item"),
      ),
      STEP_TIMEOUT_MS,
    );
    itemId = item.id;
    await done({ itemId });
  }
  if (place?.as === "item") {
    if (capture.visitId) {
      await withTimeout(attachToVisit(capture, "", itemId), STEP_TIMEOUT_MS);
    }
    return { itemId, optionId: "" };
  }

  const text = { name: fields.name, description: fields.description, barcode: fields.barcode };
  // Without a name the server names it after its item, such as "Flooring 2".
  const { name, ...unnamed } = text;
  const placedText = name ? text : unnamed;
  if (!progress.optionId) {
    const created = await withTimeout(
      createOption(
        projectId,
        place ? { ...placedText, requirement: itemId } : { ...text, is_draft: true },
        key("product"),
      ),
      STEP_TIMEOUT_MS,
    );
    await done({ optionId: created.id, completed: Boolean(place) });
  } else if (progress.textChanged) {
    await withTimeout(
      updateOption(
        projectId,
        progress.optionId,
        place && progress.completed
          ? { ...placedText, requirement: itemId }
          : place
            ? placedText
            : text,
      ),
      STEP_TIMEOUT_MS,
    );
    await done({ textChanged: false });
  }
  const optionId = progress.optionId as string;

  await sendPhotos({ link_type: "product_option", link_id: optionId });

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

  if (itemId && !progress.completed) {
    await withTimeout(
      completeOption(projectId, optionId, { requirement: itemId }, key("complete")),
      STEP_TIMEOUT_MS,
    );
    await done({ completed: true });
  }

  if (capture.visitId) {
    await withTimeout(attachToVisit(capture, optionId, itemId), STEP_TIMEOUT_MS);
  }
  return { itemId, optionId };
}

/** A photo has one place: the server takes it out of the old one. */
async function movePhoto(
  projectId: string,
  assetId: string,
  link: { link_type: "room" | "product_option"; link_id: string; needs_place?: boolean },
): Promise<void> {
  try {
    await createAssetLink(projectId, assetId, {
      target_type: link.link_type,
      target_id: link.link_id,
      sort_order: 0,
      is_cover: false,
      needs_place: Boolean(link.needs_place),
    });
  } catch (error) {
    // An earlier attempt arrived although its answer did not.
    if (error instanceof ApiError && /already linked/i.test(error.message)) return;
    throw error;
  }
}

function photoName(photo: Blob): string {
  const extension = { "image/png": "png", "image/webp": "webp" }[photo.type] ?? "jpg";
  return `photo.${extension}`;
}
