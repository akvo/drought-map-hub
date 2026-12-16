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
  { label: "Pending", value: "pending" },
  { label: "Completed", value: "completed" },
];

const { RangePicker } = DatePicker;

const ReviewsPage = () => {
  const [reviews, setReviews] = useState([]);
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
      defaultSortOrder: "descend",
      sorter: (a, b) => new Date(a.due_date) - new Date(b.due_date),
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
      dataIndex: "progress_review",
      key: "progress_review",
      width: "26%",
    },
    {
      title: "STATUS",
      dataIndex: "is_completed",
      key: "is_completed",
      width: "12%",
      render: (_, { is_completed }) => (
        <Tag
          className="edm-reviews-status-tag"
          color={is_completed ? "#12b76a" : "#f39c12"}
        >
          {is_completed ? "Completed" : "Pending"}
        </Tag>
      ),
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
          onClick={() => {
            router.push(`/reviews/${record.id}`);
          }}
        >
          Review
        </Button>
      ),
    },
  ];

  const fetchData = useCallback(async () => {
    try {
      setLoading(true);
      const { data = [], total = 0 } = await api(
        "GET",
        `/reviewer/reviews?page=${page}`,
      );
      setTotalData(total);
      setReviews(data.map((d) => ({ key: d?.id, ...d })));
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // ponytail: status/date filtering is client-side over the fetched page. The
  // hub's /reviewer/reviews endpoint takes no status/start/end params and a
  // reviewer's list is small (pagination is off under PAGE_SIZE rows), so this
  // is complete in practice. Push the filters into the backend query when a
  // reviewer can accrue more than one page of reviews.
  const filteredReviews = useMemo(() => {
    return reviews.filter((r) => {
      if (statusFilter === "pending" && r.is_completed) return false;
      if (statusFilter === "completed" && !r.is_completed) return false;
      if (dateRange?.[0] && dayjs(r.due_date).isBefore(dateRange[0], "day")) {
        return false;
      }
      if (dateRange?.[1] && dayjs(r.due_date).isAfter(dateRange[1], "day")) {
        return false;
      }
      return true;
    });
  }, [reviews, statusFilter, dateRange]);

  return (
    <div className="w-full h-auto">
      <PageHeader
        title="My reviews"
        description="Review and validate the CDI drought maps assigned to you."
      />
      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 pb-8 sm:px-8 md:px-12 xl:px-20">
        <div
          aria-hidden
          className="absolute inset-x-0 -bottom-9 top-[72px] bg-brandTint"
        />
        <Can I="read" a="Review">
          <section className="relative z-10 mx-auto -mt-16 w-full max-w-[1280px] border border-cardBorder bg-white">
            <div className="border-b border-cardBorder px-4 py-4 sm:px-6">
              <h2 className="text-xl font-semibold leading-7 text-[#333333]">
                Reviews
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
              dataSource={filteredReviews}
              loading={loading}
              tableLayout="fixed"
              scroll={{ x: 900 }}
              onRow={(record) => ({
                onClick: () => router.push(`/reviews/${record.id}`),
              })}
              rowClassName="cursor-pointer"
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
                      onChange: (_page) => setPage(_page),
                    }
              }
            />
          </section>
        </Can>
        <div className="mx-auto w-full max-w-[1280px] py-6">
          <FeedbackSection />
        </div>
      </div>
    </div>
  );
};

export default ReviewsPage;
