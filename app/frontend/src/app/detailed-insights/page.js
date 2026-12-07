"use client";

import { useInsights } from "@/context/InsightsContextProvider";
import CdiTab from "@/components/Insights/CdiTab/CdiTab";

// CDI Explorer is the default (index) tab of /detailed-insights. The shell
// renders this only once an administration is selected, but guard anyway so a
// direct hit without a selection shows the shell's own empty state.
const CdiPage = () => {
  const { administrationId, selectedAdministration, region, zone } =
    useInsights();

  if (!administrationId) {
    return null;
  }

  return (
    <CdiTab
      administrationId={administrationId}
      administrationName={selectedAdministration}
      region={region}
      zone={zone}
    />
  );
};

export default CdiPage;
