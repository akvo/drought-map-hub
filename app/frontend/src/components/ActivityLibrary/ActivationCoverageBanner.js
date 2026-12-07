"use client";

import React, { useState, useEffect } from "react";
import { Spin } from "antd";
import { api } from "@/lib/api";
import { useAdminLabel } from "@/lib/useAdminLabel";

// Renamed from the Eswatini hub's InkhundlaBanner. The admin-unit noun is
// resolved at render time via useAdminLabel, and the total is read off the
// trigger-preview response (never a baked-in count).
export default function ActivationCoverageBanner({ triggers }) {
  const adminLabel = useAdminLabel();
  const [loading, setLoading] = useState(false);
  const [preview, setPreview] = useState(null);

  useEffect(() => {
    const fetchPreview = async () => {
      setLoading(true);
      try {
        const res = await api("POST", "/activities/trigger-preview", {
          triggers,
        });
        if (typeof res?.matched === "number") {
          setPreview(res);
        } else {
          setPreview(null);
        }
      } catch (err) {
        console.error("Failed to fetch trigger preview:", err);
        setPreview(null);
      } finally {
        setLoading(false);
      }
    };

    if (triggers) {
      fetchPreview();
    }
  }, [triggers]);

  const unitMany = adminLabel.many.toLowerCase();

  if (loading) {
    return (
      <div className="bg-brandTint text-textBody rounded-[8px] px-3 py-2 text-sm flex items-center justify-center gap-2 border border-inputBorderActive">
        <Spin size="small" />
        <span>Calculating activation coverage...</span>
      </div>
    );
  }

  const matched = preview?.matched ?? 0;
  const total = preview?.total ?? null;

  return (
    <div className="bg-brandTint text-textBody rounded-[8px] px-3 py-2 text-sm flex items-center gap-3 border border-inputBorderActive/60 shadow-sm">
      <span className="text-primary text-lg leading-none">&#9888;</span>
      <div className="flex-1 font-medium leading-relaxed">
        This response activity would currently be activated for{" "}
        <span className="font-bold text-primary text-base">{matched}</span>
        {total !== null ? (
          <>
            {" "}
            of <span className="font-semibold text-neutral-700">{total}</span>
          </>
        ) : null}{" "}
        {unitMany}.
      </div>
    </div>
  );
}
