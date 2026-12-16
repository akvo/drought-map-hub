"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Dropdown, Select, Space, Table, Tag } from "antd";
import { FileOutlined, MoreOutlined } from "@ant-design/icons";
import { Can, FeedbackSection, PageHeader } from "@/components";
import {
  MAP_CATEGORY_OPTIONS,
  PAGE_SIZE,
  PUBLICATION_STATUS,
  PUBLICATION_STATUS_OPTIONS,
} from "@/static/config";
import { api } from "@/lib";
import { useModule } from "@/lib/useModule";
import dayjs from "dayjs";
import advancedFormat from "dayjs/plugin/advancedFormat";

dayjs.extend(advancedFormat);

const PublicationsPage = () => {
  const [rasters, setRasters] = useState([]);
  const [loading, setLoading] = useState(true);
  const [preload, setPreload] = useState(true);
  const [totalData, setTotalData] = useState(0);
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState(MAP_CATEGORY_OPTIONS[0].value);
  const [status, setStatus] = useState(null);
  const router = useRouter();
  const geonodeOn = useModule("geonode");

  const columns = [
    {
      title: "CREATED AT",
      dataIndex: "created",
      key: "created",
      width: "16%",
      render: (_, { created }) =>
        created ? dayjs(created).format("DD/MM/YY") : "-",
    },
    {
      title: "RASTER",
      dataIndex: "title",
      key: "title",
      width: "38%",
      render: (_, { title }) => (
        <div className="flex gap-3 items-center">
          <div
            className="bg-[#eceff8] rounded-full w-10 h-10 flex items-center justify-center shrink-0"
            style={{ color: "var(--primary-color)" }}
          >
            <FileOutlined style={{ fontSize: 18 }} />
          </div>
          <span className="text-sm font-medium text-[#333] break-all">
            {title || "-"}
          </span>
        </div>
      ),
    },
    {
      title: "PUBLICATION DATE",
      dataIndex: "year_month",
      key: "year_month",
      width: "18%",
      defaultSortOrder: "descend",
      sorter: (a, b) => new Date(a.year_month) - new Date(b.year_month),
      render: (_, { year_month }) =>
        year_month ? dayjs(year_month).format("MMMM YYYY") : "-",
    },
    {
      title: "STATUS",
      dataIndex: "status",
      key: "status",
      width: "12%",
      render: (_, { status }) => {
        const found = PUBLICATION_STATUS_OPTIONS.find(
          (s) => s?.value === status,
        );
        return (
          <Tag className="edm-reviews-status-tag" color={found?.color}>
            {found?.label || "Not yet started"}
          </Tag>
        );
      },
    },
    {
      title: "ACTIONS",
      key: "actions",
      width: "12%",
      align: "right",
      render: (_, { pk, publication_id, detail_url, status }) => {
        const routeURL = publication_id
          ? status === PUBLICATION_STATUS.in_validation
            ? `/publications/${publication_id}/validation`
            : `/publications/${publication_id}`
          : `/publications/create?raster_id=${pk}`;
        const items = [
          {
            key: "primary",
            label: publication_id ? "View" : "Start new Publication",
            onClick: () => router.push(routeURL),
          },
          ...(geonodeOn && detail_url
            ? [
                {
                  key: "geonode",
                  label: "Open in Geonode",
                  onClick: () => window.open(detail_url, "_blank"),
                },
              ]
            : []),
        ];
        return (
          <Dropdown
            menu={{ items }}
            trigger={["click"]}
            placement="bottomRight"
          >
            <Button
              type="text"
              icon={<MoreOutlined />}
              className="edm-reviews-action"
              onClick={(e) => e.stopPropagation()}
              aria-label="Publication actions"
            />
          </Dropdown>
        );
      },
    },
  ];

  const onChangeStatus = (value) => {
    setPage(1);
    setStatus(value);
    setPreload(true);
  };

  const fetchData = useCallback(async () => {
    try {
      if (preload) {
        setPreload(false);
        const base = `/admin/rasters?page=${page}&category=${category}`;
        const apiURL = status ? `${base}&status=${status}` : base;
        const { data, total } = await api("GET", apiURL);
        if (total !== undefined) {
          setTotalData(total);
        }
        if (data) {
          setRasters(data.map((d) => ({ key: d?.pk, ...d })));
        }
        setLoading(false);
      }
    } catch (err) {
      console.error(err);
      setLoading(false);
      setPreload(false);
    }
  }, [preload, page, status, category]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const headerDate = useMemo(() => {
    const first = rasters?.[0];
    return first?.created ? dayjs(first.created).format("D MMMM YYYY") : null;
  }, [rasters]);

  return (
    <div className="w-full h-auto">
      <PageHeader
        title="CDI publication"
        description="Manage and track CDI map publications."
        date={headerDate}
      />

      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 pb-8 sm:px-8 md:px-12 xl:px-20">
        <div
          aria-hidden
          className="absolute inset-x-0 -bottom-9 top-[72px] bg-brandTint"
        />
        <Can I="read" a="Publication">
          <section className="relative z-10 mx-auto -mt-16 w-full max-w-[1280px] border border-cardBorder bg-white">
            <div className="flex flex-col gap-4 border-b border-cardBorder p-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
              <h2 className="text-xl font-semibold leading-7 text-[#333333]">
                Publications
              </h2>
              <Space wrap>
                <Select
                  options={MAP_CATEGORY_OPTIONS}
                  className="w-48"
                  placeholder="Filter by Category"
                  onChange={(value) => {
                    setPage(1);
                    setCategory(value || MAP_CATEGORY_OPTIONS[0].value);
                    setPreload(true);
                  }}
                  value={category}
                  allowClear
                />
                <Select
                  onChange={onChangeStatus}
                  options={PUBLICATION_STATUS_OPTIONS}
                  className="w-48"
                  placeholder="Filter by Status"
                  allowClear
                />
              </Space>
            </div>
            <Table
              className="edm-reviews-table"
              columns={columns}
              dataSource={rasters}
              loading={loading}
              tableLayout="fixed"
              scroll={{ x: 900 }}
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
                      onChange: (_page) => {
                        setPage(_page);
                        setPreload(true);
                      },
                    }
              }
              rowKey="pk"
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

export default PublicationsPage;
