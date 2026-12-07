"use client";

import { Doughnut } from "akvo-charts";
import { readCssVar } from "@/lib/helper";

const MiniDonutChart = ({ percentage = 0, size = 120 }) => {
  const fillColor = readCssVar("--primary-color", "#6b7280");
  const rawConfig = {
    series: [
      {
        type: "pie",
        radius: ["70%", "90%"],
        label: { show: false },
        labelLine: { show: false },
        silent: true,
        data: [
          { value: percentage, itemStyle: { color: fillColor } },
          { value: 100 - percentage, itemStyle: { color: "#F0F2F5" } },
        ],
      },
    ],
  };

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <Doughnut rawConfig={rawConfig} />
      <span className="absolute inset-0 flex items-center justify-center text-[14px] font-normal text-neutral-600">
        {percentage}%
      </span>
    </div>
  );
};

export default MiniDonutChart;
