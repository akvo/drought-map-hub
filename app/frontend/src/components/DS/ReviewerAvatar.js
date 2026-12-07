import { Avatar } from "antd";

/**
 * Reviewer avatar (Figma 3254:40080, Avatar / xs).
 *
 * Reviewed and unreviewed share the fill — the tick is the only difference the
 * design draws between them. The brand shades follow the wizard theme (DIH-10)
 * via the --primary-* CSS vars, so avatars recolour with the chosen theme.
 */
const SUCCESS_300 = "#60DB94";

// Path exported from the Figma "check" icon, scaled into an 8px badge.
const CheckBadge = () => (
  <span
    className="absolute flex items-center justify-center rounded-full"
    style={{
      width: 8,
      height: 8,
      right: -1,
      bottom: 0,
      backgroundColor: SUCCESS_300,
      border: "1px solid #ffffff",
    }}
  >
    <svg width="4.75" height="3.5" viewBox="0 0 6.33333 4.66667" fill="none">
      <path
        d="M5.83333 0.5L2.16667 4.16667L0.5 2.5"
        stroke="white"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  </span>
);

const ReviewerAvatar = ({ label, size = 24, reviewed = false, ...props }) => (
  <span className="relative inline-flex">
    <Avatar
      size={size}
      style={{
        backgroundColor: "var(--primary-tint)",
        color: "var(--primary-color)",
        border: "1px solid var(--primary-100)",
        fontSize: 12,
        lineHeight: "18px",
        letterSpacing: "0.12px",
      }}
      {...props}
    >
      {label}
    </Avatar>
    {reviewed && <CheckBadge />}
  </span>
);

export default ReviewerAvatar;
