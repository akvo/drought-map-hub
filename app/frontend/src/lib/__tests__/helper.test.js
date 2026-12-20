import { resolveTheme, getProfileDropdownItems } from "@/lib/helper";
import { THEME_PRESETS, DEFAULT_THEME, USER_ROLES } from "@/static/config";

describe("resolveTheme", () => {
  it("returns the matching theme by name", () => {
    const teal = THEME_PRESETS.find((t) => t.name === "Teal");
    expect(resolveTheme("Teal")).toBe(teal);
  });

  it("falls back to the default theme for unknown or missing names", () => {
    expect(resolveTheme("Nope")).toBe(DEFAULT_THEME);
    expect(resolveTheme()).toBe(DEFAULT_THEME);
  });
});

describe("getProfileDropdownItems — Activity Library module gating", () => {
  const admin = { role: USER_ROLES.admin };
  // Link items carry a <Link href>; dividers and the profile header do not.
  const hrefs = (items) =>
    items.map((i) => i?.label?.props?.href).filter(Boolean);

  it("shows Activity Library when the activity module is on", () => {
    const items = getProfileDropdownItems(admin, { activity: true });
    expect(hrefs(items)).toContain("/activity-library");
  });

  it("hides Activity Library (absent, not a 404 link) when it is off", () => {
    const items = getProfileDropdownItems(admin, { activity: false });
    expect(hrefs(items)).not.toContain("/activity-library");
  });

  it("hides Citizen Weather when the weather module is off", () => {
    const items = getProfileDropdownItems(admin, { weather: false });
    expect(hrefs(items)).not.toContain("/citizen-weather/admin");
  });

  it("defaults to showing module items when no flags are passed", () => {
    const items = getProfileDropdownItems(admin);
    expect(hrefs(items)).toContain("/activity-library");
    expect(hrefs(items)).toContain("/citizen-weather/admin");
  });
});
