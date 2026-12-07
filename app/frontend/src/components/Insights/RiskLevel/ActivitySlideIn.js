import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import { Spin, Empty } from "antd";
import { api } from "@/lib";

// ponytail: the Activity Library (GET /activity/{id} + its ActivityDetailContent
// renderer) is Phase E and is not ported to the hub yet. Until then the
// detail fetch is caught to null so a non-JSON 404 (the hub's api helper
// throws on HTML) degrades to a "details unavailable" state instead of
// crashing. In practice this slide-in never opens: the activity list is empty
// (see RiskLevelTab), so SectorCard renders no clickable activities.
const ActivitySlideIn = ({ activityId, onClose }) => {
  const [activity, setActivity] = useState(null);
  const [loading, setLoading] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    return () => setMounted(false);
  }, []);

  useEffect(() => {
    const fetchDetail = async () => {
      setLoading(true);
      const res = await api("GET", `/activity/${activityId}`).catch((err) => {
        console.error("Failed to fetch activity details:", err);
        return null;
      });
      setActivity(res);
      setLoading(false);
    };

    if (activityId) {
      fetchDetail();
    } else {
      setActivity(null);
    }
  }, [activityId]);

  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.key === "Escape") onClose();
    };
    if (activityId) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [activityId, onClose]);

  if (!activityId || !mounted) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="absolute inset-0 bg-black/40 backdrop-blur-sm transition-opacity duration-300"
        onClick={onClose}
      />

      <div className="relative w-[604px] h-screen bg-white flex flex-col shadow-2xl z-10 border-l border-neutral-300 animate-slide-in">
        <div className="flex items-center justify-between px-6 py-5 border-b border-neutral-200 sticky top-0 bg-white z-10">
          <span className="text-base font-semibold text-neutral-800">
            Response activity details
          </span>
          <button
            onClick={onClose}
            className="text-neutral-500 hover:text-neutral-700 text-2xl font-bold leading-none"
          >
            &times;
          </button>
        </div>

        <div className="flex-1 overflow-y-auto flex flex-col">
          {loading ? (
            <div className="flex-1 flex flex-col items-center justify-center h-full min-h-[200px] gap-3 py-6">
              <Spin size="large" />
              <span className="text-neutral-500 text-sm">
                Loading activity details...
              </span>
            </div>
          ) : activity ? (
            <div className="flex flex-col gap-2 p-6">
              <p className="text-lg font-semibold text-neutral-800 m-0">
                {activity.code && (
                  <span className="text-sm text-neutral-400 font-semibold mr-2">
                    {activity.code}
                  </span>
                )}
                {activity.title}
              </p>
              {activity.description && (
                <p className="text-sm text-neutral-600 m-0">
                  {activity.description}
                </p>
              )}
            </div>
          ) : (
            <div className="flex-1 flex items-center justify-center min-h-[200px] py-6">
              <Empty description="No activity details available." />
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
};

export default ActivitySlideIn;
