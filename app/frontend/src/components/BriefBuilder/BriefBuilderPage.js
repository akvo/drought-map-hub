"use client";

import { useState, useCallback } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Button, Spin, Tooltip } from "antd";
import { HomeOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import FeedbackSection from "@/components/FeedbackSection";
import { useBrief } from "@/context/BriefContextProvider";
import { useAdminLabel } from "@/lib/useAdminLabel";
import useBriefData from "@/hooks/useBriefData";
import BriefComponentPanel from "./BriefComponentPanel";
import ForwardBriefSlideIn from "./ForwardBriefSlideIn";

const BriefPreview = dynamic(() => import("./BriefPreview"), {
  ssr: false,
  loading: () => (
    <div className="flex min-h-[480px] items-center justify-center">
      <Spin size="large" />
    </div>
  ),
});

/**
 * Brief Builder shell.
 *
 * Two columns: the 420px selection panel and the live preview. Below lg they
 * stack preview-first — a phone user is reading a brief, not building one.
 */
const BriefBuilderPage = () => {
  const adminLabel = useAdminLabel();
  const {
    applied,
    administrationId,
    selectedAdministration,
    isTwgMember,
    twgLoading,
  } = useBrief();
  const [forwardOpen, setForwardOpen] = useState(false);

  const briefData = useBriefData(administrationId);
  const period =
    briefData.cdi?.value?.period ??
    briefData.cdi?.data?.[0]?.meta?.period ??
    null;

  const hasBrief = Boolean(applied.administration && applied.components.length);
  const canForward = hasBrief && !twgLoading && isTwgMember;
  const canDownload = canForward;

  const forwardHint = !hasBrief
    ? `Select a ${adminLabel.one} and at least one component first.`
    : twgLoading
      ? "Checking your Technical Working Group membership..."
      : !isTwgMember
        ? "Only TWG members can forward briefs. Ask an administrator to assign your Technical Working Group."
        : "";

  const downloadHint = !hasBrief
    ? `Select a ${adminLabel.one} and at least one component first.`
    : twgLoading
      ? "Checking your Technical Working Group membership..."
      : !isTwgMember
        ? "Only TWG members can download briefs. Ask an administrator to assign your Technical Working Group."
        : "";

  const handleDownload = useCallback(() => {
    const slug = selectedAdministration?.trim().replace(/\s+/g, "-") ?? "brief";
    const formattedPeriod = period ?? dayjs().format("YYYY-MM");
    const prevTitle = document.title;
    document.title = `DIH-brief_${slug}_${formattedPeriod}.pdf`;
    window.print();
    window.addEventListener(
      "afterprint",
      () => {
        document.title = prevTitle;
      },
      { once: true },
    );
  }, [selectedAdministration, period]);

  return (
    <div className="relative left-1/2 -mt-3 w-screen -translate-x-1/2 bg-brandTint py-8">
      <div className="mx-auto w-full max-w-[1280px] px-4">
        <div className="-mb-px flex h-[76px] items-center gap-4 border border-cardBorder bg-white p-4 print:hidden">
          <nav className="flex flex-1 items-center gap-2 text-sm">
            <Link
              href="/"
              aria-label="Home"
              className="flex items-center text-neutral-500 transition-colors hover:text-primary"
            >
              <HomeOutlined />
            </Link>
            <span aria-hidden className="h-4 w-px bg-cardBorder" />
            <span className="leading-4 tracking-[-0.25px] text-primary">
              Brief builder
            </span>
          </nav>
        </div>

        <div className="flex flex-col gap-2 lg:flex-row lg:items-start print:block">
          <div className="order-1 min-w-0 flex-1 border border-cardBorder bg-white lg:order-2 print:border-none print:bg-transparent">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-cardBorder px-4 py-4 print:hidden">
              <h2 className="mb-0 text-[20px] font-bold leading-[30px] text-neutral-800">
                Live preview
              </h2>
              <div className="flex items-center gap-2">
                <Tooltip title={forwardHint}>
                  <span>
                    <Button
                      disabled={!canForward}
                      onClick={() => setForwardOpen(true)}
                    >
                      Forward to
                    </Button>
                  </span>
                </Tooltip>
                <Tooltip title={downloadHint}>
                  <span>
                    <Button
                      type="primary"
                      disabled={!canDownload}
                      onClick={handleDownload}
                    >
                      Download brief (PDF)
                    </Button>
                  </span>
                </Tooltip>
              </div>
            </div>
            <BriefPreview data={briefData} />
          </div>

          <div className="order-2 lg:order-1 print:hidden">
            <BriefComponentPanel />
          </div>
        </div>

        <div className="mt-6 [&>div]:mt-0 print:hidden">
          <FeedbackSection />
        </div>
      </div>

      <ForwardBriefSlideIn
        visible={forwardOpen}
        onClose={() => setForwardOpen(false)}
        administrationId={administrationId}
        administration={selectedAdministration}
        period={period}
        components={applied.components}
      />
    </div>
  );
};

export default BriefBuilderPage;
