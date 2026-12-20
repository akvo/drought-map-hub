"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, DatePicker, Table, Tag } from "antd";
import { CalendarOutlined } from "@ant-design/icons";
import { Can, FeedbackSection, PageHeader, TabButtons } from "@/components";
import { api } from "@/lib";
import { PAGE_SIZE } from "@/static/config";
import dayjs from "dayjs";
import advancedFormat from "dayjs/plugin/advancedFormat";

dayjs.extend(advancedFormat);

const STATUS_FILTERS = [
  { label: "All", value: "all" },
  { label: "Not yet started", value: "not_yet_started" },
  { label: "Pending", value: "pending" },
  { label: "Completed", value: "completed" },
];

// Publication.status -> display. Mirrors PUBLICATION_STATUS (1 in_review,
// 2 in_validation, 3 published); here framed from the validator's angle.
const PUBLICATION_STATUS_MAP = {
  1: { label: "Not yet started", color: "#667085" },
  2: { label: "Pending", color: "#f39c12" },
  3: { label: "Completed", color: "#12b76a" },
};

// Which display-status each filter tab matches (client-side; the hub
// /admin/publications endpoint does not filter server-side).
const STATUS_FILTER_MATCH = {
  not_yet_started: 1,
  pending: 2,
  completed: 3,
};

const { RangePicker } = DatePicker;

const ValidationsPage = () => {
  const [publications, setPublications] = useState([]);
  const [loading, setLoading] = useState(false);
  const [totalData, setTotalData] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("all");
  const [dateRange, setDateRange] = useState(null);
  const router = useRouter();

  const columns = [
    {
      title: "DEADLINE",
      dataIndex: "due_date",
      key: "due_date",
      width: "26%",
      sorter: (a, b) =>
        dayjs(a.due_date, "YYYY-MM-DD").unix() -
        dayjs(b.due_date, "YYYY-MM-DD").unix(),
      render: (value) =>
        value ? dayjs(value, "YYYY-MM-DD").format("DD/MM/YYYY") : "-",
    },
    {
      title: "MONTH",
      dataIndex: "year_month",
      key: "year_month",
      width: "26%",
      render: (value) =>
        value ? dayjs(value, "YYYY-MM").format("MMMM YYYY") : "-",
    },
    {
      title: "REVIEWS",
      dataIndex: "progress_reviews",
      key: "progress_reviews",
      width: "26%",
    },
    {
      title: "STATUS",
      dataIndex: "status",
      key: "status",
      width: "12%",
      render: (value) => {
        const statusInfo = PUBLICATION_STATUS_MAP[value] || {
          label: "Unknown",
          color: "#999",
        };
        return (
          <Tag className="edm-reviews-status-tag" color={statusInfo.color}>
            {statusInfo.label}
          </Tag>
        );
      },
    },
    {
      title: "ACTIONS",
      key: "actions",
      width: "10%",
      align: "right",
      render: (_, record) => (
        <Button
          type="link"
          className="edm-reviews-action"
          onClick={(e) => {
            // Row is clickable too; stop the bubble so Validate navigates once.
            e.stopPropagation();
            router.push(`/validations/${record.id}`);
          }}
        >
          Validate
        </Button>
      ),
    },
  ];

  const fetchData = useCallback(async () => {
    try {
      setLoading(true);
      const { data = [], total = 0 } = await api(
        "GET",
        `/admin/publications?page=${page}`,
      );
      setTotalData(total);
      setPublications(data.map((d) => ({ key: d?.id, ...d })));
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // ponytail: status/date filtering is client-side over the fetched page,
  // matching the reviews list — the hub /admin/publications endpoint takes no
  // status/date params. Move to backend query params if the list outgrows a
  // page.
  const filteredPublications = useMemo(() => {
    return publications.filter((p) => {
      if (
        statusFilter !== "all" &&
        p.status !== STATUS_FILTER_MATCH[statusFilter]
      ) {
        return false;
      }
      if (dateRange?.[0] && dayjs(p.due_date).isBefore(dateRange[0], "day")) {
        return false;
      }
      if (dateRange?.[1] && dayjs(p.due_date).isAfter(dateRange[1], "day")) {
        return false;
      }
      return true;
    });
  }, [publications, statusFilter, dateRange]);

  const headerDate = useMemo(() => {
    const first = publications?.[0];
    return first?.updated_at
      ? dayjs(first.updated_at).format("D MMMM YYYY")
      : null;
  }, [publications]);

  return (
    <div className="w-full h-auto">
      <PageHeader
        title="My validations"
        description="Manage the current cycle of drought validation submissions across all locations."
        date={headerDate}
      />

      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 pb-8 sm:px-8 md:px-12 xl:px-20">
        <div
          aria-hidden
          className="absolute inset-x-0 -bottom-9 top-[72px] bg-brandTint"
        />
        <Can I="read" a="Publication">
          <section className="relative z-10 mx-auto -mt-16 w-full max-w-[1504px] border border-cardBorder bg-white">
            <div className="border-b border-cardBorder px-4 py-4 sm:px-6">
              <h2 className="text-xl font-semibold leading-7 text-[#333333]">
                Validations queue
              </h2>
            </div>
            <div className="flex flex-col gap-4 border-b border-cardBorder p-4 lg:flex-row lg:items-center lg:justify-between">
              <TabButtons
                options={STATUS_FILTERS}
                value={statusFilter}
                onChange={(value) => {
                  setStatusFilter(value);
                  setPage(1);
                }}
              />
              <RangePicker
                className="edm-reviews-range-picker"
                format="D MMM YYYY"
                prefix={<CalendarOutlined style={{ marginRight: 8 }} />}
                suffixIcon={null}
                value={dateRange}
                onChange={(value) => {
                  setDateRange(value);
                  setPage(1);
                }}
              />
            </div>
            <Table
              className="edm-reviews-table"
              columns={columns}
              dataSource={filteredPublications}
              loading={loading}
              tableLayout="fixed"
              scroll={{ x: 900 }}
              rowClassName="cursor-pointer"
              onRow={(record) => ({
                onClick: () => router.push(`/validations/${record.id}`),
              })}
              pagination={
                totalData < PAGE_SIZE
                  ? false
                  : {
                      current: page,
                      pageSize: PAGE_SIZE,
                      total: totalData,
                      responsive: true,
                      align: "center",
                      position: ["bottomCenter"],
                      onChange: (_page) => {
                        setPage(_page);
                      },
                    }
              }
            />
          </section>
        </Can>
        <div className="mx-auto w-full max-w-[1504px] py-6">
          <FeedbackSection />
        </div>
      </div>
    </div>
  );
};

export default ValidationsPage;
