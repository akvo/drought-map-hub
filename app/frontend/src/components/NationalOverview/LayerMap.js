"use client";

import { useEffect, useMemo, useState } from "react";
import { ReactCompareSlider } from "react-compare-slider";
import { feature } from "topojson-client";
import { unwrapAntimeridian } from "@/lib/geo";
import {
  DEFAULT_CENTER,
  DROUGHT_CATEGORY_COLOR,
  DROUGHT_CATEGORY_LABEL,
} from "@/static/config";
import { useAdminLabel } from "@/lib/useAdminLabel";
import CDIMap from "@/components/Map/CDIMap";
import { Map as BaseMap } from "@/components/Map";
import MapLayerLegend from "./MapLayerLegend";

/**
 * Renders one National Overview map data tab from the layer contract (INS-3).
 *
 * The `type` discriminator decides the render mode, so adding a layer is a
 * backend change: nothing here is keyed on a specific tab name.
 *
 *   choropleth -> the existing admin-unit polygons, painted by value
 *   vector     -> a different geometry set entirely (agro-ecological zones)
 *   empty      -> an explicit "no data", never a blank map
 *
 * Drought class is NOT rendered here — it keeps OverviewMap and its
 * interactive per-category legend.
 */
const MAP_HEIGHT = 250;

const EmptyState = ({ reason }) => (
  <div className="w-full flex-1 min-h-[400px] bg-neutral-50 border border-dashed border-neutral-300 flex flex-col items-center justify-center gap-2 px-6 text-center">
    <span className="text-sm font-medium text-neutral-500">
      No data to display
    </span>
    <span className="text-xs text-neutral-400 max-w-sm">{reason}</span>
  </div>
);

/** value -> colour along a discrete ramp, for continuous choropleths. */
const rampColor = (value, legend) => {
  const { min, max, colors = [] } = legend || {};
  if (value == null || !colors.length) {
    return null;
  }
  if (!(max > min)) {
    return colors[Math.floor(colors.length / 2)];
  }
  const ratio = (value - min) / (max - min);
  const index = Math.min(
    colors.length - 1,
    Math.max(0, Math.floor(ratio * colors.length)),
  );
  return colors[index];
};

/** value -> colour by exact match, for categorical choropleths. */
const categoryColor = (value, legend) =>
  (legend?.categories || []).find((c) => c.key === value)?.color || null;

const isDroughtScheme = (legend) => legend?.scheme === "drought";

const droughtColor = (value) =>
  value == null ? null : DROUGHT_CATEGORY_COLOR[value] || null;

/** Numbers get thousands separators; category values pass through. */
const formatValue = (value, unit) => {
  if (value == null) {
    return "No data";
  }
  const shown =
    typeof value === "number" ? value.toLocaleString(undefined) : value;
  return unit ? `${shown} ${unit}` : shown;
};

const ValueInfoCard = ({ feature, onClose }) => {
  const adminLabel = useAdminLabel();
  if (!feature) {
    return null;
  }
  return (
    <div className="absolute top-2 left-2 z-[1000] bg-white rounded-md shadow-lg p-3 max-w-[220px]">
      <div className="flex items-center justify-between gap-2 mb-1">
        <span className="text-sm font-semibold text-neutral-800">
          {feature.name}
        </span>
        <button
          type="button"
          aria-label="Close"
          onClick={(e) => {
            e.stopPropagation();
            onClose();
          }}
          className="text-neutral-400 hover:text-neutral-600 text-xs"
        >
          x
        </button>
      </div>
      <span className="text-sm text-neutral-600">
        {formatValue(feature.value, feature.unit)}
      </span>
      {feature.confidence != null && (
        <span className="block text-xs text-neutral-400 mt-0.5">
          {feature.confidence}% of {adminLabel.many} agree
        </span>
      )}
    </div>
  );
};

const SELECTED_OUTLINE = {
  color: "#111827",
  weight: 3,
  opacity: 1,
  bringToFront: true,
};

