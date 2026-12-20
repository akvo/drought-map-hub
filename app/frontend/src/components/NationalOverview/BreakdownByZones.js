"use client";

import { useState } from "react";
import { DROUGHT_CATEGORY } from "@/static/config";
import TabButtons from "@/components/TabButtons";
import ZoneBreakdown from "@/components/ZoneBreakdown";
import { usePrintContext } from "@/context/PrintContextProvider";
import { useAdminLabel } from "@/lib/useAdminLabel";

const GROUPING_OPTIONS = [
  { value: "climatic", label: "Agro-ecological zones" },
  { value: "regions", label: "Regions" },
];

const hasZoneData = (d) => (d?.zones?.data?.length || 0) > 0;

const BreakdownByZones = ({ regionsData, climaticData }) => {
  const [grouping, setGrouping] = useState("climatic");
  const { printMode } = usePrintContext() ?? {};
  const adminLabel = useAdminLabel();

  // Offer a grouping only when it has data, and hide the whole section when
  // neither does — never an empty piechart grid (DIH-2 D-4). Hooks run first
  // so the early return stays below them.
  const available = GROUPING_OPTIONS.filter((o) =>
    o.value === "climatic"
      ? hasZoneData(climaticData)
      : hasZoneData(regionsData),
  );
  if (available.length === 0) {
    return null;
  }

  const activeGrouping = available.some((o) => o.value === grouping)
    ? grouping
    : available[0].value;
  const isClimatic = activeGrouping === "climatic";
  const currentData = isClimatic ? climaticData : regionsData;
  const zones = currentData?.zones || { data: [] };
  const trends = currentData?.trends || { data: [] };
  const breakdowns = currentData?.breakdowns || { data: [] };

  const otherOption = GROUPING_OPTIONS.find((o) => o.value !== activeGrouping);
  const otherData = isClimatic ? regionsData : climaticData;

  return (
    <section className="w-full">
      <div className="border border-neutral-200 bg-white">
        <div className="flex items-center justify-between p-4 border-b border-neutral-200">
          <h2 className="text-lg font-semibold text-neutral-800">
            Breakdown by zones
          </h2>
          <TabButtons
            options={available}
            value={activeGrouping}
            onChange={setGrouping}
          />
        </div>

        <ZoneBreakdown
          zones={zones}
          trends={trends}
          breakdowns={breakdowns}
          columns={isClimatic ? 3 : 2}
        />

        <div className="flex flex-wrap items-center gap-4 p-4">
          {DROUGHT_CATEGORY.map((item) => (
            <span
              key={item.value}
              className="flex items-center gap-1.5 text-xs text-neutral-500"
            >
              <span
                className="inline-block w-3 h-3 rounded-sm border border-neutral-300"
                style={{ backgroundColor: item.color }}
              />
              {item.label}
            </span>
          ))}
          <span className="ml-auto text-xs text-neutral-400 italic">
            Piecharts show division of drought level per{" "}
            {adminLabel.one.toLowerCase()} in the region.
          </span>
        </div>
      </div>

      {printMode && available.length > 1 && (
        <div className="overview-print-only" aria-hidden>
          <div className="border border-neutral-200 bg-white">
            <div className="flex items-center justify-between p-4 border-b border-neutral-200">
              <h2 className="text-lg font-semibold text-neutral-800">
                Breakdown by zones — {otherOption?.label}
              </h2>
            </div>
            <ZoneBreakdown
              zones={otherData?.zones || { data: [] }}
              trends={otherData?.trends || { data: [] }}
              breakdowns={otherData?.breakdowns || { data: [] }}
              columns={isClimatic ? 2 : 3}
            />
          </div>
        </div>
      )}
    </section>
  );
};

export default BreakdownByZones;
