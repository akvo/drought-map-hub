import React from "react";
import { ACTIVITY_INDICATORS, DROUGHT_CATEGORY_CODE } from "@/static/config";
import ConditionItem from "./ConditionItem";

export default function TriggerConditionsView({ triggers }) {
  if (!triggers)
    return (
      <div className="text-neutral-500 text-sm">No trigger conditions set</div>
    );

  const dclass = triggers.dclass;
  const vuln = triggers.vuln;
  const exp = triggers.exp || [];
  const other = triggers.other;

  const hasDclass = dclass && dclass.class !== null;
  const hasVuln = vuln && vuln.value !== null;
  const hasExp = exp.length > 0;
  const hasOther = !!other;

  if (!hasDclass && !hasVuln && !hasExp && !hasOther) {
    return (
      <div className="text-neutral-500 text-sm">No trigger conditions set</div>
    );
  }

  const getOpSign = (op) => (op === 2 ? "≤" : "≥");

  const indicatorLabels = {};
  ACTIVITY_INDICATORS.forEach((ind) => {
    indicatorLabels[ind.key] = ind.label;
  });

  return (
    <div className="flex flex-col text-neutral-800">
      <h3 className="text-textBody font-medium text-base m-0 pb-4 border-b border-neutral-200">
        Trigger condition
      </h3>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-6 pt-4">
        <ConditionItem
          label="D-class threshold"
          value={
            hasDclass
              ? // `class` is a DroughtCategory value, not a D-number: 3 is D2.
                `${DROUGHT_CATEGORY_CODE[dclass.class] ?? dclass.class}+, for ${dclass.months} month${dclass.months > 1 ? "s" : ""} or more`
              : "-"
          }
        />

        <ConditionItem
          label="Vulnerability"
          value={
            hasVuln
              ? `IPC food security phase ${getOpSign(vuln.op)} ${vuln.value}`
              : "-"
          }
        />

        <ConditionItem
          label="Exposure"
          className="flex flex-col md:col-span-2"
          value={
            hasExp ? (
              <div className="flex flex-col gap-1.5">
                {exp.map((item) => (
                  <div key={item.indicator}>
                    {indicatorLabels[item.indicator] || item.indicator}{" "}
                    {getOpSign(item.op)} {item.value?.toLocaleString()}
                  </div>
                ))}
              </div>
            ) : (
              "-"
            )
          }
        />

        {hasOther && (
          <ConditionItem
            label="Other condition"
            className="flex flex-col md:col-span-2"
            value={<span className="italic">&quot;{other}&quot;</span>}
          />
        )}
      </div>
    </div>
  );
}
