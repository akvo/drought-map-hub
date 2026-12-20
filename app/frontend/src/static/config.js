import tokens from "@/static/tokens";

export const DEFAULT_CENTER = [0, 0];

// Eswatini default admin-unit noun (DIH-6). Used wherever `admin_label` is
// absent from config (cookie predates the field, or no country set one).
export const ADMIN_LABEL_DEFAULT = { one: "Inkhundla", many: "Tinkhundla" };

export const USER_ROLES = {
  admin: 1,
  reviewer: 2,
  // Citizen-science observer (optional weather module). Mirrors the backend
  // UserRoleTypes.observer (= 3); gates the /citizen-weather observer surface.
  observer: 3,
};

export const HOME_PAGE = {
  [USER_ROLES.admin]: "/publications",
  [USER_ROLES.reviewer]: "/reviews",
};

export const PAGE_SIZE = 10;

export const DROUGHT_CATEGORY_VALUE = {
  normal: 0,
  d0: 1,
  d1: 2,
  d2: 3,
  d3: 4,
  d4: 5,
  none: -9999,
};

export const DROUGHT_CATEGORY_COLOR = {
  [DROUGHT_CATEGORY_VALUE.normal]: "#b9f8cf",
  [DROUGHT_CATEGORY_VALUE.d0]: "#ffff00",
  [DROUGHT_CATEGORY_VALUE.d1]: "#fbd47f",
  [DROUGHT_CATEGORY_VALUE.d2]: "#ffaa00",
  [DROUGHT_CATEGORY_VALUE.d3]: "#e60000",
  [DROUGHT_CATEGORY_VALUE.d4]: "#730000",
  [DROUGHT_CATEGORY_VALUE.none]: "#ffffff",
};

export const DROUGHT_CATEGORY_LABEL = {
  [DROUGHT_CATEGORY_VALUE.normal]: "Wet/normal conditions",
  [DROUGHT_CATEGORY_VALUE.d0]: "D0 Abnormally Dry",
  [DROUGHT_CATEGORY_VALUE.d1]: "D1 Moderate Drought",
  [DROUGHT_CATEGORY_VALUE.d2]: "D2 Severe Drought",
  [DROUGHT_CATEGORY_VALUE.d3]: "D3 Extreme Drought",
  [DROUGHT_CATEGORY_VALUE.d4]: "D4 Exceptional Drought",
  [DROUGHT_CATEGORY_VALUE.none]: "No Data",
};

export const DROUGHT_CATEGORY = Object.values(DROUGHT_CATEGORY_VALUE).map(
  (v) => ({
    value: v,
    label: DROUGHT_CATEGORY_LABEL[v],
    color: DROUGHT_CATEGORY_COLOR[v],
  }),
);

export const PUBLICATION_STATUS = {
  in_review: 1,
  in_validation: 2,
  published: 3,
};

export const PUBLICATION_STATUS_OPTIONS = [
  {
    value: PUBLICATION_STATUS.in_review,
    label: "In Review",
    color: "orange",
  },
  {
    value: PUBLICATION_STATUS.in_validation,
    label: "In Validation",
    color: "blue",
  },
  {
    value: PUBLICATION_STATUS.published,
    label: "Published",
    color: "green",
  },
];

export const REVIEWER_MAP_FILTER = [
  {
    value: "reviewed",
    label: "Suggested/Approved Values",
  },
  {
    value: "raw",
    label: "Computed Values",
  },
];

export const CREATE_PUBLICATION_MAIL = {
  subject: "CDI Map review requested for month",
  message: `<p>Dear {{reviewer_name}}, The CDI Map for the month of {{year_month}} is available for review. Please submit your review by {{due_date}}.</p>`,
};

export const APP_SETTINGS = {
  title: "DroughtMap Hub",
  about:
    "The DroughtMap Hub is a platform designed to provide streamlined, user-friendly, and validated Combined Drought Indicator (CDI) products. It enhances drought monitoring capabilities by automating data management and promoting public access to critical information.",
};

