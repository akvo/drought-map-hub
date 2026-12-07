"use client";

import Link from "next/link";
import { Button, Input, Progress, Select, Table } from "antd";
import { TabButtons } from "@/components";
import { ConfidenceBadge, DroughtScore } from "@/components/DS";
import { PAGE_SIZE, REGION_OPTIONS, CONFIDENCE_REASON } from "@/static/config";
import { useAppContext } from "@/context/AppContextProvider";
import { useAdminLabel } from "@/lib/useAdminLabel";
import { QUEUE_FILTERS, buildQueueQuery } from "@/lib/query";

/**
 * Satellite − station deltas. SPI is the real difference the confidence score
 * is built on; LST is null because the satellite side publishes no temperature
 * in °C, and a null must read as absent, not as zero agreement. Weather-module
 * only (the column is rendered only when confidence is present).
 */
const StationSignals = ({ stations }) => {
  const signed = (n) =>
    n == null ? "—" : `${n > 0 ? "+" : ""}${n.toFixed(2)}`;
  return (
    <div className="flex flex-col gap-0.5 text-sm leading-5">
      <span className="flex gap-2">
        <span className="w-8 text-[#606060]">SPI</span>
        <span className="font-medium text-[#027A48]">
          {signed(stations?.spi)}
        </span>
      </span>
      <span
        className="flex gap-2"
        title={CONFIDENCE_REASON[stations?.lst_reason]}
      >
        <span className="w-8 text-[#606060]">LST</span>
        <span className="font-medium text-[#B54708]">
          {stations?.lst == null ? "—" : `${signed(stations.lst)} °C`}
        </span>
      </span>
    </div>
  );
};

const ReviewQueueTable = ({
  rows = [],
  total = 0,
  loading = false,
  state,
  isCompleted = false,
  showConfidence = false,
  reviewId,
  onChange,
  children,
}) => {
  const adminLabel = useAdminLabel();
  // Zone vocabulary comes from the backend via /config.js (context.zones);
  // absent on a generic instance, in which case the filter simply has no
  // preset options.
  const ctx = useAppContext();
  const zones = ctx?.zones || [];

  const confidenceColumns = [
    {
      title: "STATIONS VS SATELLITE",
      dataIndex: "stations_vs_satellite",
      key: "stations_vs_satellite",
      width: 200,
      render: (stations) => <StationSignals stations={stations} />,
    },
    {
      title: "CONFIDENCE",
      dataIndex: "confidence",
      key: "confidence",
      width: 150,
      render: (confidence) => (
        <span className="flex items-center gap-2">
          {confidence?.value > 0 && (
            <span className="text-sm text-[#606060]">{confidence.value}</span>
          )}
          <ConfidenceBadge
            band={confidence?.band}
            reason={confidence?.meta?.reason}
          />
        </span>
      ),
    },
  ];

  const columns = [
    {
      title: adminLabel.one.toUpperCase(),
      dataIndex: "name",
      key: "name",
      render: (name, { region }) => (
        <div className="flex flex-col">
          <span className="font-medium text-[#333333]">{name}</span>
          <span className="text-sm text-[#a4a4a4]">{region}</span>
        </div>
      ),
    },
    {
      title: "CDI SCORE",
      dataIndex: "cdi_class",
      key: "cdi_class",
      width: 140,
      render: (level) => <DroughtScore level={level} />,
    },
    // Confidence + stations-vs-satellite are weather-module only.
    ...(showConfidence ? confidenceColumns : []),
    {
      title: "REVIEWS",
      dataIndex: "reviews",
      key: "reviews",
      width: 180,
      render: ({ completed = 0, total: reviewers = 0 }) => (
        <div className="flex items-center gap-2">
          <Progress
            className="m-0"
            percent={reviewers ? (completed / reviewers) * 100 : 0}
            showInfo={false}
            size={["100%", 6]}
            strokeColor="var(--primary-color)"
            trailColor="#EAECF0"
          />
          <span className="shrink-0 text-sm text-[#606060]">
            {completed}/{reviewers}
          </span>
        </div>
      ),
    },
    {
      title: "ACTIONS",
      key: "actions",
      width: 100,
      render: (_, record) => {
        // Carry the active queue filters so the individual page's Prev/Next
        // walks the same filtered order the reviewer sees.
        const qs = buildQueueQuery(state);
        return (
          <Link
            href={`/reviews/${reviewId}/${record?.administration_id}${
              qs ? `?${qs}` : ""
            }`}
            className="flex items-center justify-center w-full h-full"
          >
            <Button type="link" className="edm-reviews-action">
              {isCompleted ? "View" : "Review"}
            </Button>
          </Link>
        );
      },
    },
    {
      title: "D-CLASS",
      dataIndex: "my_suggestion",
      key: "my_suggestion",
      width: 100,
      align: "right",
      onCell: () => ({ style: { backgroundColor: "var(--primary-tint)" } }),
      // The reviewer's own class — what they approved or suggested. NOT
      // assigned_score, which stays empty until a validator signs the month off.
      render: (mine, { cdi_class }) => {
        if (!mine?.reviewed) {
          return (
            <span
              title={`You have not reviewed this ${adminLabel.one}`}
              className="text-[#a4a4a4]"
            >
              &mdash;
            </span>
          );
        }
        const suggested = mine.category !== cdi_class;
        return (
          <span
            className="inline-flex items-center gap-1"
            title={
              suggested
                ? `You suggested a different class${mine.comment ? `: ${mine.comment}` : ""}`
                : "You approved the computed class"
            }
          >
            <DroughtScore level={mine.category} />
          </span>
        );
      },
    },
  ];

  return (
    <section className="w-full border border-cardBorder bg-white">
      <div className="flex flex-col gap-4 border-b border-cardBorder p-4 sm:flex-row sm:items-center sm:justify-between">
        <h2 className="text-xl font-semibold leading-7 text-[#333333]">
          Review queue
        </h2>
        <Input.Search
          allowClear
          className="w-full sm:max-w-[320px]"
          placeholder="Search"
          defaultValue={state.search}
          onSearch={(search) => onChange({ search, page: 1 })}
        />
      </div>

      {children}

      <div className="flex flex-col gap-4 border-b border-cardBorder p-4 xl:flex-row xl:items-center xl:justify-between">
        <TabButtons
          options={
            showConfidence
              ? QUEUE_FILTERS
              : QUEUE_FILTERS.filter(
                  (f) => f.value === "all" || f.value === "reviewed",
                )
          }
          value={state.filter}
          onChange={(filter) => onChange({ filter, page: 1 })}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Select
            className="min-w-[180px]"
            placeholder="All zones"
            allowClear
            options={zones}
            value={state.zone || undefined}
            onChange={(zone) => onChange({ zone: zone || "", page: 1 })}
          />
          <Select
            className="min-w-[180px]"
            placeholder="All regions"
            allowClear
            options={REGION_OPTIONS}
            value={state.region || undefined}
            onChange={(region) => onChange({ region: region || "", page: 1 })}
          />
        </div>
      </div>

      <Table
        className="edm-reviews-table"
        rowKey="administration_id"
        columns={columns}
        dataSource={rows}
        loading={loading}
        tableLayout="fixed"
        scroll={{ x: showConfidence ? 1100 : 760 }}
        pagination={
          total <= PAGE_SIZE
            ? false
            : {
                current: state.page,
                pageSize: PAGE_SIZE,
                total,
                align: "center",
                position: ["bottomCenter"],
                showSizeChanger: false,
                onChange: (page) => onChange({ page }),
              }
        }
      />
    </section>
  );
};

export default ReviewQueueTable;
