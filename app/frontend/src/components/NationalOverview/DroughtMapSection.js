"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { Button, Select, Skeleton } from "antd";
import { CalendarOutlined, CloseCircleOutlined } from "@ant-design/icons";
import TabButtons from "@/components/TabButtons";
import MetricCard from "./MetricCard";
import { api } from "@/lib";
import { useAdminLabel } from "@/lib/useAdminLabel";
import { useModule } from "@/lib/useModule";
import { usePrintContext } from "@/context/PrintContextProvider";

const OverviewMap = dynamic(() => import("./OverviewMap"), { ssr: false });
const LayerMap = dynamic(() => import("./LayerMap"), { ssr: false });

const NO_COMPARE = 0;

const DROUGHT_CLASS = "drought-class";

const PRINT_SECTION_KEY = "drought-map";

const monthOf = (dates, id) => {
  const label = dates.find((d) => d.value === id)?.label || "";
  const yearMonth = label.slice(0, 7);
  return /^\d{4}-\d{2}$/.test(yearMonth) ? yearMonth : null;
};

const fetchLayerPayload = (key, yearMonth) => {
  const query = yearMonth ? `?year_month=${yearMonth}` : "";
  return api("GET", `/insights/map-layer/${key}${query}`).catch((err) => {
    console.error(err);
    return {
      key,
      type: "empty",
      reason: "This layer could not be loaded.",
    };
  });
};

const MetricSkeletonCard = () => (
  <div className="w-full flex-1 border-b border-neutral-200 p-4 flex flex-col justify-between min-h-[95px] animate-pulse">
    <div className="flex items-center justify-between mb-2">
      <div className="h-4 w-32 bg-neutral-200 rounded" />
      <div className="h-5 w-5 bg-neutral-200 rounded-full" />
    </div>
    <div className="flex items-end justify-between gap-4 mt-2">
      <div className="h-7 w-20 bg-neutral-200 rounded" />
      <div className="h-6 w-12 bg-neutral-200 rounded" />
    </div>
  </div>
);

