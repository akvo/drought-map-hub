# Execution Plan

## Implement: module/data-driven visibility gaps ([DIH-2](DIH-2_module-system.md) section 1a)

**Task ID**: DIH-2a (execution plan for [DIH-2](DIH-2_module-system.md) section 1a; findings from [`issues/`](issues/))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-12-18
**Status**: Phases 0.1 / 1 / 2 implemented 2026-12-18 (backend + frontend, with tests). Phase 0.2 (feedback button) coded, pending a visual check. Phase 0.3 (dashboard alignment) **not done** — needs the running app to diagnose the actual overflow, not a blind edit. Phases 3 (provision data) and 4 (branding) remain onboarding/DIH-4 work.
**Owns-through**: [DIH-3](DIH-3_module-flags-frontend.md) (frontend gating), [DIH-7](DIH-7_client-data.md) (data-availability), [DIH-4](DIH-4_country-pack.md)/[MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md) (branding/provisioning)

> Plan only. No code is written by this document. CDP-6's hub config API is a **separate** workflow (see "Out of scope").
>
> **Revised 2026-12-18 after code tracing** (`v1_insights/map_layers.py`): each layer builder **already self-degrades to `empty_layer` when it has no data**, and regions/agro-eco are driven by `Administration.region`/`.zone` + static `source/*.topojson`, **not** a setup upload. This removed the earlier "config spine" phase (`SiteConfig.zones` + wizard upload) and simplified the layer filter. See [DIH-2](DIH-2_module-system.md) D-5.

---

## 1. Goal

Make every optional surface obey **visibility = module-enabled ∧ data-available** ([DIH-2](DIH-2_module-system.md) D-4): a layer tab, zone grouping, menu item, or metric is **absent, not an empty frame**, when its module is off *or* the client brought no data. The availability logic for the map layers **already exists inside each builder** — the only gap is that the tab list and the grouping list don't consult it.

## 2. What the code tracing established (don't re-investigate)

- `v1_insights/services.py:772` returns the static `LAYERS` constant **whole** — this is the single bug behind issue 2.
- Each `map_layers.py` builder already returns `empty_layer(...)` when it has no data, so the backend never fabricates data. Availability signals **that already exist**:

| Layer | Data source (already wired) | "Has data" check | Generic-hub status |
|---|---|---|---|
| `drought-class` | `Publication.validated_values` | always | works |
| `precipitation` | CHIRPS monthly sidecar (`build_precipitation`) | sidecar file exists **and** `weather` module on (OQ-B) | works once the monthly fetch ran + `weather` on |
| `esi` | — none — (`build_esi` hard-coded empty) | never | **always empty → drop from the tab list** |
| `land-use` | `Indicator.land_use_dvi_agri` | column has rows | works once seeded |
| `population` | `Indicator.population` | column has rows | works once seeded |
| `regions` | `Administration.region` + `REGION_TOPOJSON` | any admin has `region` + file exists | works once seeded/provisioned |
| `agro-eco` | `Administration.zone` + `AGRO_WGS84_TOPOJSON` | any admin has `zone` + file exists | works once seeded/provisioned |

- `DroughtMapSection.js:108-118` already renders `mapData.layers` — **no frontend change** for the tab list.
- `InsightsShell.js:23-71` already gates detailed-insights sub-tabs correctly — **not a gap**.
- `Navbar.js:38-45` already gates the public menu; the authed **profile dropdown** (`helper.js:66-77`) does not.

## 3. Phases

### Phase 0 — Quick wins (independent, low risk) — issues 5, 3, 4

> **Status**: 0.1 ✅ done (gated in `helper.js` via a `moduleOn` arg, passed from `Navbar.js` + `DashboardLayout.js`; jest covers on/off/default). 0.2 ✅ coded (solid white-on-teal button) — **needs a visual check**. 0.3 ⏳ **not done** — `container.center` is already true, so the overflow needs the running app to diagnose; not blind-edited.

| # | Task | Files | Verify |
|---|---|---|---|
| 0.1 | Gate "Activity Library" in the authed profile menu. Tag the item `module:"activity"` and filter it where the activity flag is already resolved — mirror `Navbar.js:43-45`. The helper is not a hook, so filter in `Navbar.js` after building items, or pass the flag into the helper. Drop the "route-only gating" comment. | `frontend/src/lib/helper.js` (`getProfileDropdownItems`, 66-77), `frontend/src/components/Navbar.js` | jest: `activity` off → no "Activity Library" item (absent, not a 404 link) |
| 0.2 | Feedback-bar button style fix (white-on-teal legibility). | `frontend/src/components/FeedbackSection.js` | visual + snapshot update |
| 0.3 | Dashboard container alignment (content escapes the max-width container). | dashboard layout container (publications dashboard page/layout) | visual at the dashboard route |

### Phase 1 — Data-driven map layer tabs (the headline fix) — issue 2, [DIH-2](DIH-2_module-system.md) D-4

