"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  useParams,
  usePathname,
  useRouter,
  useSearchParams,
} from "next/navigation";
import {
  Alert,
  Button,
  Checkbox,
  Input,
  Modal,
  Progress,
  Table,
  Tag,
  Tooltip,
  message,
} from "antd";
import { CalendarOutlined, SearchOutlined } from "@ant-design/icons";
import { Can, FeedbackSection, TabButtons } from "@/components";
import {
  ConfidenceBadge,
  DroughtScore,
  MetricCard,
  ReviewerAvatar,
} from "@/components/DS";
import { PublishModal, ReviewerPanelModal } from "@/components/Validation";
import { api } from "@/lib";
import { useAdminLabel } from "@/lib/useAdminLabel";
import { useModule } from "@/lib/useModule";
import { PAGE_SIZE, PUBLICATION_STATUS } from "@/static/config";
import dayjs from "dayjs";
import customParseFormat from "dayjs/plugin/customParseFormat";

dayjs.extend(customParseFormat);

// A publication reviewed by a single working group has every admin unit
// trivially "ready" off one institution's response, so the queue looks finished
// when nothing has been cross-checked. `meta.reviewers_required` below this is
// the single-group case. Inlined (not in hub config) — this is the only place
// it is used.
const MIN_TWGS_PER_PUBLICATION = 2;

/**
 * First message out of a DRF error body, whichever field it came from — a
 * mistyped bulletin URL surfaces its real reason rather than a generic failure.
 */
const firstError = (res) =>
  Object.values(res || {})
    .flat()
    .find((value) => typeof value === "string") ?? "Publish failed.";

const STATUS_FILTERS = [
  { label: "All", value: "all" },
  { label: "Ready", value: "ready" },
  { label: "Awaiting review", value: "awaiting" },
  { label: "Validated", value: "validated" },
];

/**
 * Mirrors backend AgreementFilter. Cross-cuts the status tabs rather than
 * extending them: the tabs are a partition whose counts must keep summing to
 * the total, and agreement is orthogonal to all three.
 */
const AGREEMENT = {
  undisputed: "undisputed",
  disagreement: "disagreement",
};

const MAX_AVATARS = 5;

// Ready/awaiting/validated use semantic status colours (amber/green), not the
// brand ramp, so they read the same whatever theme the operator picks.
const STATUS_CONFIG = {
  ready: { label: "Ready", bg: "#FFCD37" },
  awaiting: { label: "Awaiting", bg: "#F39C12" },
  validated: { label: "Validated", bg: "#12B76A" },
};

const StatusBadge = ({ status, total }) => {
  const config = STATUS_CONFIG[status] || {
    label: "Unknown",
    bg: "#999",
  };
  const suffix =
    status === "awaiting" && total
      ? ` ${total} review${total > 1 ? "s" : ""}`
      : "";
  return (
    <Tag
      className="edm-reviews-status-tag"
      style={{
        backgroundColor: config.bg,
        color: "#ffffff",
        border: "none",
      }}
    >
      {config.label}
      {suffix}
    </Tag>
  );
};

/**
 * "N users" + the overlapping avatar group. MAX_AVATARS is the number of
 * *slots*, not of reviewers: the last slot becomes "+N", so the group never
 * outgrows the column. The overflow avatar carries the names it stands for.
 */
const ReviewerAvatars = ({ reviewers = [] }) => {
  const overflow = reviewers.length > MAX_AVATARS;
  const shown = reviewers.slice(0, overflow ? MAX_AVATARS - 1 : MAX_AVATARS);
  const hidden = reviewers.slice(shown.length);
  return (
    <div className="flex items-center gap-3">
      <span className="shrink-0 text-sm leading-[21px] text-[#606060] whitespace-nowrap">
        {reviewers.length} user{reviewers.length !== 1 ? "s" : ""}
      </span>
      <div className="flex items-start shrink-0">
        {shown.map((r, index) => (
          <Tooltip key={r.id} title={r.name || r.label}>
            <span
              className="shrink-0"
              style={{
                marginRight: !overflow && index === shown.length - 1 ? 0 : -4,
              }}
            >
              <ReviewerAvatar label={r.label} reviewed={r.reviewed} />
            </span>
          </Tooltip>
        ))}
        {overflow && (
          <Tooltip title={hidden.map((r) => r.name || r.label).join(", ")}>
            <span className="shrink-0">
              <ReviewerAvatar label={`+${hidden.length}`} />
            </span>
          </Tooltip>
        )}
      </div>
    </div>
  );
};

