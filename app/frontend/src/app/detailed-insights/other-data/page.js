"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib";
import { useModule } from "@/lib/useModule";
import { useAdminLabel } from "@/lib/useAdminLabel";
import { useAppContext } from "@/context/AppContextProvider";
import { useInsights } from "@/context/InsightsContextProvider";
import ExplorerPlaceholder from "@/components/Insights/ExplorerPlaceholder";
import TabLoader from "@/components/Insights/TabLoader";

// Which client datasets exist is operator config, not a fixed hub list — the
// keys live in country.json -> datasets (DIH-4), delivered on
// `appConfig.datasets`. The backend exposes no "list keys" endpoint (each key
// is a free-form slug), so the client drives enumeration from config and then
// reads each key over the public dataset API. Until DIH-4 lands this is empty
// and the tab shows a themed "nothing configured" state.
//
// ponytail: accepts either ["key", ...] or [{key, label}, ...]; drop the
// string form once DIH-4 settles the shape.
const readDatasetDefs = (appConfig) => {
  const raw = appConfig?.datasets;
  if (!Array.isArray(raw)) {
    return [];
  }
  return raw
    .map((d) => (typeof d === "string" ? { key: d } : d))
    .filter((d) => d && d.key);
};

// Build a period -> value series for ONE admin unit. There is no per-admin
// series endpoint, so fetch each period's payload and pick this admin's row.
// A handful of months per key, so the parallel fan-out is fine here.
const loadDataset = async (def, administrationId) => {
  const periodsRes = await api("GET", `/datasets/${def.key}/periods`);
  const periods = periodsRes?.periods ?? [];
  const payloads = await Promise.all(
    periods.map((p) => api("GET", `/datasets/${def.key}?period=${p}`)),
  );
  let unit = null;
  let label = def.label || def.key;
  const rows = payloads.map((payload, i) => {
    if (payload?.meta?.unit) {
      unit = payload.meta.unit;
    }
    if (!def.label && payload?.meta?.label) {
      label = payload.meta.label;
    }
    const match = (payload?.data ?? []).find(
      (row) => row.administration_id === administrationId,
    );
    // null = reported missing; undefined = this admin not in the payload. Both
    // render as "No data" — never 0, which is a real reading.
    const value = match ? match.value : null;
    return { period: periods[i], value };
  });
  return { key: def.key, label, unit, rows };
};

const formatValue = (value, unit) => {
  if (value === null || value === undefined) {
    return "No data";
  }
  return unit ? `${value} ${unit}` : `${value}`;
};

const OtherDataPage = () => {
  const datasetsOn = useModule("datasets");
  const adminLabel = useAdminLabel();
  const ctx = useAppContext();
  const { administrationId, selectedAdministration } = useInsights();

  const [datasets, setDatasets] = useState([]);
  const [loading, setLoading] = useState(false);

  const defs = readDatasetDefs(ctx?.appConfig);
  const defsKey = defs.map((d) => d.key).join(",");

  const load = useCallback(async () => {
    if (!administrationId || defs.length === 0) {
      setDatasets([]);
      return;
    }
    setLoading(true);
    try {
      const results = await Promise.all(
        defs.map((def) => loadDataset(def, administrationId)),
      );
      setDatasets(results);
    } catch (err) {
      console.error("Failed to load client datasets:", err);
      setDatasets([]);
    } finally {
      setLoading(false);
    }
    // defsKey captures the config list; administrationId the selected unit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [administrationId, defsKey]);

  useEffect(() => {
    load();
  }, [load]);

  // Direct URL hit while the module is off: the tab is already hidden in the
  // shell, but gate the page too so it never renders unconfigured data.
  if (!datasetsOn) {
    return (
      <ExplorerPlaceholder message="Other data is not available on this deployment." />
    );
  }

  if (defs.length === 0) {
    return (
      <ExplorerPlaceholder message="No additional datasets are configured for this deployment." />
    );
  }

  if (loading) {
    return <TabLoader tip="Loading datasets..." />;
  }

  return (
    <div className="border-l border-r border-b border-cardBorder bg-white p-4 sm:p-6">
      <h2 className="mb-4 text-2xl font-bold leading-[30px] text-neutral-800">
        {selectedAdministration
          ? `${selectedAdministration} ${adminLabel.one}`
          : adminLabel.one}
      </h2>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {datasets.map((ds) => (
          <section
            key={ds.key}
            className="flex flex-col border border-cardBorder bg-white"
          >
            <header className="flex items-baseline justify-between border-b border-cardBorder bg-primary-tint px-4 py-3">
              <h3 className="mb-0 text-base font-bold text-neutral-800">
                {ds.label}
              </h3>
              {ds.unit ? (
                <span className="text-sm text-neutral-500">{ds.unit}</span>
              ) : null}
            </header>
            {ds.rows.length === 0 ? (
              <p className="mb-0 px-4 py-6 text-center text-sm text-neutral-500">
                No data for this {adminLabel.one.toLowerCase()}.
              </p>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-neutral-500">
                    <th className="px-4 py-2 font-medium">Period</th>
                    <th className="px-4 py-2 text-right font-medium">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {ds.rows.map((row) => (
                    <tr key={row.period} className="border-t border-cardBorder">
                      <td className="px-4 py-2 text-neutral-800">
                        {row.period}
                      </td>
                      <td className="px-4 py-2 text-right text-neutral-800">
                        {formatValue(row.value, ds.unit)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        ))}
      </div>
    </div>
  );
};

export default OtherDataPage;