// DIH-9: curated brand themes for the setup wizard. Each theme sets every
// colour explicitly (no runtime colour maths) so it stays readable and easy
// to maintain. To add a theme later, append one object with the same keys:
//   background  bar (header/footer/badge) background
//   foreground  text + icons sitting on `background`
//   active      active menu item background
//   button      primary buttons (label uses `foreground`)
//   link        links + brand headings on white
// The backend stores only the chosen theme `name` (SiteConfig.theme); the
// frontend resolves the full colour set via resolveTheme().
export const THEME_PRESETS = [
  {
    name: "Ocean Blue",
    background: "#3E5EB9",
    foreground: "#FFFFFF",
    active: "#2A4287",
    button: "#3E5EB9",
    link: "#3E5EB9",
  },
  {
    name: "Indigo",
    background: "#4338CA",
    foreground: "#FFFFFF",
    active: "#312E81",
    button: "#4338CA",
    link: "#4338CA",
  },
  {
    name: "Teal",
    background: "#0F766E",
    foreground: "#FFFFFF",
    active: "#0B5A54",
    button: "#0F766E",
    link: "#0F766E",
  },
  {
    name: "Forest",
    background: "#15803D",
    foreground: "#FFFFFF",
    active: "#0F5F2D",
    button: "#15803D",
    link: "#15803D",
  },
  {
    name: "Maroon",
    background: "#9F1239",
    foreground: "#FFFFFF",
    active: "#7A0E2C",
    button: "#9F1239",
    link: "#9F1239",
  },
  {
    name: "Slate",
    background: "#334155",
    foreground: "#FFFFFF",
    active: "#1E293B",
    button: "#334155",
    link: "#334155",
  },
];
export const DEFAULT_THEME = THEME_PRESETS[0];

export const RUNDECK_JOB_STATUS_COLOR = {
  succeeded: "green",
  failed: "red",
  aborted: "orange",
  running: "blue",
};

export const MAP_CATEGORY_OPTIONS = [
  {
    value: "cdi-raster-map",
    label: "CDI Raster Map",
  },
  {
    value: "spi-raster-map",
    label: "SPI Raster Map",
  },
  {
    value: "evi2-raster-map",
    label: "EVI2 Raster Map",
  },
  {
    value: "esi-raster-map",
    label: "ESI Raster Map",
  },
  {
    value: "sm-raster-map",
    label: "SM Raster Map",
  },
];

export const EXPORT_FORMAT_OPTIONS = [
  {
    key: "geojson",
    label: "GeoJSON",
  },
  {
    key: "shapefile",
    label: "Shapefile",
  },
  {
    key: "png",
    label: "Image (.PNG)",
  },
  {
    key: "svg",
    label: "Image (.SVG)",
  },
];

// Primary navigation (v2, DIH-10). `authenticated` hides an item until a
// session is present; `align: "right"` floats it to the right cluster next to
// the profile/login control; `module` gates it on an optional-module flag
// (DIH-3) so a disabled surface is absent from the menu, not a dead link.
export const PUBLIC_MENU_ITEMS = [
  {
    url: "/",
    label: "National overview",
  },
  {
    // Same workflow, role-specific route + label (REF): reviewers review,
    // admins validate. is_admin:false => reviewer (non-admin) only;
    // is_admin:true => admin only. See Navbar's is_admin filter.
    url: "/reviews",
    label: "Drought review",
    authenticated: true,
    is_admin: false,
  },
  {
    url: "/validations",
    label: "Drought validation",
    authenticated: true,
    is_admin: true,
  },
  {
    url: "/detailed-insights",
    label: "Detailed insights",
    module: "insights",
  },
  {
    // Authenticated-only, both staff roles (reviewers build briefs too), so no
    // module gate — matches REF.
    url: "/brief-builder",
    label: "Brief Builder",
    authenticated: true,
    align: "right",
  },
  {
    // Authenticated-only and gated on the `activity` module.
    url: "/activity-library",
    label: "Activity Library",
    authenticated: true,
    align: "right",
    module: "activity",
  },
  {
    url: "/about",
    label: "About",
    align: "right",
  },
];

// Footer link columns (v2, DIH-10). Matches REF; FAQ and Privacy policy are
// stub pages (app/faq, app/privacy-policy) kept generic per instance.
export const FOOTER_LINK_COLUMNS = [
  {
    title: "Product",
    links: [
      { label: "National overview", url: "/" },
      { label: "Drought review", url: "/reviews" },
      { label: "Drought validation", url: "/validations" },
      { label: "Detailed insights", url: "/detailed-insights" },
      { label: "Activity library", url: "/activity-library" },
    ],
  },
  {
    title: "General",
    links: [
      { label: "About", url: "/about" },
      { label: "Contact", url: "/feedback" },
      { label: "FAQ", url: "/faq" },
      { label: "Methodology", url: "/methodology" },
      { label: "Privacy policy", url: "/privacy-policy" },
    ],
  },
];