> **Status**: ✅ done. `map_layers.has_data(key)` + `visible_layers()` (module ∧ data); `services.py` returns `visible_layers()`; `esi` dropped from `LAYERS` (builder/BUILDABLE kept). Tests: `test_visible_layers.py` (core-only, population-appears, esi-never, precipitation↔weather) + aligned `test_map_layers.py`.

| # | Task | Files | Verify |
|---|---|---|---|
| 1.1 | Add a **cheap** `has_data(key)` per layer — an existence check only, **not** a full build (the overview endpoint must stay light; a full build would run 6 CHIRPS reads / DB aggregations per page load). E.g. `Indicator.objects.filter(population__isnull=False).exists()`, `os.path.exists(sidecar)`, `Administration.objects.filter(region__isnull=False).exclude(region="").exists()`. `esi` → always `False`. | `backend/api/v1/v1_insights/map_layers.py` (next to `BUILDERS`) | unit test: each `has_data` true/false against seeded vs empty |
| 1.2 | Filter the overview payload: a layer appears when `has_data(key)` **and** — for layers owned by a module — that module is enabled. Map `precipitation → weather` (OQ-B); all other layers have no module gate. E.g. `[l for l in LAYERS if l["key"]=="drought-class" or (module_ok(l["key"]) and has_data(l["key"]))]`, with `module_ok` returning `module_enabled("weather")` for `precipitation` and `True` otherwise. | `backend/api/v1/v1_insights/services.py:772`, `app/backend/utils/modules.py` (`module_enabled`) | CoreOnly/no-data → `layers == [drought-class]`; seed `Indicator.population` → `population` appears; **`weather` off → `precipitation` absent even with a CHIRPS file** |
| 1.3 | Drop `esi` from the generic `LAYERS` constant (it is unconditionally empty; keeping it is dead weight). Leave `build_esi`/the key for a future per-indicator-ESI instance (re-add on that port). | `backend/api/v1/v1_insights/constants.py` (`LAYERS`), note in `map_layers.build_esi` | `esi` never in the tab list |
| — | **No frontend change** — `DroughtMapSection.js` already honors `mapData.layers`. | — | existing component test green |

> Whether `precipitation` should *also* hide when the `weather` module is off (not just when CHIRPS data is missing) is **OQ-B** — defer to the DIH-10 weather port.

### Phase 2 — Data-driven breakdown groupings (frontend) — issue 1

> **Status**: ✅ done. `BreakdownByZones` filters `GROUPING_OPTIONS` to groupings with `zones.data`, picks an available default, and returns `null` when both are empty (print block gated on >1). Jest: section absent when both empty.

| # | Task | Files | Verify |
|---|---|---|---|
| 2.1 | Hide a grouping when it has no data. The national-overview page already fetches `climaticData`/`regionsData` (from the backend `get_zones_data`/geo endpoints, which already degrade). Render a `GROUPING_OPTIONS` entry only when its data is non-empty; **hide the whole "Breakdown by zones" section when both are empty** (never empty piecharts). | `frontend/src/components/NationalOverview/BreakdownByZones.js:10-13` + its consumer `src/app/page.js` | jest: both empty → section absent; one non-empty → only that grouping |

No backend change — the zones data + geo endpoints already return empty/404 when `Administration.region`/`.zone` or the topojson files are absent.

### Phase 3 — Provision zone + layer data (onboarding, not app code) — issue 1 root

The layers/groupings above stay hidden until their data exists. Provisioning is a **country-pack / onboarding** task, not application code:

| # | Task | Where | Verify |
|---|---|---|---|
| 3.1 | Seed `Administration.region` / `Administration.zone` for the client's admin units (enables `regions`/`agro-eco`). | administration seeder / country pack ([DIH-4](DIH-4_country-pack.md)) | an admin unit carries `region`/`zone`; the tab + grouping appear |
| 3.2 | Provision `source/*.topojson` geometry (`REGION_TOPOJSON`, `AGRO_WGS84_TOPOJSON`) for the client. | `app/backend/source/`, country pack ([DIH-4](DIH-4_country-pack.md)) | `/insights/geo/regions` + `/geo/agro-eco` return 200 |
| 3.3 | (As applicable) seed `Indicator.population` / `Indicator.land_use_dvi_agri`; run the CHIRPS monthly fetch for `precipitation`. | `Indicator` seeder, `fetch_chirps_monthly` | those tabs appear once data lands |

Phase 3 is the **onboarding contract**, not a diff: "a layer appears only when you provision its data." Document it in the onboarding runbook ([DIH-4](DIH-4_country-pack.md)).

### Phase 4 — Branding (issues 6, 7)

| # | Task | Files | Verify |
|---|---|---|---|
| 4.1 | Org logos from the provisioned organizations, not hard-coded Eswatini. The About page already reads `appConfig.organizations` (e.g. `twgOrgs` by `is_twg`, `about/page.js:13`); wire `LogoSection` to render those org logos (host logo via `Organization.is_host`, DIH-9) with no hard-coded fallback. | `frontend/src/components/LogoSection.js`, `frontend/src/app/about/page.js` | a fresh instance shows its own org logos; none hard-coded |
| 4.2 | **About copy stays hard-coded (OQ-D).** The current generic About (`app/frontend/src/app/about/page.js`) is already country-agnostic — the CDI methodology text is identical for every deployment, and `name`/`admin_label`/TWG orgs already read from `appConfig`. **No SiteConfig/`country.json` plumbing.** Optional only: align structure to the REFF (`eswatini .../about` keeps content hard-coded in `static/about/*` modules via `ContentSection`/`FeatureItem`/`SectionLine`). | `frontend/src/app/about/page.js` (no change required) | About reads name/admin_label/TWG from config; methodology text stays inline |