const DroughtMapSection = ({
  mapId,
  dates = [],
  validatedValues = [],
  metrics,
  mapData,
}) => {
  const adminLabel = useAdminLabel();
  const defaultLayer = mapData?.activeLayer ?? DROUGHT_CLASS;
  const [activeLayer, setActiveLayer] = useState(defaultLayer);
  const [layerPayload, setLayerPayload] = useState(null);
  const [compareLayerPayload, setCompareLayerPayload] = useState(null);
  const [currentID, setCurrentID] = useState(mapId ?? null);
  const [compareID, setCompareID] = useState(NO_COMPARE);
  const [values, setValues] = useState(validatedValues);
  const [compareValues, setCompareValues] = useState([]);

  const [metricsState, setMetricsState] = useState(metrics);
  const [selectedAdminId, setSelectedAdminId] = useState(null);
  const [selectedAdminName, setSelectedAdminName] = useState("");
  const [isMetricsLoading, setIsMetricsLoading] = useState(false);
  const [isMapLoading, setIsMapLoading] = useState(false);

  useEffect(() => {
    if (currentID === mapId && !selectedAdminId) {
      setMetricsState(metrics);
      return;
    }
    let active = true;
    const params = new URLSearchParams();
    const yearMonth = monthOf(dates, currentID);
    if (yearMonth) {
      params.set("year_month", yearMonth);
    }
    if (selectedAdminId) {
      params.set("inkhundla_id", selectedAdminId);
    }
    setIsMetricsLoading(true);
    api("GET", `/insights/metrics?${params}`)
      .then((res) => {
        if (active) {
          setMetricsState(res);
        }
      })
      .catch((err) => console.error("Failed to fetch metrics:", err))
      .finally(() => active && setIsMetricsLoading(false));
    return () => {
      active = false;
    };
  }, [currentID, selectedAdminId, dates, mapId, metrics]);

  useEffect(() => {
    setValues(validatedValues);
  }, [validatedValues]);

  const layers = useMemo(
    () =>
      mapData?.layers || [
        { key: DROUGHT_CLASS, label: "Drought class", monthVarying: true },
      ],
    [mapData],
  );
  const layerOptions = layers.map((l) => ({
    value: l.key,
    label: l.label,
  }));

  const isMonthVarying =
    layers.find((l) => l.key === activeLayer)?.monthVarying !== false;

  const fetchValues = useCallback(async (id) => {
    setIsMapLoading(true);
    try {
      const { validated_values: vv } = await api("GET", `/map/${id}`);
      return vv || [];
    } catch (err) {
      console.error(err);
      return [];
    } finally {
      setIsMapLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!currentID || currentID === mapId) {
      return;
    }
    fetchValues(currentID).then(setValues);
  }, [currentID, mapId, fetchValues]);

  useEffect(() => {
    if (compareID === NO_COMPARE) {
      setCompareValues([]);
      return;
    }
    fetchValues(compareID).then(setCompareValues);
  }, [compareID, fetchValues]);

  useEffect(() => {
    if (!isMonthVarying && compareID !== NO_COMPARE) {
      setCompareID(NO_COMPARE);
    }
  }, [isMonthVarying, compareID]);

  useEffect(() => {
    if (activeLayer === DROUGHT_CLASS) {
      setLayerPayload(null);
      setCompareLayerPayload(null);
      return;
    }
    let active = true;

    const fetchLayer = (id) =>
      fetchLayerPayload(
        activeLayer,
        isMonthVarying ? monthOf(dates, id) : null,
      );

    const wantsCompare = isMonthVarying && compareID !== NO_COMPARE;
    setIsMapLoading(true);
    Promise.all([
      fetchLayer(currentID),
      wantsCompare ? fetchLayer(compareID) : Promise.resolve(null),
    ])
      .then(([payload, comparePayload]) => {
        if (!active) {
          return;
        }
        setLayerPayload(payload);
        setCompareLayerPayload(comparePayload);
      })
      .finally(() => active && setIsMapLoading(false));

    return () => {
      active = false;
    };
  }, [activeLayer, currentID, compareID, dates, isMonthVarying]);

  const { printMode, registerSection, reportReady } = usePrintContext() ?? {};
  const [printLayers, setPrintLayers] = useState(null);

  useEffect(() => registerSection?.(PRINT_SECTION_KEY), [registerSection]);

  useEffect(() => {
    if (!printMode) {
      setPrintLayers(null);
      return;
    }
    let active = true;

    const yearMonth = monthOf(dates, currentID);
    Promise.all(
      layers.map(async (layer) => ({
        layer,
        payload:
          layer.key === DROUGHT_CLASS
            ? null
            : await fetchLayerPayload(
                layer.key,
                layer.monthVarying === false ? null : yearMonth,
              ),
      })),
    ).then((resolved) => {
      if (!active) {
        return;
      }
      setPrintLayers(resolved);
      setTimeout(() => {
        if (active) {
          reportReady?.(PRINT_SECTION_KEY);
        }
      }, 400);
    });

    return () => {
      active = false;
    };
  }, [printMode, reportReady, dates, currentID, layers]);

  const handleAdminSelect = useCallback(
    (adminId, adminName) => {
      if (!adminId || selectedAdminId === adminId) {
        setSelectedAdminId(null);
        setSelectedAdminName("");
        return;
      }
      setSelectedAdminId(adminId);
      setSelectedAdminName(adminName || `${adminLabel.one} #${adminId}`);
    },
    [selectedAdminId, adminLabel],
  );

  const clearAdminFilter = () => {
    setSelectedAdminId(null);
    setSelectedAdminName("");
  };

  // DIH-2 D-4: the metric cards are optional-module surfaces. rainfall /
  // temperature / active-stations are weather-derived; field reports are IKS.
  // A deployment with the module off (DIH_MODULES) hides those cards entirely,
  // and the metrics column collapses when none remain (map goes full width).
  const weatherOn = useModule("weather");
  const iksOn = useModule("iks");
  const showMetricsColumn = weatherOn || iksOn;

  const currentMetrics = metricsState || metrics || {};
  const rainfall = currentMetrics.rainfall || {};
  const temperature = currentMetrics.temperature || {};
  const activeStations = currentMetrics.activeStations || {};
  const fieldReports = currentMetrics.fieldReports || {};

  return (
    <section className="w-full">
      <div className="border border-neutral-200 bg-white">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 p-4 border-b border-neutral-200">
          <h2 className="text-lg font-semibold text-neutral-800">
            Drought Map
          </h2>
          <div className="overflow-x-auto">
            <TabButtons
              options={layerOptions}
              value={activeLayer}
              onChange={setActiveLayer}
            />
          </div>
        </div>

        <div className="flex flex-col lg:flex-row min-h-[580px]">
          {showMetricsColumn && (
            <div className="w-full lg:w-1/3 flex flex-col min-h-[580px] lg:border-r border-neutral-200 [&>div:last-child]:border-b-0">
              {selectedAdminId && (
                <div className="p-3 bg-blue-50 border-b border-neutral-200 flex items-center justify-between">
                  <span className="text-xs text-blue-700 font-medium flex items-center gap-1">
                    Viewing: <strong>{selectedAdminName}</strong>
                  </span>
                  <Button
                    type="link"
                    size="small"
                    icon={<CloseCircleOutlined />}
                    onClick={clearAdminFilter}
                    className="text-xs text-blue-600 hover:text-blue-800 p-0 h-auto"
                  >
                    Clear filter
                  </Button>
                </div>
              )}

              {isMetricsLoading ? (
                <>
                  {weatherOn && (
                    <>
                      <MetricSkeletonCard />
                      <MetricSkeletonCard />
                      <MetricSkeletonCard />
                    </>
                  )}
                  {iksOn && <MetricSkeletonCard />}
                </>
              ) : (
                <>
                  {weatherOn && (
                    <>
                      <MetricCard
                        label={
                          rainfall.label || "Precipitation vs 30-yr normal"
                        }
                        value={rainfall.value ?? "—"}
                        unit={
                          rainfall.value == null ? "" : rainfall.unit || "mm"
                        }
                        note={rainfall.note || ""}
                        history={rainfall.history || []}
                      />
                      <MetricCard
                        label={
                          temperature.label || "Temperature vs 30 yr Normal"
                        }
                        value={temperature.value ?? "—"}
                        unit={
                          temperature.value == null
                            ? ""
                            : temperature.unit || "°C"
                        }
                        note={temperature.note || ""}
                        history={temperature.history || []}
                      />
                      <MetricCard
                        label={activeStations.label || "Active stations"}
                        value={
                          activeStations.total
                            ? `${activeStations.online ?? 0}/${activeStations.total}`
                            : "—"
                        }
                        note={activeStations.note || ""}
                        percentage={
                          activeStations.total
                            ? (activeStations.onlinePct ?? 0)
                            : null
                        }
                      />
                    </>
                  )}
                  {iksOn && (
                    <MetricCard
                      label={fieldReports.label || "Field reports"}
                      value={fieldReports.count ?? 0}
                      note={fieldReports.note || ""}
                      accentValue={
                        fieldReports.verifiedPct != null
                          ? `${fieldReports.verifiedPct}%`
                          : null
                      }
                      accentLabel={
                        fieldReports.verifiedPct != null ? "verified" : null
                      }
                      percentage={fieldReports.verifiedPct}
                    />
                  )}
                </>
              )}
            </div>
          )}

          <div
            className={`w-full flex flex-col min-h-[580px] ${
              showMetricsColumn ? "lg:w-2/3" : "lg:w-full"
            }`}
          >
            <div className="flex flex-wrap items-center gap-4 p-4 border-b border-neutral-200">
              <Select
                value={currentID}
                onChange={setCurrentID}
                className="min-w-[160px] select-styled"
                prefix={<CalendarOutlined className="text-neutral-400" />}
                variant="outlined"
                options={dates.filter((d) => d.value !== compareID)}
              />
              {isMonthVarying && (
                <>
                  <span className="text-sm text-neutral-500">Compare to</span>
                  <Select
                    value={compareID}
                    onChange={setCompareID}
                    className="min-w-[160px] select-styled"
                    prefix={<CalendarOutlined className="text-neutral-400" />}
                    variant="outlined"
                    options={[
                      { value: NO_COMPARE, label: "No comparison" },
                      ...dates.filter((d) => d.value !== currentID),
                    ]}
                  />
                </>
              )}
            </div>

            <div className="flex-1 relative flex flex-col">
              {isMapLoading && (
                <div className="absolute inset-0 z-10 bg-white/75 flex flex-col items-center justify-center gap-3 backdrop-blur-xs">
                  <Skeleton.Node active style={{ width: 260, height: 180 }}>
                    <span className="text-xs text-neutral-400">
                      Loading map data...
                    </span>
                  </Skeleton.Node>
                </div>
              )}
              {activeLayer === DROUGHT_CLASS ? (
                <OverviewMap
                  validatedValues={values}
                  compareValues={compareValues}
                  onAdminSelect={handleAdminSelect}
                  selectedAdminId={selectedAdminId}
                />
              ) : (
                <LayerMap
                  layer={layerPayload}
                  compareLayer={compareLayerPayload}
                  onAdminSelect={handleAdminSelect}
                  selectedAdminId={selectedAdminId}
                />
              )}
            </div>
          </div>
        </div>
      </div>

      {printMode && printLayers && (
        <div className="overview-print-only" aria-hidden>
          {printLayers.map(({ layer, payload }) => (
            <div
              key={layer.key}
              className="overview-print-layer border border-neutral-200 bg-white"
            >
              <div className="flex items-center justify-between p-4 border-b border-neutral-200">
                <h2 className="text-lg font-semibold text-neutral-800">
                  Drought Map — {layer.label}
                </h2>
              </div>
              <div className="flex flex-col">
                {layer.key === DROUGHT_CLASS ? (
                  <OverviewMap validatedValues={values} />
                ) : (
                  <LayerMap layer={payload} />
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};

export default DroughtMapSection;
