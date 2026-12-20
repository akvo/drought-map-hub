import { USER_ROLES, THEME_PRESETS, DEFAULT_THEME } from "@/static/config";
import Link from "next/link";

export const transformReviews = (
  administrations = [],
  reviews = [],
  users = [],
  publication = {},
) => {
  return administrations
    ?.map((a) => {
      const initial_category = publication?.initial_values?.find(
        (v) => v?.administration_id === a?.administration_id,
      )?.category;
      const category = publication?.validated_values?.find(
        (v) => v?.administration_id === a?.administration_id,
      )?.category;
      const twgMapping = users?.reduce((acc, prev) => {
        const findCategory = reviews?.find(
          (r) =>
            r?.user_id === prev.id &&
            r?.administration_id === a?.administration_id,
        );
        acc[prev.id] = findCategory?.category;
        acc[`${prev.id}_comment`] = {
          user: `${prev.name} (${prev.email})`,
          twg: prev.technical_working_group,
          comment: findCategory?.comment,
          category: findCategory?.category,
        };
        return acc;
      }, {});
      return {
        ...a,
        key: a?.administration_id,
        initial_category,
        category,
        ...twgMapping,
      };
    })
    ?.sort((a, b) => a?.name?.localeCompare(b?.name))
    ?.filter((a) => {
      return Object.keys(a)
        .filter((a) => !isNaN(a))
        .filter((k) => typeof a?.[k] !== "undefined").length;
    });
};

// Authenticated-user dropdown, synced with REF (v2-porting issue #5): a
// disabled profile header (name + email), then grouped nav/util sections split
// by dividers. The Logout row is appended by Navbar (it needs client state).
// Optional-module destinations are gated so a disabled module is absent, not a
// dead link: Activity Library -> `activity`, Citizen Weather -> `weather`
// (plus the CitizenScience ability). `moduleOn.<name> ?? true` keeps a caller
// that does not resolve a flag on today's all-on behaviour.
export const getProfileDropdownItems = (user, moduleOn = {}) => {
  const userName = user?.name || "User";
  const userEmail = user?.email || "";
  const isAdmin = user?.role === USER_ROLES.admin;
  const isStaff = [USER_ROLES.admin, USER_ROLES.reviewer].includes(user?.role);
  const activityOn = moduleOn.activity ?? true;
  const weatherOn = moduleOn.weather ?? true;
  const managesCitizenScience = (user?.abilities || []).some(
    (a) => a?.subject === "CitizenScience",
  );

  const navItems = [
    isAdmin && {
      key: "nav-publications",
      label: "CDI publications",
      url: "/publications",
    },
    weatherOn &&
      (isAdmin || managesCitizenScience) && {
        key: "nav-citizen-weather",
        label: "Citizen Weather",
        url: "/citizen-weather/admin",
      },
    {
      key: "nav-reviews",
      label: isAdmin ? "Drought validation" : "Drought reviews",
      url: isAdmin ? "/validations" : "/reviews",
    },
    activityOn &&
      isStaff && {
        key: "nav-activity",
        label: "Activity Library",
        url: "/activity-library",
      },
  ].filter(Boolean);

  const utilItems = [
    {
      key: "util-profile",
      label: "Profile",
      url: "/profile",
    },
    isAdmin && {
      key: "util-users",
      label: "User Management",
      url: "/admin/v1_users/systemuser/",
    },
    isAdmin && {
      key: "util-settings",
      label: "Settings",
      url: "/settings",
    },
    {
      key: "util-support",
      label: "Support",
      url: "/feedback",
    },
  ].filter(Boolean);

  const linkItem = ({ key, label, url }) => ({
    key,
    label: (
      <Link href={url}>
        <span className="dropdown-item-label">{label}</span>
      </Link>
    ),
  });

  return [
    {
      key: "profile-header",
      label: (
        <div className="px-1 py-1">
          <div className="text-sm font-semibold text-[#333333]">{userName}</div>
          <div className="text-xs text-[#606060]">{userEmail}</div>
        </div>
      ),
      disabled: true,
      className: "profile-dropdown-header",
    },
    { type: "divider" },
    ...navItems.map(linkItem),
    { type: "divider" },
    ...utilItems.map(linkItem),
    { type: "divider" },
  ];
};

// DIH-9: resolve a stored theme name to its full colour set, falling back to
// the default theme when the name is unknown.
export const resolveTheme = (name) =>
  THEME_PRESETS.find((theme) => theme.name === name) || DEFAULT_THEME;

