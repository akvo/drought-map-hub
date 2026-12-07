"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { BRIEF_COMPONENT_KEYS } from "@/static/config";

const BriefContext = createContext(null);

const parseComponents = (raw) => {
  const wanted = new Set((raw ?? "").split(",").filter(Boolean));
  return BRIEF_COMPONENT_KEYS.filter((key) => wanted.has(key));
};

const parseAdministration = (raw) => {
  const id = Number.parseInt(raw ?? "", 10);
  return Number.isInteger(id) && id > 0 ? id : null;
};

const plainText = (html) =>
  (html ?? "")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();

const BriefContextProvider = ({ children }) => {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [administrations, setAdministrations] = useState([]);
  const [adminsLoaded, setAdminsLoaded] = useState(false);
  const [twg, setTwg] = useState(undefined); // undefined = still loading
  const [narrative, setNarrative] = useState("");
  const [narrativeEdited, setNarrativeEdited] = useState(false);
  const seededRef = useRef("");

  const applied = useMemo(
    () => ({
      administration: parseAdministration(searchParams.get("administration")),
      components: parseComponents(searchParams.get("components")),
    }),
    [searchParams],
  );

  const [draft, setDraft] = useState(applied);

  useEffect(() => {
    setDraft(applied);
  }, [applied]);

  useEffect(() => {
    setNarrative("");
    setNarrativeEdited(false);
    seededRef.current = "";
  }, [applied.administration]);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api("GET", "/iks/administrations");
        if (Array.isArray(res)) {
          setAdministrations(res);
        }
      } catch (err) {
        console.error("Failed to fetch administrations:", err);
      } finally {
        setAdminsLoaded(true);
      }
    };
    load();
  }, []);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api("GET", "/users/me");
        setTwg(res?.technical_working_group ?? res?.organization ?? null);
      } catch (err) {
        console.error("Failed to resolve TWG membership:", err);
        setTwg(null);
      }
    };
    load();
  }, []);

  const apply = useCallback(() => {
    const params = new URLSearchParams();
    if (draft.administration) {
      params.set("administration", String(draft.administration));
    }
    if (draft.components.length) {
      params.set("components", draft.components.join(","));
    }
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, {
      scroll: false,
    });
  }, [draft, pathname, router]);

  const clearAll = useCallback(() => {
    setDraft({ administration: null, components: [] });
    setNarrative("");
    setNarrativeEdited(false);
    router.replace(pathname, { scroll: false });
  }, [pathname, router]);

  const value = useMemo(() => {
    const record =
      administrations.find((a) => a.id === applied.administration) ?? null;
    const isDirty =
      draft.administration !== applied.administration ||
      draft.components.join(",") !== applied.components.join(",");

    const resolving = applied.administration != null && !adminsLoaded;
    const unknown = applied.administration != null && adminsLoaded && !record;

    return {
      administrations,
      adminsLoaded,
      applied,
      draft,
      setDraft,
      apply,
      clearAll,
      isDirty,
      adminResolving: resolving,
      adminUnknown: unknown,
      administrationId: record?.id ?? null,
      selectedAdministration: record?.name ?? null,
      region: record?.region ?? "",
      zone: record?.zone ?? "",
      isTwgMember: twg != null,
      twgLoading: twg === undefined,
      narrative,
      narrativeEdited,
      setNarrative: (text) => {
        setNarrative(text);
        if (plainText(text) !== plainText(seededRef.current)) {
          setNarrativeEdited(true);
        }
      },
      seedNarrative: (text) => {
        if (narrativeEdited) {
          return;
        }
        seededRef.current = text;
        setNarrative(text);
      },
    };
  }, [
    administrations,
    adminsLoaded,
    applied,
    draft,
    apply,
    clearAll,
    twg,
    narrative,
    narrativeEdited,
  ]);

  return (
    <BriefContext.Provider value={value}>{children}</BriefContext.Provider>
  );
};

export const useBrief = () => useContext(BriefContext);

export default BriefContextProvider;
