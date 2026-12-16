import { resolveTheme, normalizeAntimeridian } from "@/lib/helper";
import { THEME_PRESETS, DEFAULT_THEME } from "@/static/config";

const polygon = (ring) => ({
  type: "Feature",
  geometry: { type: "Polygon", coordinates: [ring] },
});

describe("normalizeAntimeridian", () => {
  it("shifts western points east when the country wraps 180°", () => {
    // Fiji-like: one island at +179, another at -178 (span 357°).
    const geo = {
      features: [
        polygon([
          [179, -17],
          [180, -17],
          [179, -18],
        ]),
        polygon([
          [-178, -17],
          [-179, -17],
          [-178, -18],
        ]),
      ],
    };
    normalizeAntimeridian(geo);
    const lngs = geo.features.flatMap((f) =>
      f.geometry.coordinates[0].map((p) => p[0]),
    );
    // -178 -> 182, -179 -> 181; everything now continuous and > 90.
    expect(Math.min(...lngs)).toBeGreaterThan(90);
    expect(Math.max(...lngs) - Math.min(...lngs)).toBeLessThanOrEqual(180);
    expect(lngs).toContain(182);
  });

  it("leaves a normal country untouched", () => {
    const geo = {
      features: [
        polygon([
          [30, -1],
          [31, -1],
          [30, -2],
        ]),
      ],
    };
    normalizeAntimeridian(geo);
    expect(geo.features[0].geometry.coordinates[0][0]).toEqual([30, -1]);
  });
});

describe("resolveTheme", () => {
  it("returns the matching theme by name", () => {
    const teal = THEME_PRESETS.find((t) => t.name === "Teal");
    expect(resolveTheme("Teal")).toBe(teal);
  });

  it("falls back to the default theme for unknown or missing names", () => {
    expect(resolveTheme("Nope")).toBe(DEFAULT_THEME);
    expect(resolveTheme(undefined)).toBe(DEFAULT_THEME);
  });
});