export const TWG_OPTIONS = [
  {
    value: 1,
    label: "NDMA (National Disaster Management Agency)",
  },
  {
    value: 2,
    label: "MoAg (Ministry of Agriculture)",
  },
  {
    value: 3,
    label: "MET (Meteorological Office)",
  },
  {
    value: 4,
    label: "DWA (Department of Water Affairs)",
  },
  {
    value: 5,
    label: "UNESWA (University of Eswatini)",
  },
];

export const DEFAULT_MAP_HEIGHT = 48;

export const DEFAULT_CDI_WEIGHTS = {
  lst: 0.3,
  ndvi: 0.3,
  spi: 0.4,
  sm: 0.0,
};

// Review-queue v2 (DIH-10) — ported from the Eswatini hub.

// Short D-code chips for the review-queue badges. Long-form copy stays in
// DROUGHT_CATEGORY_LABEL; these are the compact chips.
export const DROUGHT_CATEGORY_CODE = {
  [DROUGHT_CATEGORY_VALUE.normal]: "Normal",
  [DROUGHT_CATEGORY_VALUE.d0]: "D0",
  [DROUGHT_CATEGORY_VALUE.d1]: "D1",
  [DROUGHT_CATEGORY_VALUE.d2]: "D2",
  [DROUGHT_CATEGORY_VALUE.d3]: "D3",
  [DROUGHT_CATEGORY_VALUE.d4]: "D4",
  [DROUGHT_CATEGORY_VALUE.none]: "No data",
};

// National Overview hero (insights module): cap the published narrative so a
// long write-up cannot push the fold off the hero band.
export const OVERVIEW_NARRATIVE_MAX_CHARS = 550;

// Confidence bands (weather module only). Semantic red/amber/green — not brand
// colours — so they stay fixed whatever theme the operator picks.
export const CONFIDENCE_STYLE = {
  low: { color: "#B10D0B", bg: "#FEF3F2", label: "Low" },
  medium: { color: "#B54708", bg: "#FFFAEB", label: "Medium" },
  high: { color: "#027A48", bg: "#ECFDF3", label: "High" },
};

// Why an admin unit scored 0 (not computable). The API sends the key in
// `confidence.meta.reason`; the reader-facing wording is frontend copy.
export const CONFIDENCE_REASON = {
  no_station_in_region: "No weather station in this area's region",
  incomplete_station_record:
    "The station did not report enough of the last 3 months",
  no_satellite_spi: "No satellite SPI for this area",
  no_precipitation_climatology:
    "The 30-year rainfall climatology has not been extracted yet",
  no_satellite_temperature:
    "Scored on precipitation only — the satellite publishes no temperature",
};

// Map-mode toggle shared by the confidence and review-progress surfaces.
export const REVIEW_MAP_MODE = [
  { value: "confidence", label: "Confidence score" },
  { value: "progress", label: "Review progress" },
];

// Region vocabulary is client-specific (like the agro-ecological zones and the
// admin-unit label), so the generic hub ships none. A client instance that
// wants a region filter populates this from its own administrations.
export const REGION_OPTIONS = [];

