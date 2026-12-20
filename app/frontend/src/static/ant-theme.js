import tokens from "@/static/tokens";

/**
 * AntD 5 ConfigProvider theme, derived from the token source (DIH-10 Phase A).
 *
 * Takes the wizard-resolved `theme` (THEME_PRESETS entry, see resolveTheme) so
 * the brand colours stay wizard-driven; the rest comes from the static tokens.
 * Structurally identical to the theme previously inlined in app/layout.js — no
 * visual change. The richer v2 Button/Input/Select specs are layered in when
 * those surfaces are ported (later DIH-10 phases), not here.
 */
const antTheme = (theme) => ({
  token: {
    borderRadius: 0,
    fontFamily: "inherit",
    fontFamilyCode: "--font-geist-sans",
    colorPrimary: theme.button,
    colorLink: theme.link,
  },
  components: {
    Button: {
      // Primary (Figma node 3019:7379) — brand fills follow the wizard theme.
      colorPrimaryHover: theme.active,
      colorPrimaryActive: theme.active,
      // Secondary / default — static neutral greys from tokens.
      defaultBg: tokens.neutral.white,
      defaultColor: tokens.button.secondaryText,
      defaultBorderColor: tokens.button.secondaryBorder,
      defaultHoverBg: tokens.button.secondaryHoverBg,
      defaultHoverColor: theme.link,
      defaultHoverBorderColor: tokens.button.secondaryBorder,
      defaultActiveBg: tokens.button.secondaryActiveBg,
      defaultActiveColor: tokens.button.secondaryText,
      defaultActiveBorderColor: tokens.button.secondaryBorder,
      // Link / text (Ghost) — scoped to Button so global links are unaffected.
      colorLink: theme.link,
      colorLinkHover: theme.link,
      colorLinkActive: theme.active,
      // Figma button spec (44px / 24px / 14px) on BOTH default and large.
      controlHeight: tokens.button.xlHeight,
      paddingInline: tokens.button.xlPaddingX,
      contentFontSize: tokens.button.xlFontSize,
      controlHeightLG: tokens.button.xlHeight,
      paddingInlineLG: tokens.button.xlPaddingX,
      contentFontSizeLG: tokens.button.xlFontSize,
    },
    Input: {
      // Figma node 3019:7303
      borderRadius: tokens.input.radius,
      controlHeight: tokens.input.height, // 40px
      colorBorder: tokens.input.border,
      hoverBorderColor: tokens.input.border, // stays grey on hover (per design)
      activeBorderColor: theme.link,
      activeShadow: "0 1px 2px 0 rgba(16,24,40,0.05)",
      colorTextPlaceholder: tokens.input.placeholder,
      colorText: tokens.input.text,
      paddingInline: tokens.input.paddingX,
    },
    Select: {
      // Figma node 3019:7261 — mirrors Input; focus ring is in globals.css.
      borderRadius: tokens.input.radius,
      controlHeight: tokens.input.height,
      colorBorder: tokens.input.border,
      hoverBorderColor: tokens.input.border,
      activeBorderColor: theme.link,
      colorTextPlaceholder: tokens.select.placeholder,
      colorText: tokens.input.text,
    },
    Form: {
      itemMarginBottom: tokens.space.formItem,
    },
    Tabs: {
      inkBarColor: theme.link,
      itemActiveColor: theme.link,
      itemColor: tokens.text.muted,
      itemHoverColor: tokens.text.muted,
      itemSelectedColor: theme.link,
      titleFontSize: 16,
      titleFontSizeLG: 20,
      titleFontSizeSM: 16,
    },
    Table: {
      // Figma nodes 3217:34504 (header) / 3217:34521 (cell).
      // Header/body font sizes + row heights diverge → set in globals.css.
      headerBg: tokens.table.headerBg,
      headerColor: tokens.table.headerColor,
      // Keep the whole header one flat grey — no highlight on the sorted column
      headerSortActiveBg: tokens.table.headerBg,
      headerSortHoverBg: tokens.table.headerBg,
      // Body stays white — no tint on the sorted column
      bodySortBg: tokens.neutral.white,
      headerSplitColor: "transparent",
      borderColor: tokens.table.border,
      rowHoverBg: tokens.table.hoverBg,
      colorText: tokens.table.bodyColor,
      cellPaddingInline: tokens.table.cellInline,
      cellPaddingBlock: tokens.table.cellBlock,
      cellFontSize: 14,
    },
    Descriptions: {
      labelBg: tokens.surface.labelBg,
      titleColor: tokens.text.heading,
    },
  },
});

export default antTheme;
