// Static reference content for the public /methodology page.
//
// Generic CDI methodology (country-agnostic): the input datasets, the
// percentile method behind each drought class, and the monthly workflow. The
// class table renders <DroughtScore/>, which reads the ramp from static/config
// so the chips can never disagree with the map. No brand literals, no bespoke
// SVG assets — step/note glyphs are AntD icons chosen in the page.

import { DROUGHT_CATEGORY_VALUE } from "@/static/config";

export const heroConfig = {
  title: "CDI methodology",
  description:
    "How the Combined Drought Indicator is computed — the input datasets, " +
    "the percentile method behind each drought class, and the monthly " +
    "validation workflow.",
};

export const indicatorsConfig = {
  title: "The four input datasets",
  description:
    "The CDI combines four drought-relevant datasets into a single map using " +
    "a weighted average. The weights can be adjusted per instance to reflect " +
    "regional characteristics or to account for missing data.",
  items: [
    {
      key: "esi",
      title: "Evaporative Stress Index (ESI)",
      description:
        "Captures water and evapotranspiration stress in vegetation.",
    },
    {
      key: "evi2",
      title: "Enhanced Vegetation Index 2 (EVI2)",
      description: "Captures vegetation health and greenness.",
    },
    {
      key: "spi",
      title: "Standardized Precipitation Index (SPI)",
      description: "Assesses rainfall deficits.",
    },
    {
      key: "sm",
      title: "Soil Moisture",
      description: "Reflects water availability for crops and plants.",
    },
  ],
};

export const categoriesConfig = {
  title: "Drought classes and percentiles",
  description: [
    "CDI classes are relative: they compare current conditions to a long-term " +
      "historical baseline (40+ years where available) for each location, " +
      "answering how rare or severe current conditions are for that area.",
    "Each class corresponds to a percentile band of the CDI. A lower " +
      "percentile means drier-than-usual conditions for that location and " +
      "time of year.",
  ],
  columns: [
    { key: "level", label: "Class", type: "drought", width: 110 },
    { key: "description", label: "Description", width: 200 },
    { key: "percentile", label: "CDI percentile" },
    { key: "meaning", label: "Meaning" },
  ],
  rows: [
    {
      level: DROUGHT_CATEGORY_VALUE.normal,
      description: "Normal or wet",
      percentile: "> 30.01",
      meaning: "Common or wetter-than-average",
    },
    {
      level: DROUGHT_CATEGORY_VALUE.d0,
      description: "Abnormally dry",
      percentile: "20.01 – 30.00",
      meaning: "Drier than usual, but not yet drought",
    },
    {
      level: DROUGHT_CATEGORY_VALUE.d1,
      description: "Moderate drought",
      percentile: "10.01 – 20.00",
      meaning: "Unusual dryness — about 1 in 5 years",
    },
    {
      level: DROUGHT_CATEGORY_VALUE.d2,
      description: "Severe drought",
      percentile: "5.01 – 10.00",
      meaning: "Rarely this dry — under 10% of the time",
    },
    {
      level: DROUGHT_CATEGORY_VALUE.d3,
      description: "Extreme drought",
      percentile: "2.01 – 5.00",
      meaning: "Extreme dryness — only about 2–5% of years",
    },
    {
      level: DROUGHT_CATEGORY_VALUE.d4,
      description: "Exceptional drought",
      percentile: "0.00 – 2.00",
      meaning: "Among the driest conditions on record",
    },
  ],
};

export const notesConfig = {
  title: "Notes on reading the CDI",
  description: "Three points matter when interpreting the maps.",
  items: [
    {
      key: "relative",
      title:
        "Classes are relative to each location's own history, not a fixed " +
        "national threshold — so the same class can mean different absolute " +
        "conditions in different areas.",
    },
    {
      key: "weights",
      title:
        "Input weights are configurable, and the mean is taken over whichever " +
        "datasets are available for a cycle, so a missing source does not " +
        "silence the indicator.",
    },
    {
      key: "lag",
      title:
        "The CDI publishes one to two months in arrears, because it waits for " +
        "the slowest input dataset to become available for the period.",
    },
  ],
};