// IKS indicator catalogue (DIH-10 IKS Explorer). Keys are the Kobo/IKS
// series slugs returned by /iks/{id}/series; keep them verbatim.
export const IKS_INDICATOR_CATALOGUE = {
  "1__bs___blue_swallows_appearance__tinkon": {
    code: "BS",
    label: "1. BS – Blue Swallows appearance",
    type: "rainfall",
    meaning: "rain",
  },
  "2__sg___southern_ground_hornbill_calling": {
    code: "SG",
    label: "2. SG – Southern Ground-Hornbill calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "3__afe___african_fish_eagle_calling_sing": {
    code: "AFE",
    label: "3. AFE – African Fish Eagle calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "4__bc___burchell_s_couca_calling_singing": {
    code: "BC",
    label: "4. BC – Burchell's Couca calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "5__rcc___red_chested_cuckoo_calling_sing": {
    code: "RCC",
    label: "5. RCC – Red-chested Cuckoo calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "6__jc___jacobin_cuckoo_calling_singing__": {
    code: "JC",
    label: "6. JC – Jacobin Cuckoo calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "7__ebe___european_bee_eater_calling_sing": {
    code: "EBE",
    label: "7. EBE – European Bee-eater calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "8__lb___lightning_bird_calling_singing__": {
    code: "LB",
    label: "8. LB – Lightning bird calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "9__f___frogs_calling_singing__emacoco_ak": {
    code: "F",
    label: "9. F – Frogs calling/singing",
    type: "rainfall",
    meaning: "rain",
  },
  "10__c___caterpillars_appear_in_abundance": {
    code: "C",
    label: "10. C – Caterpillars appear in abundance",
    type: "rainfall",
    meaning: "rain",
  },
  "11__t___termites_gathering_food__emageng": {
    code: "T",
    label: "11. T – Termites gathering food",
    type: "rainfall",
    meaning: "rain",
  },
  "12__c_r___chicken_roosters_crow_midnight": {
    code: "C/R",
    label: "12. C/R – Chicken/roosters crow midnight",
    type: "rainfall",
    meaning: "rain",
  },
  "13__ei___euphorbia_ingens_flowering_and_": {
    code: "EI",
    label: "13. EI – Euphorbia ingens flowering and fruiting",
    type: "rainfall",
    meaning: "rain",
  },
  "14__m___mango_high_fruitage__mangoza_uts": {
    code: "M",
    label: "14. M – Mango high fruitage",
    type: "rainfall",
    meaning: "rain",
  },
  "15__m_s___marula_sclerocarya_birrea_high": {
    code: "M/S",
    label: "15. M/S – Marula/sclerocarya birrea high fruitage",
    type: "rainfall",
    meaning: "rain",
  },
  "16__ll___live_long_lannea_discolor_high_": {
    code: "LL",
    label: "16. LL – Live-long lannea discolor high fruitage",
    type: "rainfall",
    meaning: "drought",
  },
  "17__m_c___moon__crescent__appears_tilted": {
    code: "M/C",
    label: "17. M/C – Moon",
    type: "rainfall",
    meaning: "drought",
  },
  "18__cl___clouds__dark_and_dense_with_str": {
    code: "CL",
    label: "18. CL – Clouds, dark and dense with streaks of lightning",
    type: "rainfall",
    meaning: "rain",
  },
  "19__w___wind_blowing_from_east_to_west__": {
    code: "W",
    label: "19. W – Wind blowing from East to West (September/October)",
    type: "rainfall",
    meaning: "rain",
  },
  "20__t_p___temperatures_are_high__lizinga": {
    code: "T/P",
    label: "20. T/P – Temperatures are high",
    type: "rainfall",
    meaning: "drought",
  },
  "21__sk___sky_is_blue_and_clear__sibhakab": {
    code: "SK",
    label: "21. Sk – Sky is blue and clear",
    type: "rainfall",
    meaning: "drought",
  },
  "1__wb___weaver_birds_build_their_nests_f": {
    code: "WB",
    label: "1. WB – Weaver birds build their nests facing west",
    type: "seasonal",
    meaning: "rain",
  },
  "2__wb___weaver_birds_build_their_nests_l": {
    code: "WB",
    label: "2. WB – Weaver birds build their nests low on riverbed trees",
    type: "seasonal",
    meaning: "rain",
  },
  "3__g_l___grasshoppers_and_locust_infesta": {
    code: "G/L",
    label: "3. G/L – Grasshoppers and locust infestation",
    type: "seasonal",
    meaning: "drought",
  },
  "4__b___too_many_butterfly__bunch___emavi": {
    code: "B",
    label: "4. B – Too many butterfly",
    type: "seasonal",
    meaning: "drought",
  },
  "5__cw___cows_uncommon_behavior__stand_in": {
    code: "CW",
    label: "5. CW – Cows uncommon behavior",
    type: "seasonal",
    meaning: "drought",
  },
  "6__ll___live_long_high_fruitage__kutsela": {
    code: "LL",
    label: "6. LL - Live-long high fruitage",
    type: "seasonal",
    meaning: "drought",
  },
  "7__tb___turkey_berry_high_fruitage__kuts": {
    code: "TB",
    label: "7. TB – Turkey-berry high fruitage",
    type: "seasonal",
    meaning: "drought",
  },
  "8__fw___widespread_of_white_flowers__kus": {
    code: "FW",
    label: "8. FW – Widespread of white flowers",
    type: "seasonal",
    meaning: "drought",
  },
};

