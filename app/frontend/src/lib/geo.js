/**
 * Utility functions for GeoJSON processing and geographic calculations
 */

/**
 * Calculate the center (centroid) of a GeoJSON
 * @param {Object} geojsonData - The GeoJSON data
 * @returns {Object|null} - Center coordinates as {lat: number, lng: number} or null if invalid
 */
export const calculateGeoJSONCenter = (geojsonData) => {
  if (
    !geojsonData ||
    !geojsonData.features ||
    geojsonData.features.length === 0
  ) {
    return null;
  }

  let totalLat = 0;
  let totalLng = 0;
  let pointCount = 0;

  // Function to extract coordinates from different geometry types
  const extractCoordinates = (geometry) => {
    if (!geometry || !geometry.coordinates) return;

    switch (geometry.type) {
      case "Point":
        totalLng += geometry.coordinates[0];
        totalLat += geometry.coordinates[1];
        pointCount++;
        break;

      case "LineString":
        geometry.coordinates.forEach((coord) => {
          totalLng += coord[0];
          totalLat += coord[1];
          pointCount++;
        });
        break;

      case "Polygon":
        // Use only the outer ring (first array)
        geometry.coordinates[0].forEach((coord) => {
          totalLng += coord[0];
          totalLat += coord[1];
          pointCount++;
        });
        break;

      case "MultiPoint":
        geometry.coordinates.forEach((coord) => {
          totalLng += coord[0];
          totalLat += coord[1];
          pointCount++;
        });
        break;

      case "MultiLineString":
        geometry.coordinates.forEach((lineString) => {
          lineString.forEach((coord) => {
            totalLng += coord[0];
            totalLat += coord[1];
            pointCount++;
          });
        });
        break;

      case "MultiPolygon":
        geometry.coordinates.forEach((polygon) => {
          // Use only the outer ring of each polygon
          polygon[0].forEach((coord) => {
            totalLng += coord[0];
            totalLat += coord[1];
            pointCount++;
          });
        });
        break;

      case "GeometryCollection":
        geometry.geometries.forEach((geom) => {
          extractCoordinates(geom);
        });
        break;
    }
  };

  // Extract coordinates from all features
  geojsonData.features.forEach((feature) => {
    if (feature.geometry) {
      extractCoordinates(feature.geometry);
    }
  });

  if (pointCount === 0) {
    return null;
  }

  // Calculate the centroid
  return {
    lat: totalLat / pointCount,
    lng: totalLng / pointCount,
  };
};

/**
 * Extract properties from the first feature of a GeoJSON FeatureCollection
 * @param {Object} geojsonData - The GeoJSON data
 * @returns {Array} - Array of property objects with name and value
 */
export const extractGeoJSONProperties = (geojsonData) => {
  if (
    !geojsonData ||
    geojsonData.type !== "FeatureCollection" ||
    !geojsonData.features ||
    geojsonData.features.length === 0
  ) {
    return [];
  }

  const properties = geojsonData.features[0].properties || {};
  return Object.keys(properties).map((key) => ({
    name: key,
    value: properties[key],
  }));
};

// Wrap a [0,360) longitude back into [-180,180].
const unwrap360 = (lon) => (lon > 180 ? lon - 360 : lon);

/**
 * Compute a bounding box from GeoJSON that stays correct across the antimeridian.
 *
 * A naive min/max of longitudes (what turf.bbox does) returns [-180, s, 180, n]
 * for a country straddling the 180° meridian (e.g. Fiji: 176.9°E … -178.2°W),
 * which spans the whole globe. We measure the longitude span both in the normal
 * [-180,180] frame and in a [0,360) frame and keep the narrower one.
 *
 * @param {Object} geojsonData - The GeoJSON data
 * @returns {Array|null} [west, south, east, north], or null if no coordinates.
 *   When the geometry crosses the antimeridian, west > east (the CDP-2 convention).
 */
