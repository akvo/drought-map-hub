"use client";

import React from "react";
import { useRouter, usePathname } from "next/navigation";
import { Select } from "antd";
import { InfoCircleOutlined } from "@ant-design/icons";
import FeedbackSection from "@/components/FeedbackSection";
import PageHeader from "@/components/PageHeader";
import { useInsights } from "@/context/InsightsContextProvider";
import { useModule } from "@/lib/useModule";
import { useAdminLabel } from "@/lib/useAdminLabel";

// Each tab is its own child segment of /detailed-insights, rendered into the
// shared shell below.
//
// `module` gates a tab on the optional-module flags (DIH-2/3): a disabled
// module's tab is simply not rendered, and its subroute is 404'd by the
// backend anyway. CDI Explorer is core (always on).
//
// `signedIn: true` (Risk Level) hides the tab from anonymous visitors; the
// subroute is also gated in middleware.js, because hiding a tab without gating
// its URL leaves the page reachable by typing it.
const tabOptions = [
  { label: "CDI Explorer", value: "cdi", href: "/detailed-insights" },
  {
    label: "Weather Stations Explorer",
    value: "weather",
    href: "/detailed-insights/weather",
    module: "weather",
  },
  {
    label: "IKS Explorer",
    value: "iks",
    href: "/detailed-insights/iks",
    module: "iks",
  },
  {
    label: "Other data",
    value: "other-data",
    href: "/detailed-insights/other-data",
    module: "datasets",
  },
  {
    label: "Risk Level",
    value: "risk-level",
    href: "/detailed-insights/risk-level",
    module: "risk_level",
    signedIn: true,
  },
];

const InsightsShell = ({ children, isSignedIn = false }) => {
  const router = useRouter();
  const pathname = usePathname();
  const adminLabel = useAdminLabel();
  const { administrationId, setAdministrationId, administrations } =
    useInsights();

  // Hooks can't run in a filter callback, so resolve every gated module up
  // front and look the flag up per tab below.
  const moduleOn = {
    weather: useModule("weather"),
    iks: useModule("iks"),
    datasets: useModule("datasets"),
    risk_level: useModule("risk_level"),
  };

  const visibleTabs = tabOptions.filter(
    (tab) =>
      (!tab.module || moduleOn[tab.module]) && (!tab.signedIn || isSignedIn),
  );

  // Active tab is the segment after /detailed-insights; the bare index route
  // is the CDI tab, so it falls back to "cdi".
  const activeTab = pathname.split("/")[2] || "cdi";

  return (
    <div className="w-full">
      {/* Header band — full-bleed so PageHeader's pattern spans the viewport
          like the national overview hero. The padding replaces what the
          container would have given it: PageHeader cancels it again with its
          own negative margins, so the section lands at exactly 100vw. */}
      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 sm:px-8 md:px-12 xl:px-16">
        <PageHeader
          title="Detailed insights"
          description="Explore drought conditions and supporting data by area."
          actions={
            <a
              href="/methodology"
              className="inline-flex items-center justify-center px-6 py-3 border border-cardBorder bg-white text-sm font-normal text-primary hover:bg-neutral-50 hover:text-primary-dark transition-colors"
            >
              Methodology
            </a>
          }
        />
      </div>

      {/* Main band — full-bleed solid tint, same as the national overview
          (page.js). pt-8 is load-bearing: without it the card's negative
          margin collapses through and drags the band up with it. */}
      <div className="relative left-1/2 w-screen -translate-x-1/2 bg-brandTint pt-8 pb-16">
        <div className="mx-auto w-full max-w-[1280px]">
          {/* Shared Explore insights container card. -mt-20 clears pt-8 and
              still overlaps the header by the same 48px as before. */}
          <div className="relative z-10 bg-white border border-cardBorder border-b-0 -mt-20">
            {/* Card Header (Explore insights title + admin-unit select) */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between px-4 py-4 border-b border-cardBorder gap-4 bg-white">
              <h3 className="text-[20px] font-bold text-neutral-800 leading-[30px] mb-0">
                Explore insights
              </h3>
              <div className="flex items-center gap-3">
                <Select
                  showSearch
                  allowClear
                  // Selects the id straight off; the name follows from it.
                  value={administrationId}
                  // allowClear hands back undefined — normalise so "nothing
                  // selected" is always null, as the empty-state gate expects.
                  onChange={(id) => setAdministrationId(id ?? null)}
                  className="w-48"
                  placeholder={`Select ${adminLabel.one.toLowerCase()}`}
                  optionFilterProp="label"
                  options={administrations
                    .map((a) => ({ value: a.id, label: a.name }))
                    .sort((a, b) => a.label.localeCompare(b.label))}
                />
              </div>
            </div>

            {/* Tab row inside container */}
            <div className="flex items-center gap-6 px-4 bg-white border-b border-cardBorder overflow-x-auto">
              {visibleTabs.map((opt) => {
                const active = opt.value === activeTab;
                return (
                  <button
                    key={opt.value}
                    onClick={() => router.push(opt.href)}
                    className={`py-3.5 text-sm font-bold relative transition-colors focus:outline-none -mb-px whitespace-nowrap ${
                      active
                        ? "text-primary border-b-2 border-primary"
                        : "text-neutral-400 hover:text-neutral-600"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Active tab page or empty state renders here outside the main
              header box. */}
          {administrationId ? (
            <div className="w-full">{children}</div>
          ) : (
            <div className="bg-white border border-cardBorder overflow-hidden">
              <div className="flex min-h-[480px] w-full flex-col items-center justify-center gap-4 bg-white px-4 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-lg border border-cardBorder bg-white">
                  <InfoCircleOutlined className="text-xl text-primary" />
                </div>
                <div className="flex flex-col gap-1">
                  <h3 className="mb-0 text-2xl font-bold text-neutral-800">
                    {`Select ${adminLabel.one.toLowerCase()}`}
                  </h3>
                  <p className="mb-0 text-base text-neutral-500">
                    {`Select ${adminLabel.one.toLowerCase()} to see detailed insights`}
                  </p>
                </div>
              </div>
            </div>
          )}
          <div className="mt-6 [&>div]:mt-0">
            <FeedbackSection />
          </div>
        </div>
      </div>
    </div>
  );
};

export default InsightsShell;
