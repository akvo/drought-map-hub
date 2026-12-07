import classNames from "classnames";
import {
  DROUGHT_CATEGORY_CODE,
  DROUGHT_CATEGORY_COLOR,
  DROUGHT_CATEGORY_LABEL,
} from "@/static/config";
import { textOn } from "@/lib/helper";

/**
 * D-score chip (48x25, radius 4, 600 weight).
 *
 * Hue and copy come from DROUGHT_CATEGORY_* in static/config — the backend owns
 * the ramp, so the badge can never disagree with the map. Ink is derived from
 * the fill's luminance, so it stays legible across the whole ramp.
 */
const DroughtScore = ({ level, size = "md", className = "" }) => {
  const color = DROUGHT_CATEGORY_COLOR?.[level];
  if (!color) {
    return <span className="text-[#a4a4a4]">&mdash;</span>;
  }
  return (
    <span
      title={DROUGHT_CATEGORY_LABEL?.[level]}
      className={classNames(
        "inline-flex items-center justify-center rounded border border-black/5 font-semibold",
        size === "sm"
          ? "h-[22px] min-w-[40px] px-1.5 text-xs"
          : "h-[25px] min-w-[48px] px-1.5 text-sm",
        className,
      )}
      style={{ backgroundColor: color, color: textOn(color) }}
    >
      {DROUGHT_CATEGORY_CODE?.[level]}
    </span>
  );
};

export default DroughtScore;
