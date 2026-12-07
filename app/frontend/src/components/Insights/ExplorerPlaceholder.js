import { InfoCircleOutlined } from "@ant-design/icons";

/**
 * Centered placeholder shown in a Detailed insights tab whose full explorer is
 * not ported yet (or is unavailable on this deployment). Themed via the brand
 * token so it recolours with the operator's palette.
 */
const ExplorerPlaceholder = ({
  message = "This explorer is being ported.",
}) => (
  <div className="flex min-h-[480px] w-full flex-col items-center justify-center gap-4 border-l border-r border-b border-cardBorder bg-white px-4 text-center">
    <div className="flex h-12 w-12 items-center justify-center rounded-lg border border-cardBorder bg-primary-tint">
      <InfoCircleOutlined className="text-xl text-primary" />
    </div>
    <p className="mb-0 max-w-md text-base text-neutral-500">{message}</p>
  </div>
);

export default ExplorerPlaceholder;