// Risk Level explorer (DIH-10 Phase D RL-2). Response sectors + activity status
// vocabulary, ported from the Eswatini hub's static/config/{sectors,activity}.js
// into the hub's single config file.

// Activity Library status codes. The Risk Level tab filters activities by the
// `active` status; the full Activity Library (create/draft/archive) is Phase E.
export const ACTIVITY_STATUS = {
  draft: 1,
  active: 2,
  archived: 3,
};

/**
 * The response sectors, one row each: id, slug, label, icon filename and copy.
 * Colours are NOT here — they live in tokens.sector keyed by the same id, so
 * Tailwind emits `sector-{id}` utilities. `icon` is a filename under
 * /assets/icons/sectors; null means no asset exists and the inline shield
 * fallback is used.
 */
export const SECTORS = [
  {
    id: 1,
    key: "food",
    label: "Food & Agriculture",
    icon: "agriculture-and-food-security.svg",
    description:
      "Food & Agriculture activities target food security through seed distribution, livestock support, and emergency food aid when drought reduces crop yields.",
  },
  {
    id: 2,
    key: "health",
    label: "Health & Nutrition",
    icon: "heart-with-pulse.svg",
    description:
      "Health & Nutrition activities respond to malnutrition and disease risk that increase when drought reduces food security and water quality.",
  },
  {
    id: 3,
    key: "wash",
    label: "Water & Sanitation",
    icon: "water-and-sanitation.svg",
    description:
      "Water & Sanitation activities address drinking water access, hygiene, and sanitation — critical when drought reduces surface and groundwater availability.",
  },
  {
    id: 4,
    key: "edu",
    label: "Education",
    icon: "education.svg",
    description:
      "Education activities mitigate school dropout rates caused by household food insecurity during drought.",
  },
  {
    id: 5,
    key: "env",
    label: "Environment & Energy",
    icon: "environment-and-energy.svg",
    description:
      "Environment & Energy activities protect ecosystems and energy resources stressed by drought, including rangeland rehabilitation and renewable energy access.",
  },
  {
    id: 6,
    key: "coord",
    label: "Coordination",
    icon: "coordination.svg",
    description:
      "Coordination activities align all sector responses to avoid duplication and prioritise resources across every administrative area.",
  },
  {
    id: 7,
    key: "social",
    label: "Social Protection",
    icon: null, // no icon asset yet — falls back to the shield below
    description:
      "Social Protection activities extend cash transfers and safety nets to households whose income and food access fall away during drought.",
  },
  {
    id: 8,
    key: "trans",
    label: "Transport & Logistics",
    icon: "transport-and-logistics.svg",
    description:
      "Transport & Logistics activities ensure humanitarian supply chains remain functional when drought damages road infrastructure.",
  },
];

// Sector id -> solid background colour. Hexes live in tokens.sector so Tailwind
// can emit `sector-{id}` utilities; this map is for JS consumers that need the
// concrete colour (e.g. inline styles).
export const SECTOR_STYLES = Object.fromEntries(
  Object.entries(tokens.sector).map(([id, color]) => [id, { color }]),
);

// Shield — stands in for any sector with no icon asset.
const FALLBACK_SECTOR_ICON = (
  <svg
    className="w-5 h-5"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
  >
    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
  </svg>
);

export const SECTOR_CARD_ICONS = Object.fromEntries(
  SECTORS.map((s) => [
    s.id,
    s.icon ? (
      <img
        key={s.id}
        src={`/assets/icons/sectors/${s.icon}`}
        alt=""
        aria-hidden="true"
        className="w-5 h-5 object-contain"
      />
    ) : (
      FALLBACK_SECTOR_ICON
    ),
  ]),
);

