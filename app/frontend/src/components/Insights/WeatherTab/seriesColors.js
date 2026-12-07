"use client";

/**
 * Explorer chart series colours (Figma checkbox rows 3509:116475 precipitation
 * / 4133:91018 temperature). Both charts draw from the same set, so they live
 * here rather than in each component — a station line and a station bar must
 * not drift apart. Raw hex because ECharts takes colours as values, not
 * Tailwind classes.
 *
 * `contrast` and `accent` are data-encoding hues (temperature parameters), not
 * brand, so they stay as literals. `satellite` is the CHIRPS series.
 */
export const SERIES_COLOR = {
  contrast: "#B10D0B",
  accent: "#E67E22",
  satellite: "#0284c7",
};

/**
 * Brand station colour, resolved from the live `--primary-color` at call time.
 *
 * ECharts paints to a canvas and can't take a CSS variable as a colour value,
 * and no brand hex may live in source (leak gate). So it is read from the
 * themed CSS custom property per render, and recolours with the operator's
 * palette. Off-DOM (SSR) it falls back to a neutral royal blue — the charts
 * only mount client-side after their data loads, so that value is never drawn.
 */
export const stationColor = () => {
  if (typeof document !== "undefined") {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue("--primary-color")
      .trim();
    if (value) {
      return value;
    }
  }
  return "#4169e1";
};
