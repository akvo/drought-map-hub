/**
 * Single source of truth for design tokens (DIH-10 Phase A, ported from the
 * Eswatini v2 hub's UI-1 token set).
 *
 * CommonJS so it is consumable by all styling layers:
 *   - tailwind.config.js -> require("./src/static/tokens")
 *   - static/ant-theme.js -> import tokens (Ant ConfigProvider)
 *
 * BRAND COLOUR IS NOT HARDCODED HERE. The hub's brand colour is chosen in the
 * setup wizard (SiteConfig.theme -> THEME_PRESETS -> --primary-color, see
 * app/layout.js). Every brand-derived slot below points at the runtime CSS
 * variables (`--primary-*`, derived from the wizard theme in layout.js), so the
 * whole design recolours when the operator picks a different theme — no hex is
 * baked in. Non-brand tokens (text greys, borders, spacing, table/input specs,
 * sector data palette) are static and port verbatim.
 *
 * JS consumers that need a concrete colour at runtime (e.g. ECharts option
 * objects, Phase D) must read the computed CSS var, not these `var(...)`
 * strings. CSS / Tailwind / HTML-string consumers use them directly.
 *
 * The drought-band palette stays owned by DROUGHT_CATEGORY_COLOR in
 * static/config.js (data layer) — not mirrored here.
 */

// Brand ramp — indirected to the wizard theme (never a literal brand hex).
const brand = {
  primary: "var(--primary-color)",
  dark: "var(--primary-dark)",
  muted: "var(--primary-muted)",
  light: "var(--primary-light)",
  tint: "var(--primary-tint)",
  p100: "var(--primary-100)",
};

// Text colours (static — not per-client).
const text = {
  heading: "#020618",
  muted: "#3E4958",
  tertiary: "#606060",
  body: "#333333",
  secondary: "#606060",
  hint: "#909090",
  disabled: "#A4A4A4",
};

// Top-nav menu-item states. `hover` is the material secondary key colour
// (semantic, not brand); default/active follow the wizard theme.
const nav = {
  default: brand.primary,
  hover: "#B10D0B",
  active: brand.light,
};

// Button states. Brand-derived fills follow the wizard theme; the neutral
// secondary greys are static.
const button = {
  primaryHover: brand.dark,
  primaryActive: brand.dark,
  disabledBg: "#E8E8E8",
  disabledText: text.disabled,
  secondaryText: "#001946",
  secondaryBorder: "#E2E8F0",
  secondaryHoverBg: "#F8FAFC",
  secondaryHoverText: brand.muted,
  secondaryActiveBg: "#F1F5F9",
  secondaryDisabledText: "#C5C6D0",
  linkText: brand.muted,
  linkHover: brand.muted,
  linkActive: brand.dark,
  ghostHoverBg: "#ffffff",
  ghostHoverText: brand.primary,
  xlHeight: 44,
  xlPaddingX: 24,
  xlFontSize: 14,
};

const neutral = { bg: "#ffffff", fg: "#171717", white: "#ffffff" };

const border = {
  table: "#e5e7eb",
  input: "#D0D5DD",
  card: "#d2d2d2",
  section: "#EAECF0",
};

const surface = { labelBg: "#f1f5f9" };

const semantic = {
  success: "#12B76A",
  successFg: "#027A48",
  successBg: "#ECFDF3",
  warning: "#FAAD14",
  error: "#FF4D4F",
  info: "#1677FF",
};

const radius = { sm: 4, md: 8, pill: 9999 };
const space = { tableX: 8, tableY: 4, formItem: 16 };
const font = {
  heading: "var(--font-inter)",
  body: "var(--font-inter)",
  mono: "var(--font-roboto-mono)",
};

const input = {
  border: border.input,
  borderActive: brand.p100, // focus ring follows the theme
  radius: radius.sm,
  paddingX: 14,
  height: 40,
  placeholder: "#667085",
  text: text.body,
};

const select = {
  placeholder: text.secondary,
  focusRing: "rgba(72, 93, 146, 0.2)",
};

const table = {
  headerBg: "#E8E8E8",
  headerColor: text.secondary,
  bodyColor: text.secondary,
  border: border.section,
  hoverBg: "#F9FAFB",
  cellInline: 16,
  cellBlock: 12,
};

// Sector palette (data, not brand) — one hex per sector id. Static.
const sector = {
  1: "#249E58",
  2: "#E74C3C",
  3: "#3E5EB9",
  4: "#F39C12",
  5: "#EEA96C",
  6: "#B10D0B",
  7: "#E65F2B",
  8: "#777777",
};

const status = {
  inReview: semantic.warning,
  inValidation: semantic.info,
  published: semantic.success,
};

module.exports = {
  brand,
  neutral,
  text,
  border,
  surface,
  semantic,
  radius,
  space,
  font,
  nav,
  button,
  input,
  select,
  table,
  sector,
  status,
};
