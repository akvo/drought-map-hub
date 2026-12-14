"use client";

import Script from "next/script";
import { feature } from "topojson-client";
import { useAppDispatch } from "@/context/AppContextProvider";
import { unwrapAntimeridian } from "@/lib/geo";

const DynamicScript = () => {
  const appDispatch = useAppDispatch();
  return (
    <Script
      src="/config.js"
      onLoad={() => {
        if (window?.topojson) {
          const geoData = unwrapAntimeridian(
            feature(
              window.topojson,
              window.topojson.objects[Object.keys(window.topojson.objects)[0]],
            ),
          );
          appDispatch({
            type: "SET_GEODATA",
            payload: geoData,
          });

          const { features } = geoData;
          const administrations = features
            ?.map(({ properties }) => properties)
            ?.map(({ administration_id, name }) => ({
              administration_id,
              name,
            }));
          appDispatch({
            type: "SET_ADM",
            payload: administrations,
          });
        }
      }}
    />
  );
};

export default DynamicScript;