const ChoroplethLayer = ({ layer, onAdminSelect, selectedId }) => {
  const [selectedFeature, setSelectedFeature] = useState(null);

  const byAdmin = useMemo(() => {
    const index = new Map();
    (layer.data || []).forEach((row) => {
      index.set(String(row.administration_id), row);
    });
    return index;
  }, [layer.data]);

  const drought = isDroughtScheme(layer.legend);
  const isCategorical = Boolean(layer.legend?.categories);

  const colorFor = (row) => {
    if (!row || row.value === undefined || row.value === null) {
      return null;
    }
    if (drought) {
      return droughtColor(row.value);
    }
    return isCategorical
      ? categoryColor(row.value, layer.legend)
      : rampColor(row.value, layer.legend);
  };

  useEffect(() => {
    setSelectedFeature(null);
  }, [layer.key]);

  return (
    <CDIMap
      layerKey={`${layer.key}-${(layer.data || []).length}-${selectedId ?? ""}`}
      scrollWheelZoom={false}
      onFeature={(feature) => {
        const adminId = feature?.properties?.administration_id;
        const color = colorFor(byAdmin.get(String(adminId)));
        const isSelected =
          selectedId != null && String(adminId) === String(selectedId);
        return {
          fillColor: color || "#F2F2F2",
          fillOpacity: color ? 0.8 : 0.15,
          ...(isSelected ? SELECTED_OUTLINE : {}),
        };
      }}
      onClick={(feature) => {
        const adminId = feature?.properties?.administration_id;
        const adminName = feature?.properties?.name;
        const row = byAdmin.get(String(adminId));
        setSelectedFeature({
          name: row?.group || adminName,
          value: drought
            ? DROUGHT_CATEGORY_LABEL[row?.value] || "No Data"
            : (row?.value ?? null),
          unit: drought ? null : layer.legend?.unit,
          confidence: row?.confidence,
        });
        onAdminSelect?.(adminId, adminName);
      }}
      height={MAP_HEIGHT}
      zoom={9}
    >
      {selectedFeature && (
        <ValueInfoCard
          feature={selectedFeature}
          onClose={() => setSelectedFeature(null)}
        />
      )}
    </CDIMap>
  );
};

const asFeatureCollection = (data) => {
  if (data?.type !== "Topology") {
    // Plain GeoJSON passthrough — unwrap it too, so dateline-crossing zones
    // render on one continuous frame like the TopoJSON branch below.
    return data ? unwrapAntimeridian(data) : data;
  }
  const objectKey = Object.keys(data.objects || {})[0];
  if (!objectKey) {
    return null;
  }
  return unwrapAntimeridian(feature(data, data.objects[objectKey]));
};

const VectorLayer = ({ layer }) => {
  const [geoData, setGeoData] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    setGeoData(null);
    setFailed(false);
    fetch(layer.url)
      .then((res) => (res.ok ? res.json() : Promise.reject(res.status)))
      .then((data) => active && setGeoData(asFeatureCollection(data)))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, [layer.url]);

  if (failed) {
    return <EmptyState reason="Could not load the zone boundaries." />;
  }
  if (!geoData) {
    return (
      <div className="w-full flex-1 min-h-[400px] bg-neutral-50 flex items-center justify-center text-sm text-neutral-400">
        Loading zones...
      </div>
    );
  }

  const rowFor = (feature) =>
    (layer.data || []).find(
      (row) => row.key === feature?.properties?.[layer.property],
    );

  const styleFor = (feature) => {
    const row = rowFor(feature);
    const color = isDroughtScheme(layer.legend)
      ? droughtColor(row?.value)
      : categoryColor(feature?.properties?.[layer.property], layer.legend);
    return {
      fillColor: color || "#CCCCCC",
      fillOpacity: 0.75,
      color: "#FFFFFF",
      weight: 1,
    };
  };

  return (
    <BaseMap
      center={DEFAULT_CENTER}
      height={MAP_HEIGHT}
      zoom={9}
      minZoom={7}
      scrollWheelZoom={false}
    >
      {(ReactLeaflet) => (
        <ReactLeaflet.GeoJSON
          data={geoData}
          style={styleFor}
          onEachFeature={(feature, leafletLayer) => {
            const row = rowFor(feature);
            if (!row?.label) {
              return;
            }
            const dclass = isDroughtScheme(layer.legend)
              ? ` — ${DROUGHT_CATEGORY_LABEL[row.value] || "No Data"}`
              : "";
            leafletLayer.bindTooltip(`${row.label}${dclass}`, {
              sticky: true,
            });
          }}
        />
      )}
    </BaseMap>
  );
};

const LayerMap = ({ layer, compareLayer, onAdminSelect, selectedAdminId }) => {
  if (!layer) {
    return null;
  }

  const renderBody = (target, interactive) => {
    switch (target.type) {
      case "choropleth":
        return (
          <ChoroplethLayer
            layer={target}
            onAdminSelect={interactive ? onAdminSelect : undefined}
            selectedId={selectedAdminId}
          />
        );
      case "vector":
        return <VectorLayer layer={target} />;
      case "empty":
        return <EmptyState reason={target.reason} />;
      default:
        return <EmptyState reason="This layer cannot be displayed." />;
    }
  };

  const side = (target, interactive) => (
    <div className="w-full">{renderBody(target, interactive)}</div>
  );

  return (
    <div className="w-full relative flex-1 flex flex-col">
      <div
        className="flex-1 min-h-0 flex flex-col [&_.bg-neutral-100]:!bg-[#F2F2F2] [&_.leaflet-container]:!bg-[#F2F2F2]"
        style={{ backgroundColor: "#F2F2F2" }}
      >
        {compareLayer ? (
          <ReactCompareSlider
            itemOne={side(compareLayer, false)}
            itemTwo={side(layer, true)}
            boundsPadding={0}
            clip="both"
            keyboardIncrement="5%"
            position={50}
          />
        ) : (
          renderBody(layer, true)
        )}
      </div>
      <MapLayerLegend layer={layer} />
    </div>
  );
};

export default LayerMap;
