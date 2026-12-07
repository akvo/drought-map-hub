"use client";

import { useInsights } from "@/context/InsightsContextProvider";
import WeatherTab from "@/components/Insights/WeatherTab/WeatherTab";

const WeatherPage = () => {
  const { administrationId, selectedAdministration, region, zone } =
    useInsights();

  // The shell already renders its own empty state when no admin unit is
  // selected; guard anyway so WeatherTab never fetches with a null id.
  if (!administrationId) {
    return null;
  }

  return (
    <WeatherTab
      administrationId={administrationId}
      administrationName={selectedAdministration}
      region={region}
      zone={zone}
    />
  );
};

export default WeatherPage;
