"use client";

import { useInsights } from "@/context/InsightsContextProvider";
import IksTab from "@/components/Insights/IksTab/IksTab";

const IksPage = () => {
  const { administrationId, selectedAdministration, region, zone } =
    useInsights();

  if (!administrationId) {
    return null;
  }

  return (
    <IksTab
      administrationId={administrationId}
      administrationName={selectedAdministration}
      region={region}
      zone={zone}
    />
  );
};

export default IksPage;
