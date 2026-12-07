import React from "react";
import { SECTOR_STYLES, SECTOR_CARD_ICONS } from "@/static/config";
import tokens from "@/static/tokens";

export default function SectorBadge({ sector, label, className = "" }) {
  const secColor = SECTOR_STYLES[sector]?.color || tokens.brand.primary;
  return (
    <span
      style={{ backgroundColor: secColor }}
      className={`inline-flex items-center gap-[8px] pl-[6px] pr-[8px] py-[2px] rounded-[4px] text-white text-[14px] leading-[21px] font-normal whitespace-nowrap ${className}`}
    >
      <span className="brightness-0 invert flex items-center shrink-0 size-[16px] [&>img]:size-[16px] [&>svg]:size-[16px]">
        {SECTOR_CARD_ICONS[sector]}
      </span>
      {label}
    </span>
  );
}