export const calculateBoundingBox = (geojsonData) => {
  let minLat = Infinity;
  let maxLat = -Infinity;
  let minLon = Infinity; // normal [-180,180] frame
  let maxLon = -Infinity;
  let min360 = Infinity; // [0,360) frame
  let max360 = -Infinity;

  const visit = (lon, lat) => {
    if (lat < minLat) minLat = lat;
    if (lat > maxLat) maxLat = lat;
    if (lon < minLon) minLon = lon;
    if (lon > maxLon) maxLon = lon;
    const lon360 = lon < 0 ? lon + 360 : lon;
    if (lon360 < min360) min360 = lon360;
    if (lon360 > max360) max360 = lon360;
  };

  const walk = (node) => {
    if (!Array.isArray(node)) return;
    if (typeof node[0] === "number" && typeof node[1] === "number") {
      visit(node[0], node[1]);
    } else {
      node.forEach(walk);
    }
  };

  const walkGeom = (geom) => {
    if (!geom) return;
    if (geom.type === "GeometryCollection") {
      (geom.geometries || []).forEach(walkGeom);
    } else {
      walk(geom.coordinates);
    }
  };

  (geojsonData?.features || []).forEach((f) => walkGeom(f?.geometry));
  if (!Number.isFinite(minLat)) return null;

  const crosses = max360 - min360 < maxLon - minLon;
  const west = crosses ? unwrap360(min360) : minLon;
  const east = crosses ? unwrap360(max360) : maxLon;
  return [west, minLat, east, maxLat];
};

/**
 * Convert [west, south, east, north] to Leaflet [[south,west],[north,east]] bounds.
 * When the box crosses the antimeridian (east < west) the eastern edge is unwrapped
 * past 180° so Leaflet draws a narrow box over the dateline, not around the globe.
 * @param {Array} bbox - [west, south, east, north]
 * @returns {Array} [[south, west], [north, east]]
 */
export const toLeafletBounds = ([west, south, east, north]) => [
  [south, west],
  [north, east < west ? east + 360 : east],
];

/**
 * Shift western-hemisphere longitudes by +360 when a FeatureCollection crosses
 * the antimeridian, so Leaflet sees one continuous shape (e.g. Fiji at 177…182°)
 * instead of a globe-wide [-180,180] span that makes fitBounds zoom out to the
 * whole world. Returns the input unchanged when it does not cross. Mutates the
 * coordinate arrays in place (the caller builds fresh GeoJSON each load).
 * @param {Object} geojson - A GeoJSON FeatureCollection
 * @returns {Object} the same object, with crossing geometries unwrapped
 */
export const unwrapAntimeridian = (geojson) => {
  const bbox = calculateBoundingBox(geojson);
  if (!bbox || bbox[2] >= bbox[0]) {
    return geojson; // no coordinates, or does not cross (east >= west)
  }
  const shift = (coords) => {
    if (typeof coords[0] === "number") {
      if (coords[0] < 0) coords[0] += 360;
      return;
    }
    coords.forEach(shift);
  };
  const shiftGeom = (geom) => {
    if (!geom) return;
    if (geom.type === "GeometryCollection") {
      (geom.geometries || []).forEach(shiftGeom);
    } else if (geom.coordinates) {
      shift(geom.coordinates);
    }
  };
  (geojson.features || []).forEach((f) => shiftGeom(f.geometry));
  return geojson;
};

/**
 * Validate if the data is a valid GeoJSON structure
 * @param {Object} data - Data to validate
 * @returns {boolean} - True if valid GeoJSON structure
 */
export const isValidGeoJSON = (data) => {
  if (!data || typeof data !== "object") {
    return false;
  }

  // Check if it has a type property
  if (!data.type) {
    return false;
  }

  // Check for valid GeoJSON types
  const validTypes = [
    "FeatureCollection",
    "Feature",
    "Point",
    "LineString",
    "Polygon",
    "MultiPoint",
    "MultiLineString",
    "MultiPolygon",
    "GeometryCollection",
  ];

  return validTypes.includes(data.type);
};
