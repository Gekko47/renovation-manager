import { api, ifMatch, unwrap } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { apiErrorMessage, hasCapability, type Paginated } from "../projects/api";

export { apiErrorMessage, hasCapability };
export type { Paginated };

/** The name may be left out when adding; the server always sends one back. */
export type ProductOption = components["schemas"]["ProductOption"] & { name: string };
type Answer<T> = Promise<{ data?: T; error?: unknown; response: Response }>;
const unwrapNamed = <T>(answer: Answer<unknown>) => unwrap<T>(answer as Answer<T>);
export type PatchedProductOption = components["schemas"]["PatchedProductOption"];
export type Offer = components["schemas"]["Offer"];
export type PatchedOffer = components["schemas"]["PatchedOffer"];
export type OfferPrice = components["schemas"]["OfferPrice"];
/** The fields a new price takes; the rest is set by the server. */
export type NewOfferPrice = Pick<
  OfferPrice,
  | "amount"
  | "currency"
  | "tax_basis"
  | "tax_rate"
  | "captured_on"
  | "valid_until"
  | "source"
  | "source_reference"
>;
export type Comparison = components["schemas"]["Comparison"];
export type ComparisonOption = components["schemas"]["ComparisonOption"];
export type OptionStatusTransition = components["schemas"]["OptionStatusTransition"];
export type CompleteOptionBody = components["schemas"]["CompleteOption"];
export type PreferredOfferBody = components["schemas"]["PreferredOffer"];
export type OptionStatus = components["schemas"]["ProductOption"]["status"];
export type DimensionUnit = components["schemas"]["DimensionUnitEnum"];
export type Availability = components["schemas"]["AvailabilityEnum"];
export type PriceSource = components["schemas"]["SourceEnum"];
export type TaxBasis = components["schemas"]["OfferPrice"]["tax_basis"];

export interface OptionListParams {
  requirement?: string;
  status?: OptionStatus;
  is_draft?: boolean;
  archived?: boolean;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
  include_rejected?: boolean;
}

export interface OfferListParams {
  archived?: boolean;
  supplier?: string;
  branch?: string;
  availability?: Availability;
  search?: string;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export async function listOptions(
  projectId: string,
  params: OptionListParams = {},
): Promise<Paginated<ProductOption>> {
  return unwrapNamed<Paginated<ProductOption>>(
    api.GET("/api/v1/projects/{project_id}/options/", {
      params: { path: { project_id: projectId }, query: params },
    }),
  );
}

export async function getOption(projectId: string, id: string): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.GET("/api/v1/projects/{project_id}/options/{id}/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

/** Create bodies use the generated partial (Patched*) types: server-owned
 * fields (id/project/status/preferred_offer/archived_*) are read-only in the
 * schema and must not be sent. The single cast at this API boundary satisfies
 * openapi-fetch's generated request-body type (which reuses the full schema). */
export type OptionCreateBody = PatchedProductOption;
export type OfferCreateBody = PatchedOffer;

/** Sent with writes the phone's upload queue may repeat (ADR 0066). */
function keyHeader(idempotencyKey?: string) {
  return idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined;
}

export async function createOption(
  projectId: string,
  body: OptionCreateBody,
  idempotencyKey?: string,
): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/", {
      params: { path: { project_id: projectId } },
      body: body as ProductOption,
      headers: keyHeader(idempotencyKey),
    }),
  );
}

export async function updateOption(
  projectId: string,
  id: string,
  body: PatchedProductOption,
  /** `updated_at` of the version that was edited; the save fails if it changed since. */
  version?: string,
): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.PATCH("/api/v1/projects/{project_id}/options/{id}/", {
      params: { path: { project_id: projectId, id }, header: ifMatch(version) },
      body,
    }),
  );
}

export async function completeOption(
  projectId: string,
  id: string,
  body: CompleteOptionBody,
  idempotencyKey?: string,
): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/{id}/complete/", {
      params: { path: { project_id: projectId, id } },
      body,
      headers: keyHeader(idempotencyKey),
    }),
  );
}

