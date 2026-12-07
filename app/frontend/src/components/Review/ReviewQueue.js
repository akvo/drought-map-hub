"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import { Alert, Button, message } from "antd";
import dayjs from "dayjs";
import customParseFormat from "dayjs/plugin/customParseFormat";
import {
  FeedbackSection,
  PageHeader,
  ReviewAdmModal,
  SubmitReviewButton,
  TabButtons,
} from "@/components";
import { MetricCard } from "@/components/DS";
import { api } from "@/lib";
import { REVIEW_MAP_MODE } from "@/static/config";
import { useModule } from "@/lib/useModule";
import { useAdminLabel } from "@/lib/useAdminLabel";
import { useAppDispatch } from "@/context/AppContextProvider";
import AssessmentSummary from "./AssessmentSummary";
import BulkAcceptBanner from "./BulkAcceptBanner";
import BulkAcceptModal from "./BulkAcceptModal";
import ReviewQueueTable from "./ReviewQueueTable";
import { buildQueueQuery, mergeAcceptedRows } from "@/lib/query";

dayjs.extend(customParseFormat);

const ReviewerMap = dynamic(() => import("@/components/Map/ReviewerMap"), {
  ssr: false,
});

/**
 * "This month review queue".
 *
 * The server renders the first paint; this container owns the filters, mirrors
 * them into the URL, and re-fetches the table from the same query string. The
 * review + stats arrive as props and refresh via router.refresh (the hub's
 * existing single-review submit flow), so the metrics never hold stale state.
 *
 * Weather gating: confidence is treated as present only when the weather module
 * is on AND the backend reports confidence_enabled. When it is absent the queue
 * is progress-only — no confidence column, no stations-vs-satellite column, no
 * bulk-accept, no high-confidence metric, no map confidence toggle.
 */
