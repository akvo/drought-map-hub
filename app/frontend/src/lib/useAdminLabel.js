"use client";

import { useAppContext } from "@/context/AppContextProvider";
import { ADMIN_LABEL_DEFAULT } from "@/static/config";

/**
 * DIH-6: read the admin-unit noun (singular/plural) from config.
 *
 * Source is `appConfig.admin_label` (delivered by SetupResponseSerializer ->
 * the appConfig cookie/context, the same path as useModule). Another country
 * overrides it (e.g. { one: "District", many: "Districts" }).
 *
 * Usage:
 *   const adminLabel = useAdminLabel();
 *   <Column title={adminLabel.one} />            // "Inkhundla" / "District"
 *   <span>{`REMAINING ${adminLabel.many.toUpperCase()}`}</span>
 */
export const useAdminLabel = () => {
  const ctx = useAppContext();
  const label = ctx?.appConfig?.admin_label;
  return {
    one: label?.one || ADMIN_LABEL_DEFAULT.one,
    many: label?.many || ADMIN_LABEL_DEFAULT.many,
  };
};