// Activity Library (DIH-10 Phase E). Sector dropdown options, trigger-condition
// indicators, implementer types, the assignable D-class ramp and the upload
// allow-lists — ported from the Eswatini v2 hub and genericised (the admin-unit
// noun is resolved at render time via useAdminLabel; static copy here uses the
// neutral word "area").

export const ACTIVITY_SECTOR_OPTIONS = [
  { value: "all", label: "All Sectors" },
  ...SECTORS.map((s) => ({ value: s.id, label: s.label })),
];

export const ACTIVITY_IMPLEMENTER_TYPES = [
  { value: 2, label: "Institutional" },
  { value: 1, label: "Public" },
];

export const ACTIVITY_INDICATORS = [
  {
    key: "water",
    target: "exp",
    label: "Water demand indicator",
    help: "Litres of water demand in the area — whole number.",
    placeholder: "e.g. 2500",
    min: 0,
  },
  {
    key: "susceptibility",
    target: "vuln",
    label: "Susceptibility to drought threshold",
    help: "Vulnerability condition — IPC food-security phase, whole number from 1 to 4.",
    placeholder: "1-4",
    min: 1,
    max: 4,
  },
  {
    key: "cattle",
    target: "exp",
    label: "Cattle count",
    help: "Number of cattle exposed in the area — whole number.",
    placeholder: "e.g. 1500",
    min: 0,
  },
  {
    key: "cropland",
    target: "exp",
    label: "Land use share",
    help: "Hectares of rain-fed cropland in the area — whole number.",
    placeholder: "e.g. 3000",
    min: 0,
  },
  {
    key: "population",
    target: "exp",
    label: "Population",
    help: "Number of people exposed in the area — whole number.",
    placeholder: "e.g. 10000",
    min: 0,
  },
];

// Every D-class a human may assign (the ramp without `none` / -9999). Carries
// `code` + `color` so the trigger picker can render chips; mirrors the backend
// validatable categories.
// Individual-review CDI sub-indicator labels (Satellite · CDI column). Keyed
// by the backend sub-indicator key.
export const CDI_SUBINDICATOR_LABELS = {
  spi: "Precipitation (CHIRPS — SPI)",
  sm: "Soil moisture",
  evi2: "NDVI",
  esi: "Evaporative Stress Index",
};

// Indigenous-knowledge indicators surfaced in the individual-review IKS column
// (iks module). Each maps a display label to the report slug(s) that satisfy
// it. Client-specific data, not brand copy.
export const IKS_REVIEW_INDICATORS = [
  {
    key: "crescent_moon",
    label: "Crescent moon tilt",
    slugs: ["17__m_c___moon__crescent__appears_tilted"],
  },
  {
    key: "butterfly",
    label: "Mass butterfly emergence",
    slugs: ["4__b___too_many_butterfly__bunch___emavi"],
  },
  {
    key: "siganganyane",
    label: "Siganganyane fruiting",
    slugs: [
      "16__ll___live_long_lannea_discolor_high_",
      "6__ll___live_long_high_fruitage__kutsela",
    ],
  },
  {
    key: "frog",
    label: "Frog croaking",
    slugs: ["9__f___frogs_calling_singing__emacoco_ak"],
  },
  {
    key: "umfuku",
    label: "Umfuku calling",
    slugs: ["4__bc___burchell_s_couca_calling_singing"],
  },
];

export const DROUGHT_CATEGORY_ASSIGNABLE = DROUGHT_CATEGORY.map((c) => ({
  ...c,
  code: DROUGHT_CATEGORY_CODE[c.value],
})).filter((c) => c.value !== DROUGHT_CATEGORY_VALUE.none);

export const ALLOWED_EXTENSIONS = [
  ".png",
  ".jpg",
  ".jpeg",
  ".gif",
  ".webp",
  ".pdf",
  ".doc",
  ".docx",
  ".xls",
  ".xlsx",
  ".ppt",
  ".pptx",
  ".txt",
  ".csv",
];

export const ALLOWED_MIMES = [
  "image/png",
  "image/jpeg",
  "image/gif",
  "image/webp",
  "application/pdf",
  "text/plain",
  "text/csv",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.ms-excel",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-powerpoint",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
];

