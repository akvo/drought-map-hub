"use client";

import { useInsights } from "@/context/InsightsContextProvider";
import RiskLevelTab from "@/components/Insights/RiskLevel/RiskLevelTab";

const RiskLevelPage = () => {
  const { administrationId, selectedAdministration, region, zone } =
    useInsights();

  if (!administrationId) {
    return null;
  }

  return (
    <RiskLevelTab
      administrationId={administrationId}
      administrationName={selectedAdministration}
      region={region}
      zone={zone}
    />
  );
};

export default RiskLevelPage;
