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
      cellPaddingInline: tokens.space.tableX,
      cellPaddingBlock: tokens.space.tableY,
    },
    Descriptions: {
      labelBg: tokens.surface.labelBg,
      titleColor: tokens.text.heading,
    },
  },
});

export default antTheme;
