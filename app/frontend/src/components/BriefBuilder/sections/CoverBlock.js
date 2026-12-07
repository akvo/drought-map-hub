"use client";

import dayjs from "dayjs";
import MetricItemCard from "@/components/Insights/WeatherTab/MetricItemCard";
import {
  DROUGHT_CATEGORY_CODE,
  DROUGHT_CATEGORY_COLOR,
  DROUGHT_CATEGORY_LABEL,
  DROUGHT_CATEGORY_VALUE,
} from "@/static/config";
import { textOn } from "@/lib/helper";

const zoneLabel = (zone) =>
  (zone || "")
    .toLowerCase()
    .trim()
    .split("_")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");

const num = (value) => (value == null ? "—" : value.toLocaleString());

/**
 * Cover header + KPI tiles.
 *
 * One component for what the catalogue lists as two, because the design draws
 * them as one block and each can be ticked without the other — splitting them
 * into separate files would duplicate the D-class and period resolution.
 *
 * TWO tiles. The validated D-class is the header chip rather than a tile, and
 * every figure comes from the `/risk-levels/{id}` payload useBriefData already
 * holds, so the admin-only indicators endpoint never has to be touched.
 */
const CoverBlock = ({
  showHeader,
  showTiles,
  name,
  region,
  zone,
  cdi,
  risk,
}) => {
  const category = cdi?.value?.dclass?.category ?? DROUGHT_CATEGORY_VALUE.none;
  const chipBg = DROUGHT_CATEGORY_COLOR[category] ?? "#ffffff";
  const period = cdi?.value?.period ?? cdi?.data?.[0]?.meta?.period ?? null;
  const publishedAt = period
    ? dayjs(period, "YYYY-MM").format("D MMMM YYYY")
    : null;

  const exposureRow = (key) =>
    (risk?.exposure?.data ?? []).find((r) => r.key === key) ?? null;

  const area = risk?.administration?.area_km2 ?? null;
  const population = exposureRow("population");
  const susceptibility = risk?.vulnerability?.value;

  const seededRisk = risk?.source?.is_placeholder === true;
  const seededHint =
    "The indicator row behind this figure is seeded, not curated — real " +
    "output from the scoring pipeline, but its source is a placeholder.";

  return (
    <div>
      {showHeader && (
        <div className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span
              style={{ backgroundColor: chipBg, color: textOn(chipBg) }}
              className="inline-flex items-center gap-2 rounded px-2 py-0.5 text-sm font-semibold"
            >
              {DROUGHT_CATEGORY_CODE[category]}
              <span className="font-normal">
                {DROUGHT_CATEGORY_LABEL[category]}
              </span>
            </span>
            {publishedAt && (
              <span className="rounded border border-cardBorder px-2 py-0.5 text-sm text-neutral-600">
                Published: {publishedAt}
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="mb-0 text-2xl font-bold leading-[30px] text-neutral-800">
              {name}
            </h2>
            {area != null && (
              <span className="text-xl font-semibold text-neutral-800">
                {num(area)} km²
              </span>
            )}
          </div>
          <p className="mb-0 text-base text-[#606060]">
            {[
              region && `${region} region`,
              zoneLabel(zone) && `${zoneLabel(zone)} agro-climatic zone`,
            ]
              .filter(Boolean)
              .join(" | ")}
          </p>
        </div>
      )}

      {showTiles && (
        <div className="grid grid-cols-1 gap-px border-y border-cardBorder print:border-x bg-cardBorder sm:grid-cols-2">
          <MetricItemCard
            label="People exposed"
            value={num(population?.value ?? null)}
            footnote="people exposed this cycle"
            isPlaceholder={seededRisk}
            placeholderHint={seededHint}
          />
          <MetricItemCard
            label="Susceptibility"
            value={susceptibility == null ? "—" : susceptibility.toFixed(2)}
            footnote="to drought (IPC)"
          />
        </div>
      )}
    </div>
  );
};

export default CoverBlock;
