import classNames from "classnames";

/**
 * Summary stat card (Figma 3229:35878).
 *
 * `delta` is {value, direction} — the change against the previous publication
 * month. It is null for the first publication, and the card then renders no
 * arrow at all (design D-8).
 */
const ARROW = { up: "↑", down: "↓", flat: "" };
const ARROW_COLOR = {
  up: "text-[#027A48]",
  down: "text-[#B10D0B]",
  flat: "text-[#606060]",
};

const MetricCard = ({
  label,
  value,
  delta = null,
  deltaSuffix = "",
  sublabel = "",
  className = "",
  onClick = null,
  active = false,
}) => {
  // A card that filters the table is a control, so it renders as a real
  // button — focusable and operable by keyboard — rather than a div with a
  // click handler. `active` makes it a toggle: aria-pressed tells assistive
  // tech the filter is on, and the border says so visually.
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick || undefined}
      aria-pressed={onClick ? active : undefined}
      title={
        onClick
          ? active
            ? "Filtering by this. Click to clear."
            : "Click to filter the table by this"
          : undefined
      }
      className={classNames(
        "flex min-w-0 flex-1 flex-col gap-4 border bg-white p-4",
        active ? "border-primary bg-primary-tint" : "border-cardBorder",
        onClick &&
          "text-left hover:bg-[#f7f8fa] focus:outline-none " +
            "focus-visible:ring-2 focus-visible:ring-primary",
        className,
      )}
    >
      <span className="text-base font-normal leading-6 text-[#333333]">
        {label}
      </span>
      {/* The value and its change line are one block (Figma "Number and
          badge"): 4px apart, 16px below the label. */}
      <span className="flex flex-col gap-1">
        <span className="text-[28px] font-bold leading-[42px] text-[#333333]">
          {value}
        </span>
        <span className="flex flex-wrap items-center gap-2 text-sm leading-[21px] text-[#606060]">
          {delta && (
            <span
              className={classNames(
                "font-medium",
                ARROW_COLOR[delta.direction],
              )}
            >
              {ARROW[delta.direction]} {Math.abs(delta.value)}
              {deltaSuffix}
            </span>
          )}
          {sublabel}
        </span>
      </span>
    </Tag>
  );
};

export default MetricCard;