/**
 * The D-classes the reviewers submitted. Hue and copy come from DroughtScore,
 * so these chips can never disagree with the map or the decision page.
 * Duplicates collapse to a count — bounded by the D-classes, and wrapping
 * covers the rest.
 */
const DClassSpread = ({ levels = [] }) => {
  const counts = levels.reduce(
    (acc, level) => acc.set(level, (acc.get(level) || 0) + 1),
    new Map(),
  );
  return (
    <div className="flex flex-wrap items-center gap-1">
      {[...counts.entries()]
        .sort((a, b) => Number(a[0]) - Number(b[0]))
        .map(([level, count]) => (
          <Tooltip
            key={level}
            title={`${count} reviewer${count > 1 ? "s" : ""}`}
          >
            <span className="inline-flex items-center gap-0.5">
              <DroughtScore level={level} size="sm" />
              {count > 1 && (
                <span className="text-xs text-[#606060]">&times;{count}</span>
              )}
            </span>
          </Tooltip>
        ))}
    </div>
  );
};

const SEARCH_DEBOUNCE_MS = 400;

const ValidationQueuePage = () => {
  const { id } = useParams();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const adminLabel = useAdminLabel();

  // Confidence is a weather-module surface, shown only when there is usable
  // confidence to show: the module is on AND the backend reports
  // `meta.confidence_enabled` (false when its score backend cannot run, e.g.
  // no component rasters yet). Otherwise the queue is progress-only and the
  // CONFIDENCE column is hidden rather than rendered full of dashes. Consensus
  // and agreement are NOT confidence-derived and are always shown.
  const weatherOn = useModule("weather");

  /**
   * Filters live in the URL, not local state: the decision page has to send the
   * admin back to the same tab, search and page.
   */
  const statusFilter = searchParams.get("status") || "all";
  const search = searchParams.get("search") || "";
  const agreement = searchParams.get("agreement") || "";
  const page = Number(searchParams.get("page")) || 1;
  const nonDisputedOnly = agreement === AGREEMENT.undisputed;

  const [loading, setLoading] = useState(false);
  const [bulkRunning, setBulkRunning] = useState(false);
  const [error, setError] = useState(null);
  const [publishOpen, setPublishOpen] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [summary, setSummary] = useState(null);
  const [queue, setQueue] = useState({ data: [], total: 0 });
  const [searchDraft, setSearchDraft] = useState(search);

  const meta = summary?.meta;
  const cards = summary?.data || [];
  const showConfidence = weatherOn && Boolean(meta?.confidence_enabled);

  const setQuery = useCallback(
    (patch) => {
      const next = new URLSearchParams(searchParams.toString());
      Object.entries(patch).forEach(([key, value]) => {
        if (value === null || value === "" || value === "all") {
          next.delete(key);
        } else {
          next.set(key, String(value));
        }
      });
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  const queryString = useMemo(() => {
    const params = new URLSearchParams({ page: String(page) });
    if (statusFilter !== "all") {
      params.set("status", statusFilter);
    }
    if (search) {
      params.set("search", search);
    }
    if (agreement) {
      params.set("agreement", agreement);
    }
    return params.toString();
  }, [agreement, page, search, statusFilter]);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [stats, administrations] = await Promise.all([
        api("GET", `/admin/validation/${id}/stats`),
        api("GET", `/admin/validation/${id}/administrations?${queryString}`),
      ]);
      setSummary(stats);
      setQueue({
        data: administrations?.data || [],
        total: administrations?.total || 0,
      });
    } catch (err) {
      console.error(err);
      setError("Could not load the validation queue.");
    } finally {
      setLoading(false);
    }
  }, [id, queryString]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Debounce typing into ?search=, while staying in sync when the URL changes
  // underneath us — the back button, or a return from the decision page.
  const searchRef = useRef(search);
  useEffect(() => {
    if (searchRef.current !== search) {
      searchRef.current = search;
      setSearchDraft(search);
    }
  }, [search]);

  useEffect(() => {
    if (searchDraft === search) {
      return undefined;
    }
    const timer = setTimeout(() => {
      searchRef.current = searchDraft;
      setQuery({ search: searchDraft, page: 1 });
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [search, searchDraft, setQuery]);

  const decisionQuery = useMemo(() => {
    const params = new URLSearchParams();
    if (statusFilter !== "all") {
      params.set("status", statusFilter);
    }
    if (search) {
      params.set("search", search);
    }
    // Carried too, or Previous/Next would walk the unfiltered queue and the
    // admin would land on rows the filter had just excluded.
    if (agreement) {
      params.set("agreement", agreement);
    }
    return params.toString();
  }, [agreement, search, statusFilter]);

  /**
   * The bulk action is scoped to the filter, never to a selection. The server
   * re-derives the set at write time and re-applies status=ready whatever we
   * send, so a stale count here can only ever write less than it promised.
   */
  const runBulkValidation = useCallback(() => {
    Modal.confirm({
      title: `Validate all non-disputed ${adminLabel.many}?`,
      content: (
        <span>
          <strong>{queue.total}</strong>{" "}
          {queue.total === 1
            ? `${adminLabel.one} has`
            : `${adminLabel.many} have`}{" "}
          the same D-class from every reviewer. Each will be validated at that
          class and recorded against your name.
        </span>
      ),
      okText: "Validate all",
      onOk: async () => {
        setBulkRunning(true);
        try {
          // api() resolves on 4xx, so a refusal arrives as a body — it must be
          // detected from the payload, not from a catch block.
          const res = await api("POST", `/admin/validation/${id}/bulk`, {
            search,
          });
          if (typeof res?.validated !== "number") {
            message.error("Bulk validation failed.");
            return;
          }
          message.success(res.message);
          fetchData();
        } finally {
          setBulkRunning(false);
        }
      },
    });
  }, [adminLabel, fetchData, id, queue.total, search]);

  const publishedDate = meta?.published_at
    ? dayjs(meta.published_at).format("D MMMM YYYY")
    : null;

  const columns = [
    {
      title: adminLabel.one.toUpperCase(),
      dataIndex: "label",
      key: "label",
      width: 160,
      fixed: "left",
      render: (value, record) => (
        <div>
          <div className="font-medium text-[#333333]">{value}</div>
          <div className="text-xs text-[#606060]">{record.group}</div>
        </div>
      ),
    },
    {
      title: "REVIEWS",
      key: "reviews",
      width: 80,
      render: (_, record) => (
        <span className="text-sm">
          {record.reviews_completed}/{record.reviews_total}
        </span>
      ),
    },
    {
      title: "REVIEWER MIX",
      key: "reviewer_mix",
      width: 180,
      render: (_, record) => <ReviewerAvatars reviewers={record.reviewers} />,
    },
    {
      title: "D-CLASS SPREAD",
      key: "dclass_spread",
      width: 210,
      render: (_, record) => <DClassSpread levels={record.dclass_spread} />,
    },
    // Confidence is weather-module only; absent (or a null band) renders no
    // column rather than a false "low".
    ...(showConfidence
      ? [
          {
            title: "CONFIDENCE",
            key: "confidence",
            width: 150,
            render: (_, record) => (
              <span className="flex items-center gap-2">
                {record.confidence > 0 && (
                  <span className="text-sm text-[#606060]">
                    {record.confidence}
                  </span>
                )}
                <ConfidenceBadge band={record.confidence_band} />
              </span>
            ),
          },
        ]
      : []),
    {
      title: (
        <Tooltip title="Agreement between reviewers, weighted by how far apart their D-classes are. 100% = unanimous.">
          <span>CONSENSUS</span>
        </Tooltip>
      ),
      key: "consensus",
      width: 140,
      render: (_, record) => (
        <div className="flex items-center gap-2">
          <Progress
            percent={record.consensus ?? 0}
            showInfo={false}
            size={["100%", 6]}
            strokeColor="var(--primary-color)"
            className="flex-1"
          />
          <span className="text-sm text-[#606060] whitespace-nowrap">
            {record.consensus === null ? "—" : `${record.consensus}%`}
          </span>
        </div>
      ),
    },
    {
      title: "STATUS",
      dataIndex: "status",
      key: "status",
      width: 120,
      render: (value, record) => (
        <div className="flex items-center gap-2">
          <StatusBadge status={value} total={record.awaiting_count} />
          {/* The final class the admin assigned — without this the outcome of
              a validated row is invisible until you open it. */}
          {record.validated_category !== null &&
            record.validated_category !== undefined && (
              <Tooltip title="Final validated D-class">
                <span>
                  <DroughtScore level={record.validated_category} size="sm" />
                </span>
              </Tooltip>
            )}
        </div>
      ),
    },
    {
      title: "ACTIONS",
      key: "actions",
      width: 90,
      align: "center",
      render: (_, record) => (
        <Button
          type="link"
          className="edm-reviews-action w-full"
          onClick={() => {
            // Carry status + search so the decision page can resolve
            // Previous/Next and send the admin back to the same tab. `page` is
            // deliberately NOT carried — it is derived server-side.
            router.push(
              `/validations/${id}/${record.administration_id}${
                decisionQuery ? `?${decisionQuery}` : ""
              }`,
            );
          }}
          disabled={record.reviews_completed === 0}
        >
          {record.status === "validated" ? "View" : "Validate"}
        </Button>
      ),
    },
  ];

  return (
    <div className="w-full h-auto">
      {/* Full-width header */}
      <div className="relative left-1/2 w-screen -translate-x-1/2 -mt-3 bg-white pb-24 pt-16">
        <div
          aria-hidden
          className="absolute inset-0 bg-dhi-pattern bg-cover bg-center bg-no-repeat opacity-30 pointer-events-none"
        />
        <div className="relative px-4 sm:px-8 md:px-12 xl:px-20">
          <div className="mx-auto w-full max-w-[1280px] flex flex-col gap-6">
            {publishedDate && (
              <div className="flex items-center gap-2">
                <span className="flex items-center gap-1.5 text-sm leading-[21px] text-[#606060]">
                  <CalendarOutlined />
                  Published:
                </span>
                <span className="rounded border border-cardBorder px-2 py-0.5 text-sm leading-[21px] text-[#333333]">
                  {publishedDate}
                </span>
              </div>
            )}
            <div className="flex w-full flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex flex-col gap-3">
                <h1 className="text-[34px] font-bold leading-10 text-[#333333]">
                  {meta?.year_month
                    ? `${dayjs(meta.year_month, "YYYY-MM").format("MMMM YYYY")} drought validation`
                    : "Drought validation"}
                </h1>
                <p className="text-base leading-6 text-[#606060]">
                  Sign off the final drought class for every {adminLabel.one},
                  then publish the validated map.
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <Tooltip
                  title={
                    meta && !meta.can_publish
                      ? `${meta.pending_validation} ${adminLabel.many} still need validation`
                      : ""
                  }
                >
                  <Button
                    type="primary"
                    disabled={!meta?.can_publish}
                    onClick={() => setPublishOpen(true)}
                  >
                    {publishedDate
                      ? "Update published map"
                      : "Publish validated map"}
                  </Button>
                </Tooltip>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 pb-8 sm:px-8 md:px-12 xl:px-20">
        <div
          aria-hidden
          className="absolute inset-x-0 -bottom-9 top-[72px] bg-brandTint"
        />

        <Can I="read" a="Publication">
          {/* Summary cards */}
          <div className="relative z-10 mx-auto -mt-16 grid w-full max-w-[1280px] grid-cols-1 gap-0 sm:grid-cols-2 lg:grid-cols-4">
            {cards.map((card) => (
              <MetricCard
                key={card.key}
                label={card.label}
                value={card.value}
                delta={card.delta || null}
                deltaSuffix={card.delta_suffix || ""}
                sublabel={card.meta}
                // Only the disagreement card drills through. The other three
                // mirror the status tabs, which are already one click away.
                active={
                  card.key === AGREEMENT.disagreement &&
                  agreement === AGREEMENT.disagreement
                }
                onClick={
                  card.key === AGREEMENT.disagreement
                    ? () =>
                        // Toggles. Applying a filter with no way back out of it
                        // strands the admin on a subset with nothing on screen
                        // admitting why.
                        setQuery({
                          agreement:
                            agreement === AGREEMENT.disagreement
                              ? null
                              : AGREEMENT.disagreement,
                          status: "all",
                          page: 1,
                        })
                    : null
                }
              />
            ))}
          </div>

          {/* A single working group makes every admin unit "ready" off one
              institution's response, so the queue looks finished when nothing
              has been cross-checked. Sits BELOW the cards: they carry `-mt-16`
              to overlap the hero. */}
          {meta && meta.reviewers_required < MIN_TWGS_PER_PUBLICATION && (
            <div className="relative z-10 mx-auto mt-6 w-full max-w-[1280px]">
              <Alert
                type="warning"
                showIcon
                message="This publication has only one working group reviewing it."
                description={`Every ${adminLabel.one} counts as fully reviewed after that one response, so no row can show consensus or be bulk-validated. Add reviewers from another working group to cross-check.`}
                action={
                  <Button size="small" onClick={() => setPanelOpen(true)}>
                    Reviewer panel
                  </Button>
                }
              />
            </div>
          )}

          {/* Validation queue */}
          <section className="relative z-10 mx-auto mt-6 w-full max-w-[1280px] border border-cardBorder bg-white">
            <div className="flex flex-col gap-4 border-b border-cardBorder px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
              <h2 className="text-xl font-semibold leading-7 text-[#333333]">
                Validation queue
              </h2>
              <div className="flex items-center gap-3">
                <Input
                  placeholder="Search"
                  prefix={<SearchOutlined className="text-[#a4a4a4]" />}
                  value={searchDraft}
                  onChange={(e) => setSearchDraft(e.target.value)}
                  className="w-48"
                  style={{ height: 40 }}
                  allowClear
                />
              </div>
            </div>
            <div className="flex flex-col gap-4 border-b border-cardBorder p-4 lg:flex-row lg:items-center lg:justify-between">
              <TabButtons
                options={STATUS_FILTERS}
                value={statusFilter}
                onChange={(value) =>
                  // Picking a tab clears the agreement filter: leaving it on
                  // would silently intersect two filters while only one of them
                  // looks active.
                  setQuery({ status: value, agreement: null, page: 1 })
                }
              />
              <div className="flex items-center gap-4">
                <Checkbox
                  checked={nonDisputedOnly}
                  onChange={(e) =>
                    // Sets the Ready tab too, so what the admin sees is exactly
                    // what "Validate all N" will write.
                    setQuery(
                      e.target.checked
                        ? {
                            agreement: AGREEMENT.undisputed,
                            status: "ready",
                            page: 1,
                          }
                        : { agreement: null, page: 1 },
                    )
                  }
                >
                  Non-disputed only
                </Checkbox>
                {nonDisputedOnly && (
                  <Button
                    type="primary"
                    disabled={!queue.total}
                    loading={bulkRunning}
                    onClick={runBulkValidation}
                  >
                    Validate all {queue.total} non-disputed
                  </Button>
                )}
              </div>
            </div>
            {error && (
              <Alert
                type="error"
                message={error}
                showIcon
                className="m-4"
                action={
                  <Button size="small" onClick={fetchData}>
                    Retry
                  </Button>
                }
              />
            )}
            <Table
              className="edm-reviews-table"
              columns={columns}
              dataSource={queue.data}
              rowKey="administration_id"
              loading={loading}
              tableLayout="fixed"
              scroll={{ x: showConfidence ? 1150 : 1000 }}
              pagination={{
                current: page,
                pageSize: PAGE_SIZE,
                total: queue.total,
                responsive: true,
                align: "center",
                position: ["bottomCenter"],
                hideOnSinglePage: true,
                showSizeChanger: false,
                onChange: (_page) => setQuery({ page: _page }),
              }}
            />
          </section>
        </Can>

        <div className="mx-auto w-full max-w-[1280px] py-6">
          <FeedbackSection />
        </div>
      </div>

      <ReviewerPanelModal
        open={panelOpen}
        publicationId={id}
        onClose={() => setPanelOpen(false)}
        // Adding a reviewer changes reviewers_required, which moves rows between
        // Ready and Awaiting — refetch so the queue is not stale.
        onChanged={fetchData}
      />

      <PublishModal
        open={publishOpen}
        yearMonth={meta?.year_month}
        currentNarrative={meta?.narrative}
        currentBulletinUrl={meta?.bulletin_url}
        published={!!publishedDate}
        onCancel={() => setPublishOpen(false)}
        onPublish={async ({ narrative, bulletinUrl }) => {
          // api() resolves on 4xx rather than rejecting, so a failed publish has
          // to be detected from the body — never from a catch block.
          const res = await api("PUT", `/admin/publication/${id}`, {
            status: PUBLICATION_STATUS.published,
            narrative,
            bulletin_url: bulletinUrl,
          });
          if (res?.status !== PUBLICATION_STATUS.published) {
            return firstError(res);
          }
          setPublishOpen(false);
          fetchData();
          return null;
        }}
      />
    </div>
  );
};

export default ValidationQueuePage;