const ReviewQueue = ({
  review,
  publicationId,
  stats,
  rows: initialRows,
  total: initialTotal,
  mapData = [],
  state: initialState,
}) => {
  const weatherOn = useModule("weather");
  const adminLabel = useAdminLabel();

  const meta = stats?.meta || {};
  const summary = stats?.summary || {};
  // Defensive: a row may carry confidence: null even when the flag is set.
  const showConfidence = Boolean(weatherOn && meta?.confidence_enabled);

  const [rows, setRows] = useState(initialRows);
  const [total, setTotal] = useState(initialTotal);
  const [filterState, setFilterState] = useState(initialState);
  const [mapMode, setMapMode] = useState(REVIEW_MAP_MODE[1].value);
  const [loading, setLoading] = useState(false);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkLoading, setBulkLoading] = useState(false);
  const [error, setError] = useState(null);

  const router = useRouter();
  const pathname = usePathname();
  const appDispatch = useAppDispatch();

  const isCompleted = review?.is_completed;
  const [reviewed = 0, totalAdm = 0] = (review?.progress_review || "0/0")
    .split("/")
    .map(Number);
  const remaining = totalAdm - reviewed;

  // The server already fetched this key; only re-fetch once it changes.
  const fetchedKey = useRef(buildQueueQuery(initialState, { withPage: true }));
  const filterRef = useRef(filterState);
  filterRef.current = filterState;

  const fetchQueue = useCallback(
    async (next) => {
      const query = buildQueueQuery(next, { withPage: true });
      try {
        setLoading(true);
        setError(null);
        const table = await api(
          "GET",
          `/reviewer/${publicationId}/administrations?${query}`,
        );
        setRows(table?.data || []);
        setTotal(table?.total || 0);
        fetchedKey.current = query;
      } catch (err) {
        console.error(err);
        setError("Could not load the review queue. Please try again.");
      } finally {
        setLoading(false);
      }
    },
    [publicationId],
  );

  // Filter changes (incl. page) re-fetch the table.
  useEffect(() => {
    const query = buildQueueQuery(filterState, { withPage: true });
    if (query === fetchedKey.current) {
      return;
    }
    fetchQueue(filterState);
  }, [filterState, fetchQueue]);

  // An external write (single-review submit via the modal, or Submit Review)
  // calls router.refresh, which re-renders this server tree with a fresh
  // `review`; mirror that into the table so its review/suggestion columns stay
  // in step with the metrics.
  const reviewSignal = `${review?.updated_at || ""}|${
    review?.suggestion_values?.length || 0
  }|${review?.is_completed ? 1 : 0}`;
  const firstSignal = useRef(true);
  useEffect(() => {
    if (firstSignal.current) {
      firstSignal.current = false;
      return;
    }
    fetchQueue(filterRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reviewSignal]);

  const onChange = (patch) => {
    const next = { ...filterState, ...patch };
    setFilterState(next);
    const url = buildQueueQuery(next, { withPage: true });
    router.replace(url ? `${pathname}?${url}` : pathname, { scroll: false });
  };

  /** One PUT for every high-confidence row the dialog listed. */
  const onBulkAccept = async (highRows = []) => {
    if (!highRows.length) {
      return;
    }
    try {
      setBulkLoading(true);
      const base = review?.suggestion_values || [];
      const suggestion_values = mergeAcceptedRows(base, highRows);
      await api("PUT", `/reviewer/review/${review.id}`, { suggestion_values });
      setBulkOpen(false);
      await fetchQueue(filterRef.current);
      router.refresh();
      message.success(
        `Accepted ${highRows.length} high-confidence ${adminLabel.many}`,
      );
    } catch (err) {
      console.error(err);
      message.error("Bulk accept failed, please try again.");
    } finally {
      setBulkLoading(false);
    }
  };

  const onOpen = (row) => {
    appDispatch({ type: "SET_ACTIVE_ADM", payload: row });
  };

  return (
    <div className="w-full h-auto">
      <PageHeader
        title="This month review queue"
        description={`${adminLabel.one} CDI review for ${dayjs(
          review?.publication?.year_month,
          "YYYY-MM",
        ).format("MMMM YYYY")} — deadline ${dayjs(
          review?.publication?.due_date,
          "DD-MM-YYYY",
        ).format("D MMMM YYYY")}.`}
        date={dayjs(review?.updated_at || review?.created_at).format(
          "D MMMM YYYY",
        )}
        actions={
          !isCompleted && remaining === 0 ? (
            <SubmitReviewButton review={review} />
          ) : null
        }
      />

      <div className="relative left-1/2 w-screen -translate-x-1/2 px-4 pb-8 sm:px-8 md:px-12 xl:px-20">
        <div
          aria-hidden
          className="absolute inset-x-0 -bottom-9 top-[72px] bg-brandTint"
        />
        <div className="relative z-10 mx-auto -mt-16 flex w-full max-w-[1280px] flex-col gap-6">
          <div className="flex flex-col gap-0 sm:flex-row">
            <MetricCard
              label="Pending review"
              value={remaining}
              sublabel={`${remaining} of ${totalAdm} ${adminLabel.many} awaiting your review`}
            />
            {showConfidence && (
              <MetricCard
                label="High confidence"
                value={summary?.high_confidence?.value ?? 0}
                delta={summary?.high_confidence?.delta}
                sublabel={`${summary?.high_confidence?.label} *`}
              />
            )}
            <MetricCard
              label={`${adminLabel.many} reviewed`}
              value={summary?.tinkhundla_reviewed?.value ?? 0}
              delta={summary?.tinkhundla_reviewed?.delta}
              deltaSuffix="%"
              sublabel={`Complete / ${
                summary?.tinkhundla_reviewed?.value ?? 0
              } of ${summary?.tinkhundla_reviewed?.total ?? 0} ${adminLabel.many}`}
            />
          </div>

          {error && (
            <Alert
              type="error"
              message={error}
              action={
                <Button size="small" onClick={() => fetchQueue(filterState)}>
                  Retry
                </Button>
              }
            />
          )}

          <ReviewQueueTable
            rows={rows}
            total={total}
            loading={loading}
            state={filterState}
            isCompleted={isCompleted}
            showConfidence={showConfidence}
            onChange={onChange}
            reviewId={review?.id}
          >
            {!isCompleted && showConfidence && (
              <BulkAcceptBanner
                count={summary?.high_confidence?.value ?? 0}
                onOpen={() => setBulkOpen(true)}
              />
            )}
          </ReviewQueueTable>

          {/* The map column stretches to the assessment summary beside it. */}
          <div className="flex flex-col gap-0 lg:flex-row lg:items-stretch">
            <div className="w-full lg:w-[325px] lg:shrink-0">
              <AssessmentSummary summary={summary} />
            </div>
            <div className="flex min-h-[480px] w-full flex-col border border-cardBorder bg-white">
              <div className="flex flex-col gap-4 border-b border-cardBorder p-4 sm:flex-row sm:items-center sm:justify-between">
                <h3 className="text-xl font-medium leading-[30px] text-[#333333]">
                  CDI Drought Map
                </h3>
                {/* Confidence/progress toggle is weather-module only; hidden
                    when confidence is absent so the map stays progress-only. */}
                {showConfidence && (
                  <TabButtons
                    options={REVIEW_MAP_MODE}
                    value={mapMode}
                    onChange={setMapMode}
                  />
                )}
              </div>
              <div className="flex min-h-0 flex-1 flex-col">
                {/* ponytail: the hub ReviewerMap carries its own layer controls
                    and consumes the hub data shape; `mode` is threaded for when
                    the confidence/progress map lands (map rewrite out of scope). */}
                <ReviewerMap data={mapData} mode={mapMode} onSelect={onOpen} />
              </div>
            </div>
          </div>

          <FeedbackSection />
        </div>
      </div>

      <ReviewAdmModal review={review} />

      {showConfidence && (
        <BulkAcceptModal
          open={bulkOpen}
          publicationId={publicationId}
          saving={bulkLoading}
          onAccept={onBulkAccept}
          onClose={() => setBulkOpen(false)}
        />
      )}
    </div>
  );
};

export default ReviewQueue;
