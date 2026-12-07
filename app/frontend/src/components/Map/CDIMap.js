"use client";

// import L from "leaflet";
// import "leaflet.pattern";
import { DEFAULT_CENTER } from "@/static/config";
import Map from "./Map";
import { useMap, GeoJSON } from "react-leaflet";
import {
  dotShapeOptions,
  // patternOptions,
  styleOptions,
} from "@/static/poly-styles";
import { useAppContext } from "@/context/AppContextProvider";
import { Flex, Spin } from "antd";
import CDIMapLegend from "./CDIMapLegend";
import { useCallback, useEffect, useRef, useState } from "react";
import { getAppConfig } from "@/lib";

// DIH-5: the real framing is fitBounds() on the loaded boundary (see
// CDIGeoJSON). These are only the pre-load view and are world-generic, not
// country-tuned — any country frames correctly once its boundary loads. A
// caller or config can still override them via props.
const DEFAULT_ZOOM = 5;
const DEFAULT_MIN_ZOOM = 2;

const CDIGeoJSON = ({
  geoData,
  onEachFeature,
  style,
  layerKey = "geodata",
}) => {
  const map = useMap();
  const { refreshMap } = useAppContext();
  const layerRef = useRef(null);

  if (refreshMap) {
    return (
      <Flex align="center" justify="center" className="w-full h-full" vertical>
        <Spin tip="Updating..." />
      </Flex>
    );
  }

  return (
    <GeoJSON
      key={layerKey}
      data={geoData}
      weight={1}
      onEachFeature={(feature, layer) => onEachFeature(feature, layer, map)}
      style={style}
      ref={(ref) => {
        layerRef.current = ref;
        if (ref) {
          const bounds = ref.getBounds();
          if (bounds.isValid()) {
            map.fitBounds(bounds, { padding: [10, 10] });
          }
        }
      }}
    />
  );
};

const CDIMap = ({
  children,
  onFeature,
  onClick = () => {},
  style = {},
  layerKey = "geodata",
  ...props
}) => {
  const [mapCenter, setMapCenter] = useState(null);
  const [mapIsReady, setMapIsReady] = useState(false);
  const appContext = useAppContext();
  const geoData = appContext?.geoData || window?.topojson;

  const onEachFeature = (feature, layer) => {
    const custom = typeof onFeature === "function" ? onFeature(feature) : {};
    layer.setStyle({
      ...styleOptions,
      fillColor: custom?.fillColor || dotShapeOptions?.fillColor,
      fillOpacity: custom?.fillOpacity ?? styleOptions?.fillOpacity,
      weight: custom?.weight ?? styleOptions?.weight,
      color: custom?.color || styleOptions?.color,
      opacity: custom?.opacity ?? styleOptions?.opacity,
    });
    // National Overview highlights the selected admin unit by raising it above
    // its neighbours (INS-3); other callers never set this flag.
    if (custom?.bringToFront) {
      layer.bringToFront();
    }
    layer.on({
      click: () => (typeof onClick === "function" ? onClick(feature) : null),
    });
  };

  const loadMapCenter = useCallback(async () => {
    if (!mapIsReady && mapCenter !== null && geoData) {
      setMapIsReady(true);
    }
    if (mapCenter !== null) {
      return;
    }
    const appConfig = await getAppConfig();
    if (appConfig?.map_center && typeof appConfig?.map_center === "string") {
      try {
        const mapCenter = JSON.parse(appConfig.map_center);
        if (mapCenter?.lat && mapCenter?.lng) {
          setMapCenter([mapCenter.lat, mapCenter.lng]);
        } else {
          setMapCenter(DEFAULT_CENTER);
        }
      } catch (err) {
        console.error("Invalid map_center format in app config:", err);
        setMapCenter(DEFAULT_CENTER);
        return;
      }
    } else {
      setMapCenter(DEFAULT_CENTER);
    }
  }, [mapCenter, mapIsReady, geoData]);

  useEffect(() => {
    loadMapCenter();
  }, [loadMapCenter]);

  if (!mapIsReady) {
    return null;
  }

  return (
    <div className="relative bg-neutral-100">
      {children}
      <Map
        center={mapCenter}
        height={80}
        zoom={DEFAULT_ZOOM}
        minZoom={DEFAULT_MIN_ZOOM}
        scrollWheelZoom={false}
        {...props}
      >
        {() => (
          <CDIGeoJSON {...{ geoData, onEachFeature, layerKey }} style={style} />
        )}
      </Map>
    </div>
  );
};

CDIMap.Legend = CDIMapLegend;

export default CDIMap;
