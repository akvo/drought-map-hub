"use client";

import dayjs from "dayjs";
import {
  DROUGHT_CATEGORY_CODE,
  DROUGHT_CATEGORY_COLOR,
  DROUGHT_CATEGORY_LABEL,
  DROUGHT_CATEGORY_VALUE,
} from "@/static/config";
import MonthlyStatusGrid from "../IksTab/MonthlyStatusGrid";
import { textOn } from "@/lib/helper";

const EMPTY = "-";

const CLASSES = Object.values(DROUGHT_CATEGORY_VALUE).filter(
  (value) => value !== DROUGHT_CATEGORY_VALUE.none,
);

const VALUE_BY_CODE = Object.fromEntries(
  CLASSES.map((value) => [DROUGHT_CATEGORY_CODE[value], value]),
);

const cellStyle = (state) => {
  const value = VALUE_BY_CODE[state];
  if (value == null) {
    return { className: "bg-brandTint text-neutral-400" };
  }
  const fill = DROUGHT_CATEGORY_COLOR[value];
  return { style: { backgroundColor: fill, color: textOn(fill) } };
};

const cellLabel = (period) => dayjs(period, "YYYY-MM").format("MMM YYYY");

/**
 * "D-class classification history", rendered with the same MonthlyStatusGrid
 * the IKS soil and vegetation strips use — one cell per month, month label
 * beneath, legend under a divider.
 *
 * Three inputs collapse to one empty cell, on purpose: a month with no
 * publication, a published month carrying no decision for this area, and
 * `-9999` (published, but the CDI had no signal). All three mean "no class to
 * show" to a reader, and the backend pads every month in the window so the
 * strip never shifts when one is missing.
 */
const DclassHistory = ({ breakdown, meta }) => {
  const cells = breakdown?.data ?? [];
  if (!cells.length) {
    return null;
  }

  const span =
    meta?.from && meta?.to
      ? `${cellLabel(meta.from)} → ${cellLabel(meta.to)}`
      : "";

  return (
    <div className="border-b border-cardBorder">
      <MonthlyStatusGrid
        title="D-class classification history"
        subtitle={["Monthly validated output", span, "one cell per month"]
          .filter(Boolean)
          .join(" · ")}
        weeks={cells.map((cell) => cellLabel(cell.period))}
        statesMap={(idx) => {
          const value = cells[idx]?.value;
          if (value == null || value === DROUGHT_CATEGORY_VALUE.none) {
            return EMPTY;
          }
          return DROUGHT_CATEGORY_CODE[value] ?? EMPTY;
        }}
        cellStyle={cellStyle}
        emptyLabel="No data"
        legend={CLASSES.map((value) => ({
          hex: DROUGHT_CATEGORY_COLOR[value],
          label: DROUGHT_CATEGORY_LABEL[value],
        }))}
      />
    </div>
  );
};

export default DclassHistory;