// Brief Builder (DIH-10). The one-page brief component catalogue, the forward
// recipients note and the provenance copy — ported from the Eswatini v2 hub
// and genericised. The admin-unit noun is resolved at render time via
// useAdminLabel; static copy here uses the neutral word "area".
export const BRIEF_COMPONENTS = [
  {
    group: "header",
    label: "Header & summary",
    data: [
      {
        key: "cover_header",
        short: "cover",
        label: "Cover header",
        description:
          "Header + area name + validated D-class + cycle month (no priority chip)",
      },
      {
        key: "kpi_tiles",
        short: "kpis",
        label: "KPI tiles",
        description: "2 tiles: people exposed · susceptibility",
      },
      {
        key: "situation_paragraph",
        short: "situation",
        label: "Situation paragraph",
        description:
          "A draft is suggested for you — rewrite it to reflect what came out of the joint TWG meeting.",
      },
    ],
  },
  {
    group: "historical",
    label: "Historical context",
    data: [
      {
        key: "dclass_strip_24m",
        short: "strip24",
        label: "24-month D-class strip",
        description: "One cell per month, drought colour scale",
      },
      {
        key: "historic_comparison_note",
        short: "historic",
        label: "Historic comparison note",
        description: "How this month compares to the 24-month baseline",
      },
    ],
  },
  {
    group: "climate",
    label: "Climate data",
    data: [
      {
        key: "rainfall_12m",
        short: "rainfall",
        label: "12-month rainfall chart",
        description: "Station monthly totals + 30-year average line",
      },
      {
        key: "temperature_12m",
        short: "temperature",
        label: "12-month temperature chart",
        description: "T max · T min · T mean with 30-year averages",
      },
    ],
  },
  {
    group: "exposure",
    label: "Exposure & vulnerability",
    data: [
      {
        key: "exposure_numbers",
        short: "expvuln",
        label: "Exposure & vulnerability numbers",
        description:
          "Population · water demand · land-use share · cattle count · susceptibility to drought score",
      },
    ],
  },
  {
    group: "response",
    label: "Response activities & contacts",
    data: [
      {
        key: "response_activities",
        short: "actions",
        label: "Response activities from the system",
        description: "All activities triggered for this area",
      },
      {
        key: "notify_list",
        short: "notify",
        label: "Notify list",
        description: "Stakeholders suggested for contact",
      },
    ],
  },
  {
    group: "footer",
    label: "Footer",
    data: [
      {
        key: "sources_credits",
        short: "sources",
        label: "Sources & data credits",
        description: "Data provenance line + sign-off",
      },
    ],
  },
];

export const BRIEF_COMPONENT_KEYS = BRIEF_COMPONENTS.flatMap((g) =>
  g.data.map((c) => c.key),
);

export const BRIEF_COMPARISON_TEMPLATE = ({
  name,
  code,
  share,
  modal,
  verdict,
}) =>
  `Over the last 24 months, ${code} occurred in ${share}% of months for ${name}. ` +
  `Historical modal class: ${modal}. This month is ${verdict} for the location.`;

// FLAG: instance-specific placeholder. The offices a brief suggests notifying
// differ per country; replace this roster for each client instance.
export const BRIEF_NOTIFY_LIST = [
  {
    key: "local_chief",
    label: "Local Chief",
    group: "Traditional authority",
  },
  {
    key: "moa_local",
    label: "Ministry of Agriculture (local)",
    group: "Agriculture",
  },
  {
    key: "disaster_regional",
    label: "Disaster Management (regional)",
    group: "National disaster authority",
  },
  {
    key: "community_health",
    label: "Community Health Center",
    group: "Health & Nutrition",
  },
  {
    key: "district_education",
    label: "District Education Office",
    group: "Education",
  },
  {
    key: "agri_extension",
    label: "Agricultural Extension Unit",
    group: "Agriculture",
  },
  {
    key: "water_resources",
    label: "Water Resources Department",
    group: "Water Affairs",
  },
  {
    key: "local_trade",
    label: "Local Trade Council",
    group: "Trade & Commerce",
  },
];

// FLAG: instance-specific placeholder. The data-source provenance line names
// each client's own meteorological, census and IPC sources; replace per
// instance in setup/config.
export const BRIEF_SOURCES_NOTE =
  "Composite drought indicator · meteorological stations · community weather " +
  "stations · IKS submissions · population raster + national census · " +
  "water-permit inventory · IPC country team. Compiled by the national " +
  "disaster management authority";
