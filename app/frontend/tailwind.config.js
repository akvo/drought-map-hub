/** @type {import('tailwindcss').Config} */
const tokens = require("./src/static/tokens");

module.exports = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        // Brand ramp — all wizard-driven CSS vars (DIH-10). Never a brand hex.
        primary: "var(--primary-color)",
        "primary-foreground": "var(--primary-foreground)",
        "primary-active": "var(--primary-active)",
        "primary-dark": "var(--primary-dark)",
        "primary-light": "var(--primary-light)",
        "primary-muted": "var(--primary-muted)",
        "primary-tint": "var(--primary-tint)",
        brandTint: "var(--primary-tint)",
        // Static design tokens (not per-client).
        cardBorder: tokens.border.card,
        // Sector data palette -> `sector-{id}` utilities.
        sector: tokens.sector,
        // Activity Library (DIH-10 Phase E) aliases -> existing token set.
        primaryHover: tokens.button.primaryHover,
        textBody: tokens.text.body,
        textSecondary: tokens.text.secondary,
        textHint: tokens.text.hint,
        textDisabled: tokens.text.disabled,
        inputBorder: tokens.border.input,
        inputBorderActive: tokens.input.borderActive,
      },
      backgroundImage: {
        "image-login": "url('/images/bg-image-login.png')",
        "dhi-pattern": "url('/images/dhi-pattern.svg')",
      },
      maxWidth: {
        "8xl": "90rem",
        "9xl": "120rem",
        "10xl": "150rem",
      },
    },
    container: {
      center: true,
      padding: {
        DEFAULT: "1rem",
        sm: "2rem", // 640px
        md: "3rem", // 768px
        lg: "3rem", // 1024px
        xl: "4rem", // 1280px
      },
    },
  },
  plugins: [],
  corePlugins: {
    preflight: true,
  },
};
