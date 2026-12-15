import {
  calculateBoundingBox,
  toLeafletBounds,
  unwrapAntimeridian,
} from "../geo";

const fc = (coordinates) => ({
  type: "FeatureCollection",
  features: [{ type: "Feature", geometry: { type: "Polygon", coordinates } }],
});

// A FeatureCollection whose single feature is a GeometryCollection of polygons
// (how GADM delivers some boundaries, e.g. gadm41_FJI_2). Each arg is one
// polygon's outer ring, wrapped as that polygon's coordinates ([ring]).
const gc = (rings) => ({
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      geometry: {
        type: "GeometryCollection",
        geometries: rings.map((ring) => ({
          type: "Polygon",
          coordinates: [ring],
        })),
      },
    },
  ],
});

describe("calculateBoundingBox", () => {
  it("returns a normal bbox for a non-crossing country", () => {
    // Eswatini-ish box, west < east.
    const box = fc([
      [
        [30.7, -27.8],
        [32.8, -27.8],
        [32.8, -25.7],
        [30.7, -25.7],
        [30.7, -27.8],
      ],
    ]);
    expect(calculateBoundingBox(box)).toEqual([30.7, -27.8, 32.8, -25.7]);
  });

  it("snaps across the antimeridian for Fiji (west > east)", () => {
    // Points on both sides of 180°, like gadm41_FJI.
    const fiji = fc([
      [
        [176.9, -21.0],
        [180.0, -21.0],
        [-180.0, -12.5],
        [-178.2, -12.5],
        [176.9, -21.0],
      ],
    ]);
    const [west, south, east, north] = calculateBoundingBox(fiji);
    expect(west).toBeCloseTo(176.9);
    expect(east).toBeCloseTo(-178.2);
    expect(west).toBeGreaterThan(east); // the CDP-2 crossing convention
    expect([south, north]).toEqual([-21.0, -12.5]);
  });

  it("returns null when there are no coordinates", () => {
    expect(calculateBoundingBox({ features: [] })).toBeNull();
  });

  it("reads coordinates from a GeometryCollection feature", () => {
    const box = gc([
      [
        [30.7, -27.8],
        [32.8, -27.8],
        [32.8, -25.7],
        [30.7, -25.7],
        [30.7, -27.8],
      ],
    ]);
    expect(calculateBoundingBox(box)).toEqual([30.7, -27.8, 32.8, -25.7]);
  });
});

describe("unwrapAntimeridian", () => {
  it("shifts western-hemisphere lons past 180° for a crossing collection", () => {
    const fiji = fc([
      [
        [176.9, -21.0],
        [180.0, -21.0],
        [-180.0, -12.5],
        [-178.2, -12.5],
        [176.9, -21.0],
      ],
    ]);
    const ring = unwrapAntimeridian(fiji).features[0].geometry.coordinates[0];
    const lons = ring.map((c) => c[0]);
    // All lons now contiguous on one side of 180°, none negative.
    expect(Math.min(...lons)).toBeCloseTo(176.9);
    expect(Math.max(...lons)).toBeCloseTo(181.8);
    expect(lons.every((l) => l > 0)).toBe(true);
  });

  it("shifts polygons nested in a GeometryCollection", () => {
    const fiji = gc([
      [
        [176.9, -21.0],
        [180.0, -21.0],
        [-180.0, -12.5],
        [-178.2, -12.5],
        [176.9, -21.0],
      ],
    ]);
    const ring =
      unwrapAntimeridian(fiji).features[0].geometry.geometries[0]
        .coordinates[0];
    const lons = ring.map((c) => c[0]);
    expect(Math.min(...lons)).toBeCloseTo(176.9);
    expect(Math.max(...lons)).toBeCloseTo(181.8);
    expect(lons.every((l) => l > 0)).toBe(true);
  });

  it("leaves a non-crossing collection untouched", () => {
    const box = fc([
      [
        [30.7, -27.8],
        [32.8, -27.8],
        [32.8, -25.7],
        [30.7, -25.7],
        [30.7, -27.8],
      ],
    ]);
    const before = JSON.stringify(box);
    expect(JSON.stringify(unwrapAntimeridian(box))).toBe(before);
  });
});

describe("toLeafletBounds", () => {
  it("passes a normal box through unchanged", () => {
    expect(toLeafletBounds([30.7, -27.8, 32.8, -25.7])).toEqual([
      [-27.8, 30.7],
      [-25.7, 32.8],
    ]);
  });

  it("unwraps the east edge past 180° for a crossing box", () => {
    // east (-178.2) < west (176.9) → east drawn at 181.8, a narrow box.
    const [, [, east]] = toLeafletBounds([176.9, -21.0, -178.2, -12.5]);
    expect(east).toBeCloseTo(181.8);
  });
});
