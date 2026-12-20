# Feature Design Document

## Feature: Module system — `DIH_MODULES` + `module_enabled()` gating

**Task ID**: DIH-2
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-10-30
**Status**: Draft
**Effort**: ~4h (incl. agentic coding) — the mechanism only; guarding each optional app's call sites is part of that app's own port, not this task.
**Depends on**: — (foundation; first consumer is DIH-1's `geonode` gate)

> Paths in the porting-contract table below are **Eswatini-hub** file:line refs — they locate the coupling to guard *when that app is ported*; they do **not** exist in `drought-map-hub/app` today.

---

> **Multi-tenancy (WS-3):** the per-instance env `DIH_MODULES` becomes **per-tenant** `Tenant.features` (JSONField, MT-1). `module_enabled(name)` reads `request.tenant.features` instead of the env var; the frontend `useModule()` reads `tenant-info.features` ([MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md)). The mechanism (gating pattern, dependency check, CoreOnly harness) is unchanged — only the **source** of the flags moves from env to the tenant row. Standalone deploy = the `default` tenant.

## 1. Context

The generic hub today has only the **6 core apps** — `v1_init`, `v1_jobs`, `v1_publication`, `v1_rundeck`, `v1_setup`, `v1_users` — and **no feature flags**. The optional apps (`v1_weather`, `v1_iks`, `v1_risk_level`, `v1_indicators`, `v1_insights`, `v1_activity`) are **not ported yet**: the generic code has zero references to them, `v1_publication` has none of the `review/brief/validation/insights` subdirs, and `app/backend/job.sh` is just `check_overdue_reviews`. The root `drought_map_hub/urls.py` statically includes the 6 core apps.

So DIH-2 builds the **switch mechanism** now (future-proofing, B-5) — there is almost nothing to gate yet. The core↔optional couplings it will need to guard live in **Eswatini-v2** and land one at a time as each optional app is ported (DIH-10 and the backend ports). The first real consumer of the mechanism is the `geonode` gate from [DIH-1](DIH-1_v1-geonode-optional-app.md).

**Porting contract** (Eswatini-v2 refs — each optional app's port must guard these when it lands; DIH-2 does **not** touch them now, because they are not in the generic repo):

| Optional app | Core call site (Eswatini-v2) | What its port must gate |
|---|---|---|
| `v1_weather` | `v1_publication/review/utils.py:18-25`, `:313`, `:356`; `validation/utils.py:25`; `v1_users/views.py:42`, `admin.py:10` | reviewer-map `confidence`, band filter, high-confidence tally → bulk-accept; validation rows; observer magic link |
| `v1_iks` | `v1_publication/brief/situation.py:12-14`; `v1_insights/services.py:16-26` | brief IKS block; insights |
| `v1_risk_level` | `v1_publication/brief/situation.py:12-14`; `v1_risk_level/service.py:3-7` | brief risk block; (requires `indicators`) |
| `v1_indicators` | `v1_insights/map_layers.py:29`; `v1_activity/trigger_evaluation.py:24-30` | overview map layers; SOP trigger evaluation |
| `v1_insights` | `v1_insights/services.py:16-26` | national overview / insights |
| `v1_weather` jobs | Eswatini `backend/job.sh:30-77` (weather/CHIRPS/AgERA5/CS) | fetchers run unconditionally |

Also, when `v1_weather` is ported, fix its stale comment `v1_weather/services.py:41-43` ("v1_publication never imports v1_weather" — false, see `review/utils.py:18`).

## 1a. Porting issues found — visibility is incomplete (generic repo today)

> Added 2026-12-18 from a review of the live generic hub (screenshots in [`issues/`](issues/)). DIH-3 wired module **flags** to some surfaces, but the module system is only **half** applied, and one gap is a new principle this doc must own.

**New principle (D-4): visibility = module-enabled AND data-available.** DIH-3 hides a surface when its *module* is off. It does **not** hide a surface when the module is on but the **client brought no data** for it — so a layer tab, a zone grouping, or an overview metric renders as an **empty frame**. That violates DIH-3's own "absent, not empty" rule; this doc extends that rule from module-presence to **data-presence**. The home map's empty "Agro-ecological zones"/"Regions" and the full greyed layer-tab row (issues 1–2) are exactly this gap.

**Three ungated/undergated surfaces that exist in the generic repo *now*** — unlike the Eswatini-v2 refs in the section-1 table, these are live here and each must be gated as part of DIH-3/DIH-7; tracked here as the contract:

| Surface | Where (generic repo) | Today | Must become |
|---|---|---|---|
| Home map layer tabs | `v1_insights/constants.py` `LAYERS` → `v1_insights/services.py:772` → `NationalOverview/DroughtMapSection.js` (renders `mapData.layers`) | static 7-layer list returned unconditionally — but **each `map_layers` builder already self-degrades to `empty_layer` when it has no data** | the overview service filters `LAYERS` by each builder's existing empty/non-empty check (`map_layers.BUILDERS`): a tab appears only when its builder returns data. Signals already in code — `precipitation`=CHIRPS sidecar; `land-use`/`population`=`Indicator` columns; `regions`/`agro-eco`=`Administration.region`/`.zone` + `source/*.topojson`. **`esi` is hard-coded empty (`build_esi`) → drop it from the generic tab list** until per-indicator ESI exists. Additionally `precipitation` **also** gates on the `weather` module (OQ-B): shown only when `weather` is on **and** CHIRPS data exists. No new config (supersedes the earlier "uploaded zone GeoJSON" idea; see D-5). |
| Breakdown-by-zones groupings | `NationalOverview/BreakdownByZones.js` `GROUPING_OPTIONS` (hard-coded climatic + regions) | both always shown; empty piecharts when no admin unit carries a `region`/`zone` (`REGION_OPTIONS = []`, `config.js:358`) | each grouping shown only when it has data — admin units carry `region`/`zone` and the geometry file exists (the backend `get_zones_data`/geo endpoints already degrade); neither present → hide the whole section. |
| Authenticated profile menu | `lib/helper.js` `getProfileDropdownItems` ("Activity Library", lines 66–77) | shown for staff with **route-only** `useModule("activity")` → **404 on click** when the module is off | gate the menu item itself by `useModule("activity")` so it is **absent**, not a dead link (issue 5). The public navbar already gates this way (`Navbar.js:38-45`); the profile dropdown does not. |

**Client zone/region input is admin data + static geometry, not a setup upload (D-5).** Regions/agro-eco are **already data-driven in the backend**: grouped from `Administration.region`/`.zone` (per-admin `CharField`, `app/backend/api/v1/v1_publication/models.py:18-19`), with geometry served from static `source/*.topojson` files (`REGION_TOPOJSON`/`AGRO_WGS84_TOPOJSON`, 404 when absent, `v1_insights/views.py:201-250`). So the client input is **(a)** those two topojson files provisioned in `source/`, and **(b)** `Administration.region`/`.zone` populated during administration seeding — **not** a new `SiteConfig.zones` field or a wizard GeoJSON upload. The only code gap is that `LAYERS` and `GROUPING_OPTIONS` don't consult the availability the builders already compute. Owner: administration seeding + country pack ([DIH-4](DIH-4_country-pack.md)) provision the files + region/zone values; the hide logic is [DIH-3](DIH-3_module-flags-frontend.md)/[DIH-7](DIH-7_client-data.md). (`REGION_OPTIONS = []` at `frontend/src/static/config.js:358-361` is a separate, now-unused frontend list.)

### Issue triage (all seven screenshots)

| # | Screenshot | Class | Owner / fix |
|---|---|---|---|
| 1 | empty agro-ecological zones & regions | **data** | provision `source/*.topojson` + seed `Administration.region`/`.zone` (D-5); hide grouping when its data is absent — [DIH-4](DIH-4_country-pack.md), hide logic [DIH-3](DIH-3_module-flags-frontend.md) |
| 2 | home map shows every layer tab by default | **data** | filter `LAYERS` by each builder's existing empty-check; drop `esi` (D-4) — [DIH-3](DIH-3_module-flags-frontend.md)/[DIH-7](DIH-7_client-data.md) |
| 5 | profile menu "Activity Library" ungated (404) | **module** | gate the menu item by `useModule("activity")` — [DIH-3](DIH-3_module-flags-frontend.md) |
| — | Detailed-insights sub-tabs (weather explorer, IKS) | **module** | ✅ **verified correct** — `InsightsShell.js:23-71` tags weather/iks/datasets/risk_level tabs with their flag and filters by `useModule`; subroutes 404'd. Shows only when the module is enabled (or `modules` unset = all-on). Not a gap. |
| 7 | hard-coded Eswatini org logos | **branding** | per-instance logos via country pack — [DIH-4](DIH-4_country-pack.md) / [MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md) |
| 6 | "About" text | ✅ **resolved** | keep hard-coded (OQ-D) — the generic About is already country-agnostic; `name`/`admin_label`/TWG orgs come from `appConfig`. No config plumbing; optional REFF structural alignment (`static/about/*`). |
| 3 | feedback-bar button style | cosmetic | tracked UI fix (`FeedbackSection`) — not module work |
| 4 | dashboard container misaligned | cosmetic | tracked UI fix (dashboard layout container) — not module work |

Logos (7) and cosmetics (3, 4) are logged here for traceability; they are **not DIH-2 scope** — logos are [DIH-4](DIH-4_country-pack.md)/[MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md), cosmetics are ordinary UI fixes. About text (6) is resolved: it stays hard-coded (OQ-D) — the generic copy is already country-agnostic.

## 2. Scope

**The gating mechanism only**, shipped against today's generic repo:
- `DIH_MODULES` env + `module_enabled()` helper,
- the conditional URL-include pattern (first used by `geonode`, DIH-1),
- the cross-module dependency check,
- the `CoreOnlyTestCase` harness.

**Not in scope:** guarding the call sites in the porting-contract table (each app's port does that, using this helper), the per-surface UX of a disabled module (weather-off = DIH-10 Phase C / frontend flags = DIH-3), and the module list/matrix (EPIC-1 section 6).

## 3. Approach + files

**Ships in DIH-2 (generic repo today):**
- `DIH_MODULES` comma-separated env var, read in `settings.py` with the repo's `environ.get` style; unset = all on. One `module_enabled(name)` helper in `app/backend/utils/modules.py`.
- Conditional include in `drought_map_hub/urls.py`: an optional app's urls are included only when `module_enabled(...)` → a disabled module 404s (no attack surface). The pattern ships now; its first live use is `geonode` (DIH-1).
- Cross-module dependency check at startup: `risk_level` on + `indicators` off → `ImproperlyConfigured`. The rule ships now (inert until those apps exist).
- A `CoreOnlyTestCase` base (`override_settings(DIH_MODULES=[])`) as the shared gate harness; its assertions grow as each surface is ported.

**Contract each optional-app port follows (not DIH-2):**
- Register the app's flag, gate its urls via the include pattern, and guard its core call sites (porting-contract table) behind `if module_enabled(...)` with a **local import** (D-3) — no registry.
- Add the app's `job.sh` fetchers behind the flag; fix the `v1_weather` stale comment on that port.

## 4. Decisions (EPIC-1 Decision Log)

- **D-2**: a disabled module stays in `INSTALLED_APPS`, just not wired (every optional app has an FK to `Administration`; uninstalling breaks migrations).
- **D-3**: core call sites guard with a local import, they do not plug into a registry (one implementation per slot — a registry would be abstraction for its own sake).
- **Mechanism-now, guards-with-port** (this task): because the generic repo has no optional apps yet, DIH-2 ships only the switch; each port wires itself through it.
- **D-4: visibility = module-enabled ∧ data-available** (section 1a). A surface (map layer, zone grouping, overview metric, menu item) is shown only when its module is on **and** the client supplied the backing data; otherwise it is absent, not an empty frame. Extends DIH-3's "absent, not empty" from module-presence to data-presence. The per-surface filter lives where the surface is built — not in a new abstraction. For most map layers the gate is pure **data-presence**: each `map_layers` builder already returns `empty_layer` when it has no data, so the fix wires `LAYERS` to that existing check — no new config. The one exception is `precipitation`, which **also** gates on the `weather` module (OQ-B) — it is weather-derived, so a deployment with weather off hides the rainfall layer even if a CHIRPS file exists. `esi` is dropped regardless.
- **D-5: regions/agro-eco are driven by admin-unit fields + static geometry, not a setup upload.** The groupings come from `Administration.region`/`.zone` (seeded per admin unit) joined to static `source/*.topojson` geometry (`REGION_TOPOJSON`/`AGRO_WGS84_TOPOJSON`), both already wired in the backend. Provisioning = seed the fields + drop the topojson files (country pack, DIH-4); **no `SiteConfig.zones` field and no wizard GeoJSON upload.** Absent data → the `regions`/`agro-eco` map tab and the breakdown grouping are hidden. (Corrects the earlier assumption that these needed a setup upload.)

## Implementation steps

1. Read `DIH_MODULES` in `settings.py` (`environ.get`, comma-separated, unset = all on). → verify: parses a list; unset → everything enabled.
2. `module_enabled(name)` in `app/backend/utils/modules.py`. → verify: unit test across unset / listed / omitted.
3. Conditional-include helper in `drought_map_hub/urls.py` (an optional app's urls are wired only when enabled). → verify: the first live consumer (`geonode`, DIH-1) 404s when off, routes when on.
4. Startup dependency check: `risk_level` on + `indicators` off → `ImproperlyConfigured`. → verify: a settings test raises it.
5. `CoreOnlyTestCase` base (`override_settings(DIH_MODULES=[])`). → verify: full suite green; the base is importable by other apps' tests.

**Verify (goal-driven):** unit-test `module_enabled()`; a `CoreOnlyTestCase` asserting `geonode` routes 404 with the core suite green; a settings test for the `risk_level`-without-`indicators` guard.

## User acceptance criteria

- As an **operator** onboarding a country, I enable only the modules it needs via `DIH_MODULES`; a disabled feature is simply absent (its routes 404, its jobs don't run), never a broken or empty screen.
- Leaving `DIH_MODULES` unset keeps an existing deployment (Eswatini) behaving exactly as before.

## 5. Technical acceptance criteria

**Now (DIH-2):**
- [ ] `DIH_MODULES` defaults to all-on (no change to any existing `.env`).
- [ ] `module_enabled("x")` → true when the var is unset or lists `x`; false when the var is set and omits `x`.
- [ ] Conditional URL include works end-to-end on the first consumer: `geonode` off → `/api/v1/geonode/*` 404; on → routed (shared with DIH-1).
- [ ] `risk_level` on + `indicators` off → `ImproperlyConfigured` at startup (rule present before those apps land).
- [ ] `CoreOnlyTestCase` harness exists; the full suite passes (nothing to gate yet beyond `geonode`).

**Per-port (owned + verified by each app's porting task, listed here as the contract):**
- [ ] As a surface lands, its CoreOnly assertion is added: reviewer map `confidence: null` + `confidence_enabled: false` (weather), brief builds without IKS/risk blocks (iks/risk), national overview loads, weather/IKS/risk URLs 404, `config.js` lists no modules (DIH-3).

**Visibility gaps found in porting (section 1a; D-4/D-5):**
- [ ] The overview service filters `LAYERS` by each `map_layers` builder's existing empty-check; with only drought data the home map shows one tab, not seven, and `esi` is dropped until per-indicator ESI exists (issue 2).
- [ ] `BreakdownByZones` renders a grouping only when it has data (`Administration.region`/`.zone` seeded + geometry present); none → the section is hidden, never empty piecharts (issue 1).
- [ ] `Administration.region`/`.zone` and the `source/*.topojson` geometry are provisioned by the country pack — no `SiteConfig.zones`/wizard upload (D-5; DIH-4).
- [ ] The profile dropdown's "Activity Library" is gated by `useModule("activity")` — absent when off, not a 404 (issue 5).
- [ ] Branding (org logos, About copy) comes from per-instance config, not hard-coded Eswatini (issues 6–7; DIH-4/MT-7).

**Verify by (goal-driven):** unit-test `module_enabled()` across unset/listed/omitted; a `CoreOnlyTestCase` with `override_settings(DIH_MODULES=[])` asserting `geonode` routes 404 and the core suite is green; a settings test that `risk_level`-without-`indicators` raises `ImproperlyConfigured`.

## 6. Dependencies / hand-offs

- First consumer: [DIH-1](DIH-1_v1-geonode-optional-app.md) (`geonode` gate). Subsequently every optional-app port uses the helper + include pattern and adds its own guards + CoreOnly assertions.
- Feeds [DIH-3](DIH-3_module-flags-frontend.md) (config flags) and DIH-9's wizard precedence (`effective = DIH_MODULES_allows ∧ wizard`).

## 7. References

- [EPIC-1](README.md) section 1 (coupling), section 5 D-2/D-3, section 6 (matrix), section 9 (CoreOnly + leak check).
- Generic repo today: `app/backend/drought_map_hub/urls.py` (static core includes), `app/backend/utils/` (helper home), `app/backend/job.sh` (`check_overdue_reviews` only).
- Porting issues (section 1a): screenshots in [`issues/`](issues/); gap sites — `app/backend/api/v1/v1_insights/constants.py` (`LAYERS`) + `services.py:772`, `app/frontend/src/components/NationalOverview/DroughtMapSection.js` (`mapData.layers`) + `BreakdownByZones.js` (`GROUPING_OPTIONS`), `app/frontend/src/lib/helper.js` (`getProfileDropdownItems`), `app/frontend/src/components/Navbar.js` (public menu, already gated), `app/frontend/src/app/about/page.js` (branding).
- Data sources (builders self-degrade to empty): `app/backend/api/v1/v1_insights/map_layers.py` (`BUILDERS` — `build_population`/`build_land_use` read `Indicator` columns, `build_precipitation` reads the CHIRPS sidecar, **`build_esi` is always empty**, `build_regions`/`build_agro_eco` read `Administration.region`/`.zone`), `v1_insights/views.py:201-250` (region/agro-eco geometry from `source/*.topojson`, 404 when absent), `app/backend/api/v1/v1_publication/models.py:18-19` (`Administration.region`/`.zone`).
- Related owners: [DIH-3](DIH-3_module-flags-frontend.md) (frontend flags/gating), [DIH-4](DIH-4_country-pack.md) (admin `region`/`zone` seeding + `source/*.topojson` + branding), [DIH-7](DIH-7_client-data.md) (data-availability pattern), [MT-7](../3-multi-tenancy/MT-7_per-tenant-branding-config.md) (per-tenant branding). (DIH-9/setup is **not** involved — zones are admin data, not a wizard upload; see D-5.)