Only **4.1 (logos)** is real work, and it depends on org provisioning. **4.2 is a confirmed no-op** beyond optional cosmetics (OQ-D).

---

## 4. Dependency graph & ordering

```
Phase 0  (0.1 menu, 0.2 feedback, 0.3 dashboard)  ── independent, ship first
Phase 1  (1.1 has_data → 1.2 filter → 1.3 drop esi)  ── the headline code change, self-contained
Phase 2  (breakdown groupings)  ── frontend-only, uses existing endpoints; independent of Phase 1
Phase 3  (provision data)  ── onboarding/country-pack; makes layers actually appear, parallel
Phase 4  (branding)  ── needs DIH-4; parallel, deferrable
```

**No config spine, no setup-wizard change, no new migration.** Phases 1 and 2 are the only app-code work and are independent — do them in either order. Phase 3 is provisioning (DIH-4). Phase 0 and Phase 4 parallelise.

**Suggested order:** 0.1 → 1.1 → 1.2 → 1.3 → 2.1 → (0.2, 0.3) → 4.x (when DIH-4 ready); 3.x handled by onboarding/DIH-4.

---

## 5. Open decisions

- **OQ-A — RESOLVED.** Availability signal = each builder's existing empty-check, exposed as a cheap `has_data(key)` (Phase 1.1). No config-declared list, no runtime full-build.
- **OQ-B — RESOLVED: yes.** `precipitation` is weather-derived, so it hides when the `weather` module is off **in addition to** when CHIRPS data is missing (Phase 1.2 gates it on `module_enabled("weather")`). `esi` is moot (dropped). Align with the `weather`-port's layer expectations in [DIH-10](DIH-10_v2-ui-surface-port.md).
- **OQ-C — RESOLVED.** regions/agro-eco come from `Administration.region`/`.zone` + static `source/*.topojson`, not a setup upload (DIH-2 D-5).
- **OQ-D — RESOLVED: About stays hard-coded.** The CDI methodology text is country-agnostic and the dynamic bits (`name`, `admin_label`, TWG orgs) already read from `appConfig`; no SiteConfig/`country.json` plumbing. The REFF (`eswatini .../about`) also keeps content hard-coded (in `static/about/*` modules) — adopt that structure only if refactoring.
- **OQ-E — RESOLVED: drop `esi`** from the `LAYERS` constant (Phase 1.3); it is unconditionally empty in the generic hub. Re-add on the per-indicator-ESI port.

---

## 6. Testing strategy

- **Backend** (`app/docker-compose.test.yml`, per CLAUDE.md): `has_data` unit tests (seeded vs empty); extend the DIH-2 `CoreOnlyTestCase` — overview `layers == [drought-class]` with no data; `esi` never present; seed `Indicator.population` → `population` appears.
- **Frontend** (jest): **absent, not empty** — profile menu without Activity Library (activity off); `BreakdownByZones` section absent (no zones data); map tab row = Drought class only (one-layer `mapData`).
- **Manual**: a fresh non-Eswatini instance with only drought data shows one map tab, no breakdown section, no Activity Library, and its own branding; provision a region/zone + topojson → those surfaces appear.

---

## 7. Per-issue traceability

| # | Issue | Phase | Owner doc |
|---|---|---|---|
| 1 | empty agro-ecological zones & regions | 2 (hide) + 3 (provision) | DIH-3 / DIH-4 |
| 2 | home map shows every layer tab | 1 | DIH-3 / DIH-7 |
| 5 | profile "Activity Library" ungated (404) | 0.1 | DIH-3 |
| — | detailed-insights sub-tabs | — (✅ done) | DIH-3 |
| 6 | "About" text | 4.2 — keep hard-coded (OQ-D) | — (no config; text is CDI-generic) |
| 7 | hard-coded org logos | 4.1 | DIH-4 / MT-7 |
| 3 | feedback-bar button style | 0.2 | — (UI fix) |
| 4 | dashboard container misaligned | 0.3 | — (UI fix) |

---

## 8. Out of scope

- **CDP-6 hub config API** ([CDP-6](../1-cdi-data-pipeline/CDP-6_pipeline-integration.md) section 4.1 / D-4) — separate epic (CDI pipeline); its own workflow.
- Building the weather/IKS **features** themselves — [DIH-10](DIH-10_v2-ui-surface-port.md).
- Per-indicator **ESI** extraction (would let `esi` re-enter `LAYERS`).
- The per-tenant move of `modules`/branding to `Tenant.features` — WS-3 ([MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md)); this plan targets the standalone `default` tenant.
