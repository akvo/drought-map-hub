"use client";

import React, { useState, useEffect, useCallback } from "react";
import { Alert, Empty } from "antd";
import { api } from "@/lib";
import { useAdminLabel } from "@/lib/useAdminLabel";
import {
  ACTIVITY_STATUS,
  DROUGHT_CATEGORY_VALUE,
  SECTORS,
} from "@/static/config";

import RiskScoreBuildUp from "./RiskScoreBuildUp";
import SectorCard from "./SectorCard";
import ActivitySlideIn from "./ActivitySlideIn";
import AdministrationHeader from "../AdministrationHeader";
import TabLoader from "../TabLoader";

const SECTOR_ORDER = [3, 1, 5, 6, 2, 8, 4, 7];

const SECTOR_LIST = [...SECTORS].sort(
  (a, b) => SECTOR_ORDER.indexOf(a.id) - SECTOR_ORDER.indexOf(b.id),
);

const RiskLevelTab = ({
  administrationName,
  administrationId,
  region = "",
  zone = "",
}) => {
  const adminLabel = useAdminLabel();
  const [riskData, setRiskData] = useState(null);
  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [selectedActivityId, setSelectedActivityId] = useState(null);

  const fetchRiskData = useCallback(async () => {
    if (!administrationName || !administrationId) {
      setRiskData(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      // The Activity Library (/activities, /activity/{id}) is Phase E and is
      // not ported to the hub yet. Catch its fetch to [] so a non-JSON 404
      // (the hub's api helper throws on HTML) never rejects the risk-level
      // load — the risk score + sector cards still render, sectors just show
      // their "no activities" state.
      // ponytail: drop the .catch once the Activity Library backend lands (Phase E).
      const [riskData, activitiesRaw] = await Promise.all([
        api("GET", `/risk-levels/${administrationId}`),
        api("GET", `/activities?status=${ACTIVITY_STATUS.active}`).catch(
          () => [],
        ),
      ]);

      setRiskData(riskData?.administration ? riskData : null);

      const rawList = activitiesRaw?.data ?? activitiesRaw;
      setActivities(Array.isArray(rawList) ? rawList : []);
    } catch (err) {
      console.error("Error loading risk level:", err);
      setError("An unexpected error occurred while loading risk data.");
    } finally {
      setLoading(false);
    }
  }, [administrationName, administrationId]);

  useEffect(() => {
    fetchRiskData();
  }, [fetchRiskData]);

  if (!administrationName) {
    return (
      <div className="p-8 text-center bg-white rounded-b-lg">
        <Empty
          description={`Please select a ${adminLabel.one} from the map or dropdown to view detailed risk insights.`}
        />
      </div>
    );
  }

  if (loading) {
    return <TabLoader tip="Loading risk level details..." />;
  }

  if (error) {
    return (
      <div className="p-8 bg-white rounded-b-lg">
        <Alert
          message="Error Loading Data"
          description={error}
          type="error"
          showIcon
        />
      </div>
    );
  }

  const droughtKey = (riskData?.drought?.key || "none").toLowerCase();
  const dclass =
    DROUGHT_CATEGORY_VALUE[droughtKey] ?? DROUGHT_CATEGORY_VALUE.none;

  return (
    <div className="w-full bg-white border border-cardBorder border-t-0">
      <AdministrationHeader
        name={administrationName}
        region={region}
        zone={zone}
        dclass={dclass}
      />

      <div className="w-full flex flex-col lg:flex-row bg-[#F8FAFC] gap-x-2">
        <div className="w-full lg:w-[420px] flex flex-col">
          <RiskScoreBuildUp riskData={riskData} />
        </div>

        <div className="flex-1 flex flex-col items-start relative w-full bg-white border-l border-cardBorder">
          <div className="bg-white border-b border-cardBorder flex h-[70px] items-center p-4 w-full">
            <h2 className="font-['Inter'] font-semibold text-lg text-neutral-800 m-0">
              All response activities
            </h2>
          </div>

          <div className="flex flex-col w-full">
            {SECTOR_LIST.map((sector) => {
              const sectorActivities = (
                Array.isArray(activities) ? activities : []
              ).filter((act) => Number(act.sector) === sector.id);

              return (
                <SectorCard
                  key={sector.id}
                  sectorId={sector.id}
                  sectorName={sector.label}
                  description={sector.description}
                  administrationName={administrationName}
                  activities={sectorActivities}
                  onActivityClick={(id) => setSelectedActivityId(id)}
                />
              );
            })}
          </div>
        </div>
      </div>

      <ActivitySlideIn
        activityId={selectedActivityId}
        onClose={() => setSelectedActivityId(null)}
      />
    </div>
  );
};

export default RiskLevelTab;
