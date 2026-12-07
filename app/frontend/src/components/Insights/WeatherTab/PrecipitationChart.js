"use client";

import { useState } from "react";
import { Bar } from "akvo-charts";
import { Checkbox, ConfigProvider } from "antd";
import useWeatherSeries from "@/hooks/useWeatherSeries";
import ChartCard from "./ChartCard";
import { SERIES_COLOR, stationColor } from "./seriesColors";
import {
  findWeatherSeries,
  lastNMonths,
  normalAt,
  periodLabels,
  stationProvenance,
} from "@/lib/helper";

const SATELLITE_COLOR = SERIES_COLOR.satellite;
const STATION_NAME = "Station monthly total";
const SATELLITE_NAME = "CHIRPS observed";
const NORMAL_NAME = "30-year average";

const NORMAL_DECAL = {
  color: "rgba(255, 255, 255, 0.85)",
  dashArrayX: [1, 0], // unbroken along x …
  dashArrayY: [4, 4], // … 4px stripe / 4px gap along y
  rotation: -Math.PI / 4, // -45° = the reference figure's diagonal
};

const NORMAL_OPACITY = 0.7;

const HATCH_GRADIENT =
  "repeating-linear-gradient(-45deg, rgba(255,255,255,.85) 0 2px," +
  " transparent 2px 5px)";

/**
 * Monthly precipitation bars (Figma 3509:110472): observed station totals
 * against CHIRPS observed satellite totals and the 30-year average.
 *
 * All series are live — normals come from /normals, CHIRPS observed from
 * /series.
 */
const PrecipitationChart = ({ administrationId, normals }) => {
  const [range, setRange] = useState(() => lastNMonths(12));
  const [showStation, setShowStation] = useState(true);
  const [showSatellite, setShowSatellite] = useState(true);
  const [showNormals, setShowNormals] = useState(true);
  const { data, loading } = useWeatherSeries(administrationId, range);

  const STATION_COLOR = stationColor();
  const hatchMarker =
    `<span style="display:inline-block;margin-right:4px;border-radius:10px;` +
    `width:10px;height:10px;background-color:${STATION_COLOR};` +
    `background-image:${HATCH_GRADIENT};opacity:${NORMAL_OPACITY};"></span>`;

  const series = findWeatherSeries(data, "precipitation_monthly");
  const satelliteSeries = findWeatherSeries(
    data,
    "precipitation_satellite_monthly",
  );
  const points = series?.data ?? [];
  const periods = points.map((p) => p.period);
  const units = series?.units ?? "mm";
  const provenance = stationProvenance(data?.meta);
  const normalsSeries = findWeatherSeries(normals, "precipitation_normal_30y");
  const dataset = normals?.meta?.datasets?.precipitation;

  const chartSeries = [];
  if (showStation) {
    chartSeries.push({
      name: STATION_NAME,
      type: "bar",
      data: points.map((p) => p.value),
      itemStyle: { color: STATION_COLOR },
      barMaxWidth: 42,
    });
  }
  if (showSatellite && satelliteSeries) {
    chartSeries.push({
      name: SATELLITE_NAME,
      type: "bar",
      data: (satelliteSeries.data ?? []).map((p) => p.value),
      itemStyle: { color: SATELLITE_COLOR },
      barMaxWidth: 42,
    });
  }
  if (showNormals && normalsSeries) {
    chartSeries.push({
      name: NORMAL_NAME,
      type: "bar",
      data: periods.map((p) => normalAt(normalsSeries, p)),
      itemStyle: {
        color: STATION_COLOR,
        decal: NORMAL_DECAL,
        opacity: NORMAL_OPACITY,
      },
      barMaxWidth: 42,
    });
  }

  const rawConfig = {
    grid: { top: 16, right: 16, bottom: 24, left: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      formatter: (params) => {
        const rows = params
          .map((p) => {
            const value = p.value == null ? "No data" : `${p.value} ${units}`;
            const marker =
              p.seriesName === NORMAL_NAME ? hatchMarker : p.marker;
            return (
              `<div>${marker}${p.seriesName}` +
              `<b style="float:right;margin-left:20px">${value}</b></div>`
            );
          })
          .join("");
        return `${params[0]?.axisValueLabel ?? ""}${rows}`;
      },
    },
    legend: { show: false },
    xAxis: {
      type: "category",
      data: periodLabels(periods),
      axisLabel: { color: "#6b7280", fontSize: 11 },
      axisLine: { lineStyle: { color: "#e5e7eb" } },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: "#6b7280", fontSize: 11 },
      splitLine: { lineStyle: { color: "#f1f5f9" } },
    },
    series: chartSeries,
  };

  const subtitle = [
    `${units} / month · station rain gauge & CHIRPS satellite compared with the 30-year average`,
    dataset,
    provenance,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <ChartCard
      title="Precipitation"
      subtitle={subtitle}
      range={range}
      onRangeChange={setRange}
      loading={loading}
      isEmpty={!points.length}
      emptyText="No station data available for this period"
      controls={
        <ConfigProvider theme={{ token: { colorPrimary: STATION_COLOR } }}>
          <div className="flex flex-wrap gap-x-6 gap-y-2 items-center">
            <Checkbox
              checked={showStation}
              onChange={(e) => setShowStation(e.target.checked)}
            >
              <span className="text-sm">{STATION_NAME}</span>
            </Checkbox>
            <ConfigProvider
              theme={{ token: { colorPrimary: SATELLITE_COLOR } }}
            >
              <Checkbox
                checked={showSatellite}
                disabled={!satelliteSeries}
                onChange={(e) => setShowSatellite(e.target.checked)}
              >
                <span className="text-sm">{SATELLITE_NAME}</span>
              </Checkbox>
            </ConfigProvider>
            <Checkbox
              className="edm-checkbox-hatched"
              style={{
                "--hatch-gradient": HATCH_GRADIENT,
                "--hatch-opacity": NORMAL_OPACITY,
              }}
              checked={showNormals}
              disabled={!normalsSeries}
              onChange={(e) => setShowNormals(e.target.checked)}
            >
              <span className="text-sm">{NORMAL_NAME}</span>
            </Checkbox>
          </div>
        </ConfigProvider>
      }
    >
      <Bar rawConfig={rawConfig} />
    </ChartCard>
  );
};

export default PrecipitationChart;
