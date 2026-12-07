"use client";

import React from "react";
import { Line } from "akvo-charts";
import { stationColor } from "../WeatherTab/seriesColors";
import { formatMonthLabel } from "./IndicatorRow";

// Semantic "extreme weather / drought" hue — a data-encoding red, not brand.
const EXTREME_COLOR = "#B10D0B";

/**
 * Indicator-activity line chart (rain-leaning vs extreme-weather-leaning
 * indicator counts per monthly report).
 *
 * Isolated into its own module so IksTab can load it via
 * dynamic(() => import("./IksActivityChart"), { ssr: false }) — akvo-charts
 * touches `window` at import time and is not SSR-safe.
 */
const IksActivityChart = ({
  months = [],
  rainData = [],
  extremeData = [],
  showRain = true,
  showDrought = true,
}) => {
  // Brand hue resolved from the live --primary-color (no brand hex in source).
  const brand = stationColor();

  const series = [
    {
      name: "Rainfall Predictors (Section B)",
      type: "line",
      data: rainData,
      itemStyle: { color: brand },
      lineStyle: { width: 2 },
      symbol: "circle",
      symbolSize: 6,
      smooth: true,
      areaStyle: { color: brand, opacity: 0.12 },
    },
    {
      name: "Extreme Weather (Section C)",
      type: "line",
      data: extremeData,
      itemStyle: { color: EXTREME_COLOR },
      lineStyle: { width: 2 },
      symbol: "circle",
      symbolSize: 6,
      smooth: true,
      areaStyle: {
        color: {
          type: "linear",
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: "rgba(177, 13, 11, 0.15)" },
            { offset: 1, color: "rgba(177, 13, 11, 0.01)" },
          ],
        },
      },
    },
  ];

  const rawConfig = {
    tooltip: {
      trigger: "axis",
      backgroundColor: "#ffffff",
      borderColor: "#e5e7eb",
      borderWidth: 1,
      textStyle: { color: "#1f2937", fontSize: 13 },
      padding: [8, 12],
    },
    legend: {
      show: false,
    },
    grid: {
      top: 25,
      left: "3%",
      right: "4%",
      bottom: "10%",
      containLabel: true,
    },
    xAxis: {
      type: "category",
      boundaryGap: false,
      data: months.map(formatMonthLabel),
      axisLine: { lineStyle: { color: "#e5e7eb" } },
      axisLabel: { color: "#6b7280", rotate: 30 },
    },
    yAxis: {
      type: "value",
      axisLine: { show: false },
      axisTick: { show: false },
      splitLine: { lineStyle: { color: "#e5e7eb", type: "dashed" } },
      axisLabel: { color: "#6b7280" },
    },
    series: series.filter(
      (s, i) => (i === 0 && showRain) || (i === 1 && showDrought),
    ),
  };

  return <Line rawConfig={rawConfig} />;
};

export default IksActivityChart;
