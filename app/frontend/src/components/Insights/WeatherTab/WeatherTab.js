"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { Alert } from "antd";
import dayjs from "dayjs";
import classNames from "classnames";
import { api } from "@/lib/api";
import { useAdminLabel } from "@/lib/useAdminLabel";
import useWeatherNormals from "@/hooks/useWeatherNormals";
import AdministrationHeader from "../AdministrationHeader";
import TabLoader from "../TabLoader";
import MetricItemCard from "./MetricItemCard";

// akvo-charts wraps ECharts, which touches `window` at import time — not
// SSR-safe. Load the chart components client-side only (same pattern as the
// hub's Leaflet maps) so the Insights route renders on the server.
const PrecipitationChart = dynamic(() => import("./PrecipitationChart"), {
  ssr: false,
});
const TemperatureChart = dynamic(() => import("./TemperatureChart"), {
  ssr: false,
});

const findCard = (stats, key) =>
  stats?.data?.find((d) => d.key === key) ?? null;

const amount = (card, fallbackUnits = "mm") =>
  card?.value == null ? "—" : `${card.value} ${card.units ?? fallbackUnits}`;

const monthLabel = (period) =>
  period ? dayjs(period, "YYYY-MM").format("MMMM YYYY") : "";

/**
 * Weather Stations Explorer (Figma 3509:110107).
 *
 * Cards, chart series and 30-year normals all come from the public /weather
 * endpoints, keyed by administration.
 */
const WeatherTab = ({
  administrationName,
  administrationId,
  region = "",
  zone = "",
}) => {
  const adminLabel = useAdminLabel();
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const normals = useWeatherNormals(administrationId);

  useEffect(() => {
    if (!administrationId) {
      setLoading(false);
      return undefined;
    }
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api(
          "GET",
          `/weather/administrations/${administrationId}/stats`,
        );
        if (!cancelled) {
          setStats(res);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [administrationId]);

  if (loading) {
    return <TabLoader tip="Loading weather data..." />;
  }

  const satDiff = findCard(stats, "station_satellite_difference");
  const lastMonth = findCard(stats, "precipitation_last_month");
  const total12m = findCard(stats, "precipitation_12m");
  const completeness = findCard(stats, "completeness_12m");
  const isTwgLocked =
    completeness?.value == null && completeness?.meta?.reason === "twg_only";
  const noStationData = stats?.data === null;

  return (
    <div className="w-full bg-white border border-cardBorder border-t-0">
      <AdministrationHeader
        name={administrationName}
        region={region}
        zone={stats?.value?.zone || zone}
        dclass={stats?.value?.dclass?.category ?? null}
      />

      {error && (
        <div className="p-4">
          <Alert
            type="error"
            showIcon
            message="Could not load weather data"
            description={error.message}
          />
        </div>
      )}

      {noStationData && (
        <div className="p-4">
          <Alert
            type="info"
            showIcon
            message="No data available"
            description={`No weather station has reported data for this ${adminLabel.one.toLowerCase()} in this period.`}
          />
        </div>
      )}

      <div
        className={classNames(
          "grid grid-cols-1 md:grid-cols-2 gap-px border-b border-cardBorder bg-cardBorder",
          {
            "xl:grid-cols-4": !isTwgLocked,
            "xl:grid-cols-3": isTwgLocked,
          },
        )}
      >
        <MetricItemCard
          label={satDiff?.label ?? "Difference between station and satellite"}
          value={amount(satDiff)}
          footnote={
            satDiff?.value != null
              ? // backend contract key (v1_weather services.py) is still
                // `anchor_inkhundla`; read it verbatim — the displayed value is
                // a station/admin name, not the literal word.
                `${monthLabel(satDiff.meta?.period)} · vs ${satDiff.meta?.comparator} over ${satDiff.meta?.anchor_inkhundla}`
              : satDiff?.meta?.reason === "satellite_not_published"
                ? "Satellite data not yet published"
                : satDiff?.meta?.reason === "incomplete_station_month"
                  ? "Too few station reporting days"
                  : "No station data"
          }
        />

        <MetricItemCard
          label={lastMonth?.label ?? "Total precipitation last month"}
          value={amount(lastMonth)}
          footnote={monthLabel(lastMonth?.meta?.period) || "station observed"}
        />
        <MetricItemCard
          label={total12m?.label ?? "12-month total precipitation"}
          value={amount(total12m)}
          footnote="station observed"
          footnoteHint={
            total12m?.meta?.months_covered != null &&
            total12m.meta.months_covered < 12
              ? `Since first record (${total12m.meta.months_covered} months) — fewer than 12 months of data.`
              : ""
          }
        />
        {!isTwgLocked && (
          <MetricItemCard
            label={completeness?.label ?? "Data completeness"}
            value={
              completeness?.value == null
                ? "—"
                : `${Math.round(completeness.value * 100)}%`
            }
            footnote="Share of the last 12 months the station reported data."
            footnoteHint={
              completeness?.meta?.months_with_data != null
                ? `Reported in ${completeness.meta.months_with_data} of the last ${completeness.meta.window_months} months.`
                : ""
            }
          />
        )}
      </div>

      <PrecipitationChart
        administrationId={administrationId}
        normals={normals}
      />
      <TemperatureChart administrationId={administrationId} normals={normals} />
    </div>
  );
};

export default WeatherTab;
