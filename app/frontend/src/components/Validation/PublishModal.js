"use client";

import { useEffect, useState } from "react";
import { Alert, Button, Input, Modal } from "antd";
import { WarningFilled } from "@ant-design/icons";
import dayjs from "dayjs";
import customParseFormat from "dayjs/plugin/customParseFormat";
dayjs.extend(customParseFormat);

// Ceiling for the overview description. Inlined (not in hub config) — the box
// stops growing past it and a seeded-from-published narrative is re-checked.
const NARRATIVE_MAX_CHARS = 500;

export const overviewTitle = (yearMonth) =>
  `Drought situation overview — ${
    yearMonth ? dayjs(yearMonth, "YYYY-MM").format("MMMM YYYY") : "this month"
  }`;

/**
 * Publish / update the validated drought map.
 *
 * The admin writes the headline description and an optional bulletin URL; the
 * title is generated from the publication month. The hub carries no per-sector
 * "sector context" (the Eswatini `/insights/response-activities` cards and the
 * sector_context field do not exist here), so that section is dropped: the
 * backend ignores sector_context, and there is nothing to collect.
 */
const PublishModal = ({
  open,
  yearMonth,
  currentNarrative,
  currentBulletinUrl,
  published = false,
  maxChars = NARRATIVE_MAX_CHARS,
  onCancel,
  onPublish,
}) => {
  const [narrative, setNarrative] = useState(currentNarrative || "");
  const [bulletinUrl, setBulletinUrl] = useState(currentBulletinUrl || "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // `maxLength` stops the box growing past the ceiling, but a narrative seeded
  // from an already-published map is not typed — it arrives whatever length it
  // is, so the limit is checked here too.
  const overLimit = narrative.length > maxChars;

  // Re-seed each time the modal opens (not on every prop change): a refetch
  // mid-edit must not overwrite what is being typed.
  useEffect(() => {
    if (!open) {
      return;
    }
    setNarrative(currentNarrative || "");
    setBulletinUrl(currentBulletinUrl || "");
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const handlePublish = async () => {
    if (!narrative.trim()) {
      setError("A description is required.");
      return;
    }
    if (overLimit) {
      setError(`The description must be ${maxChars} characters or fewer.`);
      return;
    }
    setSaving(true);
    setError(null);
    // onPublish resolves with an error message, or null on success. The API
    // helper resolves on 4xx rather than rejecting, so a rejected publish is a
    // value to inspect — not an exception to catch. The bulletin URL is
    // optional: an empty box means "no bulletin", and is sent as such so
    // clearing one actually clears it.
    const message = await onPublish?.({
      narrative,
      bulletinUrl: bulletinUrl.trim(),
    });
    setSaving(false);
    if (message) {
      setError(message);
    }
  };

  return (
    <Modal open={open} onCancel={onCancel} footer={null} width={672}>
      <div className="flex flex-col">
        {/* Top section with background pattern */}
        <div className="relative flex flex-col gap-6 p-6 -mx-6 -mt-5 overflow-hidden">
          <div
            aria-hidden
            className="absolute inset-0 bg-dhi-pattern bg-cover bg-center bg-no-repeat opacity-60 pointer-events-none"
          />
          <div className="relative flex flex-col gap-6">
            <div
              className="flex h-10 w-10 items-center justify-center rounded-full"
              style={{ backgroundColor: "var(--primary-tint)" }}
            >
              <WarningFilled className="text-lg text-primary" />
            </div>

            <div className="flex flex-col gap-2">
              <h2 className="text-xl font-semibold text-[#333333]">
                {published
                  ? "Update published drought map"
                  : "Publish validated drought map"}
              </h2>
              <p className="text-sm text-[#606060]">
                This replaces the current public overview. The headline is
                generated from the month — the description is yours to write.
              </p>
            </div>

            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-normal text-[#606060]">
                  Title for this month overview
                </label>
                <div className="rounded border border-cardBorder bg-[#f9fafb] px-3 py-2 text-sm text-[#333333]">
                  {overviewTitle(yearMonth)}
                </div>
                <span className="text-xs text-[#606060]">
                  Generated from the publication month.
                </span>
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-normal text-[#606060]">
                  Description
                </label>
                <Input.TextArea
                  rows={4}
                  placeholder="Shown underneath the title"
                  value={narrative}
                  onChange={(e) => setNarrative(e.target.value)}
                  maxLength={maxChars}
                  showCount
                  status={
                    error && (!narrative.trim() || overLimit) ? "error" : ""
                  }
                />
                <span className="text-xs text-[#606060]">
                  Two-to-three sentences summarising the situation across the
                  country.
                </span>
              </div>

              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="publish-bulletin-url"
                  className="text-sm font-normal text-[#606060]"
                >
                  Bulletin URL{" "}
                  <span className="text-[#909090]">(optional)</span>
                </label>
                <Input
                  id="publish-bulletin-url"
                  type="url"
                  placeholder="https://example.org/bulletin-2026-05.pdf"
                  value={bulletinUrl}
                  onChange={(e) => setBulletinUrl(e.target.value)}
                />
                <span className="text-xs text-[#606060]">
                  Link to the full bulletin for this month. Leave empty if there
                  is none.
                </span>
              </div>
            </div>
          </div>
        </div>

        {error && (
          <Alert type="error" message={error} showIcon className="mt-4" />
        )}

        {/* Footer */}
        <div className="flex gap-3 border-t border-cardBorder pt-4 mt-4">
          <Button
            className="flex-1"
            size="large"
            onClick={onCancel}
            disabled={saving}
          >
            Cancel
          </Button>
          <Button
            type="primary"
            className="flex-1"
            size="large"
            loading={saving}
            onClick={handlePublish}
          >
            {published ? "Update" : "Publish"}
          </Button>
        </div>
      </div>
    </Modal>
  );
};

export default PublishModal;
