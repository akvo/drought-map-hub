"use client";

import { useEffect, useState } from "react";
import { ReactCompareSlider } from "react-compare-slider";
import {
  DROUGHT_CATEGORY,
  DROUGHT_CATEGORY_CODE,
  DROUGHT_CATEGORY_COLOR,
  DROUGHT_CATEGORY_VALUE,
} from "@/static/config";
import { textOn } from "@/lib/helper";
import CDIMap from "@/components/Map/CDIMap";
import FeatureInfoCard from "@/components/Map/FeatureInfoCard";

const NO_DATA = DROUGHT_CATEGORY_VALUE.none;

const findCategory = (values, feature) => {
  if (!values || !Array.isArray(values)) return undefined;
  const adminId = feature?.properties?.administration_id;
  const match = values.find(
    (d) => String(d?.administration_id) === String(adminId),
  );
  return match?.category;
};

const categoryKey = (values, feature) => {
  const cat = findCategory(values, feature);
  return DROUGHT_CATEGORY_COLOR[cat] === undefined ? NO_DATA : cat;
};

const layerKeyOf = (values, visible, selectedId) =>
  values.map((v) => v?.category).join("-") +
  "|" +
  [...visible].sort().join(",") +
  `|${selectedId ?? ""}`;

const SELECTED_OUTLINE = {
  color: "#111827",
  weight: 3,
  opacity: 1,
  bringToFront: true,
};

const allCategoryValues = new Set(DROUGHT_CATEGORY.map((c) => c.value));

const OverviewMap = ({
  validatedValues = [],
  compareValues = [],
  onAdminSelect,
  selectedAdminId,
}) => {
  const [selectedFeature, setSelectedFeature] = useState(null);
  const [visibleCategories, setVisibleCategories] = useState(allCategoryValues);
  const isCompare = compareValues.length > 0;

  useEffect(() => {
    setSelectedFeature(null);
  }, [validatedValues, compareValues]);

  const toggleCategory = (value) => {
    setVisibleCategories((prev) => {
      const next = new Set(prev);
      if (next.has(value)) {
        next.delete(value);
      } else {
        next.add(value);
      }
      return next;
    });
  };

  const renderMap = (values, withCard) => (
    <div className="w-full">
      <CDIMap
        layerKey={layerKeyOf(values, visibleCategories, selectedAdminId)}
        dragging={!isCompare}
        scrollWheelZoom={false}
        onFeature={(feature) => {
          const cat = categoryKey(values, feature);
          const visible = visibleCategories.has(cat);
          const adminId = feature?.properties?.administration_id;
          const isSelected =
            selectedAdminId != null &&
            String(adminId) === String(selectedAdminId);
          return {
            fillColor: visible ? DROUGHT_CATEGORY_COLOR?.[cat] : "transparent",
            fillOpacity: visible ? 0.75 : 0,
            ...(isSelected ? SELECTED_OUTLINE : {}),
          };
        }}
        onClick={(feature) => {
          const adminId = feature?.properties?.administration_id;
          const adminName = feature?.properties?.name;
          const cat = categoryKey(values, feature);
          setSelectedFeature({
            name: adminName,
            category: cat,
          });
          if (onAdminSelect) {
            onAdminSelect(adminId, adminName);
          }
        }}
        height={250}
        zoom={9}
      >
        {withCard && (
          <FeatureInfoCard
            feature={selectedFeature}
            onClose={() => setSelectedFeature(null)}
          />
        )}
      </CDIMap>
    </div>
  );

  return (
    <div className="w-full relative">
      <div
        className="[&_.bg-neutral-100]:!bg-[#F2F2F2] [&_.leaflet-container]:!bg-[#F2F2F2]"
        style={{ backgroundColor: "#F2F2F2" }}
      >
        {isCompare ? (
          <ReactCompareSlider
            itemOne={renderMap(compareValues, false)}
            itemTwo={renderMap(validatedValues, true)}
            boundsPadding={0}
            clip="both"
            keyboardIncrement="5%"
            position={50}
          />
        ) : (
          renderMap(validatedValues, true)
        )}
      </div>

      <div className="w-full h-12 shrink-0 flex flex-nowrap items-center gap-4 px-4 bg-white overflow-x-auto">
        {DROUGHT_CATEGORY.map((cat) => {
          const active = visibleCategories.has(cat.value);
          return (
            <button
              key={cat.value}
              type="button"
              onClick={() => toggleCategory(cat.value)}
              title={cat.label}
              aria-label={cat.label}
              aria-pressed={active}
              className="flex shrink-0 items-center gap-2 text-sm text-neutral-700 cursor-pointer"
            >
              <span
                className="inline-flex items-center justify-center w-5 h-5 rounded border border-neutral-300"
                style={{
                  backgroundColor: active ? cat.color : "#d4d4d4",
                }}
              >
                {active && (
                  <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                    <path
                      d="M2.5 6L5 8.5L9.5 3.5"
                      stroke={textOn(cat.color)}
                      strokeWidth="1.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                )}
              </span>
              {DROUGHT_CATEGORY_CODE[cat.value]}
            </button>
          );
        })}
      </div>
    </div>
  );
};

export default OverviewMap;