// Readable ink (dark or white) for a given background hex, via WCAG relative
// luminance. Picks dark text on light fills and white on dark ones, so a chip
// stays legible across the whole drought ramp (and any themed palette).
export const textOn = (hex) => {
  if (typeof hex !== "string") {
    return "#333333";
  }
  const value = hex.replace("#", "");
  if (value.length !== 6) {
    return "#333333";
  }
  const channel = (c) => {
    const srgb = parseInt(c, 16) / 255;
    return srgb <= 0.03928
      ? srgb / 12.92
      : Math.pow((srgb + 0.055) / 1.055, 2.4);
  };
  const luminance =
    0.2126 * channel(value.slice(0, 2)) +
    0.7152 * channel(value.slice(2, 4)) +
    0.0722 * channel(value.slice(4, 6));
  return luminance > 0.5 ? "#333333" : "#ffffff";
};

// Resolve a CSS custom property to its computed value, so a client chart can
// paint with the instance theme (e.g. --primary-color) instead of a hardcoded
// brand hex. Returns `fallback` on the server or when the var is unset.
export const readCssVar = (name, fallback = "#6b7280") => {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return fallback;
  }
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return value || fallback;
};

// --- Weather Stations Explorer helpers (DIH-10 Phase D) ---

// Hardcoded rather than derived from toLocaleString: month names must not
// change with the server or browser locale. The three-letter abbreviations are
// exactly the first three letters of the English names for all twelve months.
const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

// "2026-04" -> "04". The weather series is keyed by calendar period, while
// 30-year normals are climatology keyed by month-of-year.
export const monthOfYear = (period) => period.slice(5, 7);

// A Date -> "YYYY-MM". Goes through Date so a negative month index normalises
// back into the previous year rather than producing "2026--3".
const asPeriod = (date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;

/**
 * Trailing-N-month window as inclusive {from, to} "YYYY-MM", ending at the
 * last ended month — `to` is the month before `now`, `from` is (n-1) months
 * earlier still. Default 12 = last month plus the 11 before it.
 *
 * The in-progress month is deliberately excluded: every series these charts
 * draw is a monthly aggregate, only knowable once the month closes. `now` is
 * injectable for testing.
 */
export const lastNMonths = (n = 12, now = new Date()) => ({
  from: asPeriod(new Date(now.getFullYear(), now.getMonth() - n, 1)),
  to: asPeriod(new Date(now.getFullYear(), now.getMonth() - 1, 1)),
});

/**
 * X-axis labels for a list of "YYYY-MM" periods. Ranges span up to 120 months,
 * where a bare "Jan" would repeat — so the year is appended only when the
 * window actually crosses a year boundary.
 */
export const periodLabels = (periods = []) => {
  const multiYear = new Set(periods.map((p) => p.slice(0, 4))).size > 1;
  return periods.map((p) => {
    const month =
      MONTH_NAMES[parseInt(monthOfYear(p), 10) - 1]?.slice(0, 3) ?? p;
    return multiYear ? `${month} ${p.slice(2, 4)}` : month;
  });
};

// A period's value in the climatology series (keyed by month-of-year).
export const normalAt = (normals, period) =>
  normals?.data?.find((d) => d.period === monthOfYear(period))?.value ?? null;

// The /weather/.../series payload nests one entry per chart under `data`.
export const findWeatherSeries = (series, key) =>
  series?.data?.find((s) => s.key === key) ?? null;

/**
 * Provenance line for the station-resolution ladder: an admin unit resolves to
 * its own region's station where possible, otherwise to the nearest one —
 * which has to stay visible rather than read as local data.
 */
export const stationProvenance = (meta) => {
  if (!meta?.station) {
    return "";
  }
  if (meta.resolution === "nearest_station_fallback") {
    const distance = meta.distance_km ? ` · ${meta.distance_km} km away` : "";
    const region = meta.station_region ? ` (${meta.station_region})` : "";
    return `Nearest station: ${meta.station}${region}${distance} — no station in this region`;
  }
  return `Station: ${meta.station}`;
};

// Full calendar-month span for a "YYYY-MM" period, e.g. "1 February 2024 - 29
// February 2024". A validation covers the whole month; the end day is derived
// so a leap February reads 29.
export const periodRange = (period) => {
  const [year, month] = String(period || "")
    .split("-")
    .map(Number);
  if (!year || !month || month < 1 || month > 12) {
    return null;
  }
  const name = MONTH_NAMES[month - 1];
  const lastDay = new Date(year, month, 0).getDate();
  return `1 ${name} ${year} - ${lastDay} ${name} ${year}`;
};
