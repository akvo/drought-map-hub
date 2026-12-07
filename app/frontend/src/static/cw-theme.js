const tokens = require("./tokens");

// Citizen Science Weather maps its own `--edm-*` design vars onto the hub's
// shared token set. The brand slots below resolve through tokens.* to the
// wizard-driven `--primary-*` CSS ramp (see static/tokens.js) — never a baked
// brand hex — so the whole CS surface recolours with the operator's theme.
const cwThemeVars = {
  "--edm-primary": tokens.brand.primary, // -> var(--primary-color)
  "--edm-primary-hover": tokens.button.primaryHover, // -> var(--primary-dark)
  "--edm-primary-tint": tokens.brand.tint, // -> var(--primary-tint)
  "--edm-blue-700": tokens.brand.dark, // -> var(--primary-dark)
  "--edm-blue-100": tokens.brand.p100, // -> var(--primary-100)
  "--edm-warning": tokens.semantic.warning,
  "--edm-success": tokens.semantic.success,
  "--edm-danger": tokens.semantic.error,
  "--edm-text-primary": tokens.text.heading,
  "--edm-text-secondary": tokens.text.muted,
  "--edm-text-tertiary": tokens.text.tertiary,
  "--edm-page-bg": tokens.neutral.bg,
  "--edm-surface": tokens.neutral.white,
  "--edm-border-soft": tokens.table.border,
  "--edm-border-strong": tokens.border.input,
  "--edm-font-sans": tokens.font.body,
};

module.exports = { cwThemeVars };