export async function changeOptionStatus(
  projectId: string,
  id: string,
  body: OptionStatusTransition,
): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/{id}/status/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function archiveOption(projectId: string, id: string): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/{id}/archive/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function restoreOption(projectId: string, id: string): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/{id}/restore/", {
      params: { path: { project_id: projectId, id } },
    }),
  );
}

export async function setPreferredOffer(
  projectId: string,
  id: string,
  body: PreferredOfferBody,
): Promise<ProductOption> {
  return unwrapNamed<ProductOption>(
    api.POST("/api/v1/projects/{project_id}/options/{id}/preferred-offer/", {
      params: { path: { project_id: projectId, id } },
      body,
    }),
  );
}

export async function listOffers(
  projectId: string,
  optionId: string,
  params: OfferListParams = {},
): Promise<Paginated<Offer>> {
  return unwrap<Paginated<Offer>>(
    api.GET("/api/v1/projects/{project_id}/options/{option_id}/offers/", {
      params: { path: { project_id: projectId, option_id: optionId }, query: params },
    }),
  );
}

export async function getOffer(projectId: string, optionId: string, id: string): Promise<Offer> {
  return unwrap<Offer>(
    api.GET("/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/", {
      params: { path: { project_id: projectId, option_id: optionId, id } },
    }),
  );
}

export async function createOffer(
  projectId: string,
  optionId: string,
  body: OfferCreateBody,
  idempotencyKey?: string,
): Promise<Offer> {
  return unwrap<Offer>(
    api.POST("/api/v1/projects/{project_id}/options/{option_id}/offers/", {
      params: { path: { project_id: projectId, option_id: optionId } },
      body: body as Offer,
      headers: keyHeader(idempotencyKey),
    }),
  );
}

export async function updateOffer(
  projectId: string,
  optionId: string,
  id: string,
  body: PatchedOffer,
): Promise<Offer> {
  return unwrap<Offer>(
    api.PATCH("/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/", {
      params: { path: { project_id: projectId, option_id: optionId, id } },
      body,
    }),
  );
}

export async function archiveOffer(projectId: string, optionId: string, id: string): Promise<Offer> {
  return unwrap<Offer>(
    api.POST("/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/archive/", {
      params: { path: { project_id: projectId, option_id: optionId, id } },
    }),
  );
}

export async function restoreOffer(projectId: string, optionId: string, id: string): Promise<Offer> {
  return unwrap<Offer>(
    api.POST("/api/v1/projects/{project_id}/options/{option_id}/offers/{id}/restore/", {
      params: { path: { project_id: projectId, option_id: optionId, id } },
    }),
  );
}

export async function listOfferPrices(
  projectId: string,
  optionId: string,
  offerId: string,
): Promise<Paginated<OfferPrice>> {
  return unwrap<Paginated<OfferPrice>>(
    api.GET("/api/v1/projects/{project_id}/options/{option_id}/offers/{offer_id}/prices/", {
      params: {
        path: { project_id: projectId, option_id: optionId, offer_id: offerId },
      },
    }),
  );
}

export async function createOfferPrice(
  projectId: string,
  optionId: string,
  offerId: string,
  body: NewOfferPrice,
  idempotencyKey?: string,
): Promise<OfferPrice> {
  return unwrap<OfferPrice>(
    api.POST("/api/v1/projects/{project_id}/options/{option_id}/offers/{offer_id}/prices/", {
      params: {
        path: { project_id: projectId, option_id: optionId, offer_id: offerId },
      },
      // The generated request type also lists the read-only fields.
      body: body as OfferPrice,
      headers: keyHeader(idempotencyKey),
    }),
  );
}

export async function getComparison(
  projectId: string,
  requirementId: string,
  includeRejected = false,
): Promise<Comparison> {
  return unwrap<Comparison>(
    api.GET("/api/v1/projects/{project_id}/requirements/{id}/comparison/", {
      params: {
        path: { project_id: projectId, id: requirementId },
        query: includeRejected ? { include_rejected: true } : undefined,
      },
    }),
  );
}
