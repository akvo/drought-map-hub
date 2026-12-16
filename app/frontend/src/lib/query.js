/**
 * Review-queue filter adapter.
 *
 * The design has ONE segmented control over TWO server params: the confidence
 * chips set `confidence`, "Review completed" sets `reviewed`. Table and map take
 * the same query string (the table adds `page`), so they can never drift.
 *
 * No "use client" — the server page and the client container both import this.
 */
import { PAGE_SIZE } from "@/static/config";

export const QUEUE_FILTERS = [
  { label: "All", value: "all" },
  { label: "Low confidence", value: "low" },
  { label: "Medium confidence", value: "medium" },
  { label: "High confidence", value: "high" },
  { label: "Review completed", value: "reviewed" },
];

export const DEFAULT_QUEUE_STATE = {
  search: "",
  filter: "all",
  region: "",
  zone: "",
  page: 1,
};

/** Segmented value -> server params. */
const filterParams = (filter) => {
  if (filter === "reviewed") {
    return { reviewed: "true" };
  }
  if (filter && filter !== "all") {
    return { confidence: filter };
  }
  return {};
};

/** Queue state -> query string. `page` is only for the table. */
export const buildQueueQuery = (state = {}, { withPage = false } = {}) => {
  const { search, filter, region, zone, page } = {
    ...DEFAULT_QUEUE_STATE,
    ...state,
  };
  const params = new URLSearchParams({
    ...filterParams(filter),
    ...(search ? { search } : {}),
    ...(region ? { region } : {}),
    ...(zone ? { zone } : {}),
    ...(withPage ? { page: String(page) } : {}),
  });
  return params.toString();
};

/**
 * Bulk accept: stamp the computed class onto every high-confidence admin unit,
 * leaving every other existing suggestion untouched. An UPSERT — the review PUT
 * replaces the whole array, and the accepted units are precisely the ones the
 * reviewer has NOT touched yet, so they are appended, not just flipped in place.
 * A plain `base.map` could only update rows already in `base`, so it accepted
 * nothing on the rows that mattered.
 */
export const mergeAcceptedRows = (base = [], rows = []) => {
  const accepted = new Map(rows.map((row) => [row.administration_id, row]));
  const merged = base.map((value) => {
    const row = accepted.get(value?.administration_id);
    if (!row) {
      return value;
    }
    accepted.delete(value.administration_id);
    return { ...value, category: row.cdi_class, reviewed: true };
  });
  // Accepted units with no prior suggestion — the common case — are added.
  accepted.forEach((row) => {
    merged.push({
      administration_id: row.administration_id,
      category: row.cdi_class,
      reviewed: true,
    });
  });
  return merged;
};

/**
 * Link back into the review queue, optionally landing on the page that holds
 * `index` so the individual page's Back / Prev / Next return to the same page
 * the reviewer was on (not page 1). Shared by the queue table and the
 * individual review page.
 */
export const queueHref = (reviewId, queueQuery = "", index = -1) => {
  const params = new URLSearchParams(queueQuery);
  if (index >= 0) {
    params.set("page", String(Math.floor(index / PAGE_SIZE) + 1));
  }
  const query = params.toString();
  return `/reviews/${reviewId}${query ? `?${query}` : ""}`;
};

/** URL searchParams -> queue state (server and client read the same way). */
export const parseQueueState = (searchParams = {}) => ({
  search: searchParams.search || "",
  filter: QUEUE_FILTERS.some((f) => f.value === searchParams.filter)
    ? searchParams.filter
    : "all",
  region: searchParams.region || "",
  zone: searchParams.zone || "",
  page: Number(searchParams.page) > 0 ? Number(searchParams.page) : 1,
});
