"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

/**
 * Reviewers a brief can be forwarded to: the whole roster, grouped by TWG.
 *
 * `/admin/reviewers-tree` is expected to return exactly the TreeSelect shape
 * the slide-in renders — `{value, title, selectable, children:[{value, title,
 * subtitle}]}` — so the grouping is not rebuilt client-side.
 *
 * There is no mock fallback: an empty roster renders as empty, which is the
 * truth, and sending to someone off-roster is what the "Other" field is for.
 */
const useBriefRecipients = (enabled = true) => {
  const [state, setState] = useState({ tree: [], loading: false });

  const load = useCallback(async () => {
    setState((prev) => ({ ...prev, loading: true }));
    try {
      const res = await api("GET", "/admin/reviewers-tree");
      setState({ tree: Array.isArray(res) ? res : [], loading: false });
    } catch (err) {
      console.error("Failed to load brief recipients:", err);
      setState({ tree: [], loading: false });
    }
  }, []);

  useEffect(() => {
    if (!enabled) {
      return;
    }
    load();
  }, [enabled, load]);

  return state;
};

export default useBriefRecipients;
