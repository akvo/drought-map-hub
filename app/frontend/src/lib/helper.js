import { USER_ROLES, THEME_PRESETS, DEFAULT_THEME } from "@/static/config";
import { Button } from "antd";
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
        .filter((k) => a?.[k] !== undefined).length;
    });
};

export const getProfileDropdownItems = (user, isPublic = false) => {
  const menuItems = [
    {
      key: 11,
      label: isPublic ? "Dashboard" : "View Map",
      url: isPublic
        ? user?.role === USER_ROLES.admin
          ? "/publications"
          : "/reviews"
        : "/",
    },
    {
      key: 1,
      label: "Profile",
      url: "/profile",
    },
    // Activity Library is open to staff (admin + reviewer). Module gating is
    // enforced on the route itself (useModule("activity") -> 404).
    ...([USER_ROLES.admin, USER_ROLES.reviewer].includes(user?.role)
      ? [
          {
            key: 12,
            label: "Activity Library",
            url: "/activity-library",
          },
        ]
      : []),
  ];
  const menuByRoles =
    user?.role === USER_ROLES.admin
      ? [
          ...menuItems,
          {
            key: 2,
            label: "User Management",
            url: "/admin/v1_users/systemuser/",
          },
          {
            key: 3,
            label: "Settings",
            url: "/settings",
          },
        ]
      : menuItems;
  return menuByRoles.map(({ key, label, url }) => ({
    key,
    label: (
      <Link href={url}>
        <Button type="link" className="dropdown-item">
          {label}
        </Button>
      </Link>
    ),
  }));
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
/**
 * Make a country's GeoJSON continuous across the 180° meridian, in place.
 *
 * Countries that straddle the antimeridian (Fiji, Kiribati, NZ's Chathams, the
 * Russian Far East) arrive with longitudes split across ~+177 and ~-178, so a
 * naive bounding box spans ~355° and the map fits to the whole globe — the
 * country collapses to a few pixels. Leaflet also draws vector (SVG) layers in
 * a single world copy, so the two halves never sit side by side.
 *
 * If the longitude range exceeds 180° the set has wrapped: shift every
 * western-hemisphere point east by 360° (e.g. -178 -> 182) to make it one
 * continuous shape, which Leaflet frames and renders correctly.
 *
 * ponytail: span>180 is the wrap signal — no real country exceeds 180° of
 * longitude without wrapping. Mutates the passed object (always a fresh
 * topojson-client `feature()` result) and returns it.
 */
export const normalizeAntimeridian = (geojson) => {
  const features = geojson?.features;
  if (!features?.length) {
    return geojson;
  }
  const eachPos = (coords, fn) => {
    if (typeof coords[0] === "number") {
      fn(coords);
      return;
    }
    coords.forEach((c) => eachPos(c, fn));
  };
  let min = Infinity;
  let max = -Infinity;
  features.forEach((f) => {
    if (!f?.geometry?.coordinates) {
      return;
    }
    eachPos(f.geometry.coordinates, (pos) => {
      if (pos[0] < min) min = pos[0];
      if (pos[0] > max) max = pos[0];
    });
  });
  if (max - min <= 180) {
    return geojson;
  }
  features.forEach((f) => {
    if (!f?.geometry?.coordinates) {
      return;
    }
    eachPos(f.geometry.coordinates, (pos) => {
      if (pos[0] < 0) {
        pos[0] += 360;
      }
    });
  });
  return geojson;
};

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
