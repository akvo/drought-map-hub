"use client";

import { Suspense } from "react";
import { Spin } from "antd";
import BriefContextProvider from "@/context/BriefContextProvider";
import BriefBuilderPage from "@/components/BriefBuilder/BriefBuilderPage";
import "./print.css";

const BriefBuilderRoute = () => (
  <Suspense
    fallback={
      <div className="flex min-h-[480px] items-center justify-center">
        <Spin size="large" />
      </div>
    }
  >
    <BriefContextProvider>
      <BriefBuilderPage />
    </BriefContextProvider>
  </Suspense>
);

export default BriefBuilderRoute;
