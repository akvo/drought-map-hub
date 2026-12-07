"use client";

import React, { Suspense } from "react";
import { Spin } from "antd";
import { notFound } from "next/navigation";
import { useModule } from "@/lib/useModule";
import ActivityLibraryPage from "@/components/ActivityLibrary/ActivityLibraryPage";

export default function ActivityLibraryRoute() {
  // DIH-10 Phase E: when the activity module is off the route is absent (404),
  // not an empty shell. Mirrors how detailed-insights hides module tabs.
  const activityOn = useModule("activity");
  if (!activityOn) {
    notFound();
  }

  return (
    <Suspense
      fallback={
        <div className="w-full h-[400px] flex items-center justify-center">
          <Spin size="large" tip="Loading Activity Library..." />
        </div>
      }
    >
      <ActivityLibraryPage />
    </Suspense>
  );
}
