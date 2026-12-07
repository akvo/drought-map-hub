import { ReviewQueue } from "@/components";
import { api } from "@/lib";
import { buildQueueQuery, parseQueueState } from "@/lib/query";
import { redirect } from "next/navigation";

const ReviewDetailsPage = async ({ params, searchParams }) => {
  const review = await api("GET", `/reviewer/review/${params.id}`);
  if (!review?.id) {
    redirect("/reviews");
  }
  const publicationId = review?.publication?.id || review?.publication_id;
  const state = parseQueueState(searchParams || {});

  // v2 review queue first paint: confidence-aware stats + the first filtered
  // page of rows. The queue container owns re-fetching from here.
  const [stats, table] = await Promise.all([
    api("GET", `/reviewer/${publicationId}/stats`),
    api(
      "GET",
      `/reviewer/${publicationId}/administrations?${buildQueueQuery(state, {
        withPage: true,
      })}`,
    ),
  ]);

  // Hub-shaped data for the existing ReviewerMap: computed class (raw) merged
  // with this reviewer's suggestion/approval (reviewed).
  const mapData = review?.publication?.initial_values?.map(
    ({ category, ...v }) => {
      const suggestion =
        review?.suggestion_values?.find(
          (s) => s?.administration_id === v?.administration_id,
        ) || {};
      return {
        ...v,
        ...suggestion,
        category: {
          reviewed: review?.suggestion_values?.length
            ? suggestion?.category
            : null,
          raw: category,
        },
      };
    },
  );

  return (
    <ReviewQueue
      review={review}
      publicationId={publicationId}
      stats={stats}
      rows={table?.data || []}
      total={table?.total || 0}
      mapData={mapData || []}
      state={state}
    />
  );
};

export default ReviewDetailsPage;
