# DIH-10 — v2 UI surface port · execution plan

**Status**: ✅ Implemented — Phases A–E done (2026-12-07). Author: Iwan Firmawan (with Claude), 2026-11-30.
**Scope**: file-by-file breakdown for porting the Eswatini v2 UI into `app/frontend`, phase by phase (A→E), reconciled with the hub's *as-built* theming/module/label infra.
**Parent**: [DIH-10](DIH-10_v2-ui-surface-port.md). Do not restate its ACs — this is the how.

---

## 0. Ground truth (verified 2026-11-30)

**Reference source (port *from*)** — present locally, read-only:
`/home/iwan/Akvo/eswatini-droughtmap-hub/frontend/src` (`REF/` below).
- `REF/static/`: `tokens.js`, `ant-theme.js`, `cw-theme.js`, `citizen-weather.js`, `poly-styles.js`, `config/`.
- `REF/components/`: shell (`AppShell`, `PageHeader`, `Navbar`, `Footer`, `TabButtons`, `ContentSection`, `SectionLine`, `FeatureItem`, `ZoneBreakdown`, `LogoSection`), `DS/` (`MetricCard`, `SectorBadge`, `ConfidenceBadge`, `DroughtScore`, `ReviewerAvatar`), `NationalOverview/`, `Insights/` (`CdiTab`, `WeatherTab`, `IksTab`, `RiskLevel`, `InkhundlaHeader`, `TabLoader`), `Review/`, `Validation/`, `BriefBuilder/`, `CitizenWeather/`, `ActivityLibrary/`, `Charts/`.
- `REF/app/`: `/`, `about`, `brief-builder`, `detailed-insights`, `feedback`, `login`, `methodology`, `forgot/reset-password`, `unauthorized`.

**Target (port *into*)** — `app/frontend/src` (`HUB/` below):
- `HUB/components/`: basic set only — `Navbar`, `Footer`, `DashboardLayout`, `LogoSection`, `ComparisonSlider`, `ReviewList`, `ValidationTable`, `SelectDate`, `TinyEditor`, `Can`, `Icons`, `Buttons/`, `Forms/`, `Map/`, `Modals/`, `PasswordInput/`. **No `DS/`, no `AppShell`/`PageHeader`/`TabButtons`, no `tokens.js`.**
- `HUB/app/`: `/`, `about`, `browse`, `compare`, `publications`, `reviews`, `settings`, `setup`, `profile`, `feedback`, `unauthorized`.

**As-built theming/module/label (must reconcile with — NOT the doc's superseded design):**
- Colour is a **named preset**, not `primary_color`: `THEME_PRESETS` + `resolveTheme()` in `HUB/static/config.js` + `HUB/lib/helper.js`; stored as `SiteConfig.theme`. `HUB/app/layout.js` sets `--primary-color` / `--primary-foreground` / `--primary-active` on `<body>`, feeds AntD `ConfigProvider` (`colorPrimary`/`colorLink`/Tabs ink), and `tailwind.config.js` maps `colors.primary = var(--primary-color)`.
- Modules are **env-only** (`DIH_MODULES`), read-only via `appConfig.modules`; gate with `useModule("weather")` (`HUB/lib/useModule.js`).
- Admin-unit label via `useAdminLabel()` / `ADMIN_LABEL_DEFAULT` (`HUB/lib/useAdminLabel.js`).
- Logos: `appConfig.organizations[]`, host entry = `is_host`.

**Stack parity:** both are Next.js App Router + React 18 + AntD + Tailwind + Sass + Leaflet/react-leaflet + ECharts. Port is like-for-like; no framework migration.

---

## 1. The one decision that gates Phase A — theming reconciliation

**Requirement (user, 2026-11-30):** the colour theme chosen in the **setup wizard** must be the theme that applies across the ported v2 design / UI. So the wizard is the single source of the brand colour — the port consumes it, it does not carry its own hardcoded palette.

**The live chain this port must feed into (verified):**
`app/setup/step-1/page.js:366` "Brand theme" radio over `THEME_PRESETS` → `formData.theme` (:58) → `SiteConfig.theme` → `resolveTheme(appConfig.theme)` (`lib/helper.js:97`) → `--primary-color` / `--primary-foreground` / `--primary-active` on `<body>` (`app/layout.js:29,34-36`) + AntD `ConfigProvider` + Tailwind `colors.primary`.

`REF/static/tokens.js` instead hardcodes a **full brand ramp** off `primary: #3E5EB9` (`dark/muted/light/tint/p100`, nav/button hover/active). Porting it verbatim would ignore the wizard theme and reintroduce a hardcoded `#3E5EB9` ramp (breaks the CI leak gate, DIH-10 section 6).

**Decision — R1 (locked): the wizard preset drives the ported design system's brand colour.**
- Port `REF/static/tokens.js` → `HUB/static/tokens.js`, but every **brand-ramp** slot is indirected to the runtime vars (`var(--primary-*)` for CSS/Tailwind consumers; imported token for JS chart options). The literal `#3E5EB9` lives **only** as the Ocean-Blue entry in `THEME_PRESETS` (the allow-listed home). Non-brand tokens (text greys, spacing, radii, shadows) port as static values — they are not per-client.
- **Extend the wizard's preset model** so the ramp the DS needs is part of each theme: add `dark`, `muted`, `light`, `tint` (+ `navHover`, `primaryActive`) to each `THEME_PRESETS` entry (`HUB/static/config.js`), and have `resolveTheme()` emit them as `--primary-dark` etc. in `app/layout.js`. `resolveTheme` currently emits only 3 vars — Phase A widens it. The wizard UI already lets the user pick the preset; no new wizard field is required unless the design team wants per-client ramp overrides (then add them to the step-1 form the same way `theme` is captured).
- Net: a user who picks "Ocean Blue" in the wizard reproduces Eswatini exactly; any other preset recolours the **entire** v2 surface (shell, DS, charts, maps, sub-apps) with no code change. Every ported component reads `var(--primary-*)` / `token.*` / `colors.primary`, never a brand literal.

**Alternatives considered & rejected:** R2 derive the ramp from `--primary-color` at runtime (`color-mix()`/JS) — fewer preset fields but less designer control; viable later if presets proliferate. R3 keep a static `tokens.js` ramp and only swap `primary` — simplest but non-Ocean-Blue presets look half-themed; **rejected** (violates the user requirement that the wizard theme apply across the design).

> This is the crux of Phase A; everything downstream consumes it. R1 is fixed by the user requirement — the wizard theme is the single source.

---

## 2. Cross-cutting rules (every ported component, every phase)

Applied as each file lands — enforced by the leak gate (section below):

| Concern | Do | Not |
|---|---|---|
| Brand colour | `var(--primary-*)` (CSS / ECharts HTML-string tooltips) or imported `token` (JS chart option objects) | any `#3E5EB9` literal outside `THEME_PRESETS`/tokens default |
| Admin label | `useAdminLabel().one/.many` | hardcoded `Inkhundla`/`Tinkhundla` |
| Module gating | `useModule("weather"\|"iks"\|…)` → render/route or 404 | always-on assumptions |
| Logos | `appConfig.organizations[]` host entry | `public/images/logo-*` |
| Identifiers | keep component/var names (`InkhundlaHeader` stays) | renaming code identifiers (D-4: copy only) |

Resolve DIH-10 OQ-2 (locked): `var(--primary-color)` for CSS/HTML-string, imported token for JS option objects. Remove the rogue second `<ConfigProvider>` in `IksTab` during its port.

---

## 3. Phases — file-by-file

Each phase is an independently shippable ≤8h slice; "done" only when its verify gates (section 4) pass. `REF/` → `HUB/` paths are the port map.

### Phase A — shell + design system + tokens (~8h, core)
Foundation; everything else reuses it. **Depends on the section 1 decision.**
1. `REF/static/tokens.js` → `HUB/static/tokens.js` (CommonJS; brand slots per section 1-R1). Wire `tailwind.config.js` `require("./src/static/tokens")`; fold `REF/static/ant-theme.js` into the existing `ConfigProvider` in `HUB/app/layout.js` (merge, don't replace — keep preset `--primary-*`).
2. `REF/components/DS/*` → `HUB/components/DS/` (`MetricCard`, `SectorBadge`, `ConfidenceBadge`, `DroughtScore`, `ReviewerAvatar`, `index.js`). Swap brand literals → token/var.
3. Shell: `AppShell`, `PageHeader`, `TabButtons`, `ContentSection`, `SectionLine`, `FeatureItem` → `HUB/components/`. **Reconcile** with existing `Navbar`/`Footer`/`DashboardLayout` (adopt v2 `AppShell` as the layout; fold `DashboardLayout` callers over or keep as a thin wrapper).
4. Lock ECharts/Leaflet colour pattern (OQ-2) in one shared helper.
- **Verify:** DS + shell render under AntD; Ocean-Blue preset matches reference spot-check; switching preset recolours; `yarn lint` + `yarn prettier` + `jest` green; leak grep clean. New jest snapshots for DS primitives (themed colour).
- ✅ **Status (2026-12-03): done, with two decisions.** Ported: `tokens.js`, `ant-theme.js`, the `--primary-*` ramp in `layout.js`; DS `MetricCard`/`ReviewerAvatar`/`DroughtScore`/`ConfidenceBadge`; shell `PageHeader`/`TabButtons`/`ContentSection`/`SectionLine`/`FeatureItem`. Leak gate (`app/frontend/leak-gate.sh`, wired into `test.sh`) is green and negative-tested; DS snapshots added (MetricCard, DroughtScore, ConfidenceBadge; `ReviewerAvatar` omitted — AntD Avatar crashes jsdom's ResizeObserver, covered by the surface tests).
  - **D-A1 `AppShell` not ported (decision):** REF's `AppShell` is the *public* shell (Navbar + LogoSection + Footer); the hub already ships that (`Navbar` on public pages) plus `DashboardLayout` for the *authenticated* shell — both themed and verified. Adopting `AppShell` would duplicate the public shell and churn verified pages for no functional gain, so the hub's split supersedes it. Resolves the section-5 `DashboardLayout` reconciliation.
  - **D-A2 `SectorBadge` moves to Phase D:** it needs `SECTOR_STYLES`/`SECTOR_CARD_ICONS` config and its only consumers are Insights (sectors / response-activities). Lands with Phase D alongside that config, per the DS/index.js note.

### Phase B — public surfaces (~6h, core)
`HUB/app/page.js` (landing), `browse/`, `compare/`, `iframe/` map.
- ✅ **DIH-5 map framing done** (2026-11-30): `CDIMap.js` zoom/minZoom literals → world-generic named defaults (`DEFAULT_ZOOM=5`, `DEFAULT_MIN_ZOOM=2`, prop-overridable); `fitBounds` + `map_center` frame the view; `DEFAULT_CENTER=[0,0]` kept only as a generic pre-load fallback.
- ⚠️ **Dependency found — the landing page is gated on Phase D.** The REF landing (`REF/app/page.js`) is not a simple public page: it is the **National Overview / Insights dashboard** (`HeroSection`, `BreakdownByZones`, `DroughtMapSection`, `ResponseActivities` from `REF/components/NationalOverview/`), backed by `/insights/*` endpoints (hero, zones, metrics, response-activities, map-data) that **do not exist in the hub backend** — they arrive with Phase D (+ weather/IKS backends). So the landing-page v2 redesign **moves to Phase D**; the hub keeps its current backend-available landing (latest CDI map + narrative) until then.
- **Portable now (no Insights backend):** `browse/`, `compare/`, `iframe/` map and a v2 `PageHeader` on landing/browse — these need only the shell + Phase A components.
- **Verify (surfaces):** this is a *visual* redesign — do it with a browser/screenshot smoke check (webapp-testing), not structural-only; plus lint/jest green, leak clean, and a non-Eswatini fixture recolours correctly.
- ✅ **Status (2026-12-04): done.** `browse/`, `compare/`, `iframe/` map ported; FeedbackSection un-hardcoded from Eswatini; the v2 landing moved to Phase D as predicted. Browser-verified on a live Namibia instance.
- ✅ **Nav menu (2026-12-07):** the v2 primary nav was ported into `HUB/components/Navbar.js` + `PUBLIC_MENU_ITEMS` (`static/config.js`) — `authenticated`/`align` filtering plus `module`-gating via `useModule` (Detailed insights → `insights`, Activity Library → `activity`), so a disabled-module destination is absent from the menu, not a dead link. Each public page carries its own `<Navbar>` (D-A1), including the `/detailed-insights` layout.

### Phase C — review / validation redesign + weather-off contract (~8h)
Port `REF/components/Review/*`, `REF/components/Validation/*` and reconcile with existing `HUB/components/ReviewList.js`, `ValidationTable.js`, `Map/ReviewerMap.js`, `Map/ValidationMap.js`. Admin-label from config (DIH-6, already wired — reuse). **Weather-off (frontend half, D-5):** introduce the review surface *already gated* — `useModule("weather")` false ⇒ progress-only map, no Confidence/Progress toggle, no bulk-accept banner, no empty-confidence state.
- **Backend dependency:** the API contract `confidence: null` + `meta.confidence_enabled: false` is owned by the **`v1_weather` port** (not yet done). Until then, the frontend must treat *absence* of confidence as weather-off and default to progress-only. Flag: full Phase-C verification needs the `v1_weather` backend.
- **Verify:** weather-off renders progress-only against a module-off fixture; configured admin label renders; lint/jest green.
- ✅ **Status (2026-12-04): done.** Backend `v1_publication/review/` + `validation/` ported with the weather-off contract (`module_enabled("weather")` → `confidence:null` + `meta.confidence_enabled:false`; `tests_review_confidence_contract` 4/4). Frontend review queue (`/reviews/[id]`, single `ReviewQueue` with query-state — diverges from REF's `[administrationId]` drill-down by design) and validation queue (`/validations/[id]`, admin-only via middleware), confidence gated by `useModule("weather")`. TWG = `SystemUser.organization`. Browser-verified on the Namibia instance.
- 🔧 **Update (2026-12-16): `meta.confidence_enabled` is now availability-based, not module-only.** It is derived from `confidence_available(publication)` (= `_publication_scores(...) is not None`), so it is false when the weather module is on but the score backend cannot run (the generic hub has no per-indicator component rasters until Phase D) — the Confidence column/readout is then hidden rather than rendered full of dashes. Added to the validation stats meta (`ValidationMetaSerializer`) too; both the validation queue and decision pages gate on data (`meta.confidence_enabled` / the row's `confidence_band`), matching the review surface. `tests_review_confidence_contract`: the weather-on-without-rasters case now asserts `confidence_enabled` false.

### Phase D — Insights (~8h)
`REF/components/NationalOverview/*` (core: Hero, DroughtMapSection, BreakdownByZones, MetricCard, Mini{Bar,Donut}Chart, OverviewMap, LayerMap, ResponseActivities) + `REF/components/Insights/{CdiTab, TabLoader, InkhundlaHeader}` (core) and the **gated** tabs `WeatherTab` (`weather`), `IksTab` (`iks`), `RiskLevel` (`risk_level`). **Also lands DIH-7 section 8b**: the generic **"Other data" datasets tab** (reads the `v1_datasets` read-only API) as a core Insights tab. Needs a new Insights host route (e.g. `HUB/app/detailed-insights/page.js`).
- **Verify:** a gated tab is absent when its module is off, present when on; "Other data" tab lists dataset values from the API; charts recolour; lint/jest green.
- ✅ **Status (2026-12-04): done.** `/detailed-insights` route (`InsightsShell` + `InsightsContextProvider` + `useModule`-gated tab row); tabs ported: CDI Explorer (core, index), Weather (`weather`), IKS (`iks`), Other data (`datasets`), Risk Level (`risk_level`, signed-in only). National Overview landing (`app/page.js`, gated on `insights`; legacy landing kept as `LegacyHome.js`). `akvo-charts` (ECharts) is not SSR-safe → every chart loaded via `dynamic(ssr:false)`. **Degradations (by design):** hub keeps one combined `Raster` per publication (no per-indicator rasters) → CDI cards/series and the ESI map layer degrade to empty; D-class history works off `validated_values`; metrics cards empty on the pre-existing `v1_weather.topo` coupling; response-activities null until activity data is seeded.

### Phase E — optional sub-apps (~8h, all gated)
`REF/components/ActivityLibrary/*`, `REF/components/BriefBuilder/*` + `HUB/app/brief-builder/page.js`, `REF/components/CitizenWeather/*` + `REF/static/{cw-theme.js, citizen-weather.js}`. Citizen-Weather driven by the same resolved `--primary-color` (port `cw-theme.js` to read the var). Port only modules a client adopts (OQ-1 deferred: decide sub-app-vs-shell when `weather` is adopted).
- **Verify:** each present only with its module flag; citizen-weather recolours from the resolved colour; lint/jest green.
- ✅ **Status (2026-12-04): done.** ActivityLibrary (`/activity-library`, `activity`) and BriefBuilder (`/brief-builder`) ported; CitizenWeather observer + admin surfaces (`cw-theme` reads `--primary-*`) plus the **observer magic-link backend** (`auth/observer/request-link` + `verify-link`, `CSLinkThrottle`, `notify_cs_magic_link`/`_cs_link_token` with `CS_LINK_SALT`; 9 tests). SystemUser CS fields + `JobTypes.cs_reminder/cs_magic_link`. Backends `v1_activity` + `v1_insights` + `v1_publication/brief/` registered and `module_enabled`-gated.

---

## 4. Verify gates (this track — structural + theming; Playwright parity deferred)

Per the agreed verification level, each phase's definition of done:
1. **Renders + themes:** ported components mount under AntD; recolour when the preset/`--primary-color` changes; Ocean-Blue reproduces the reference on a spot-check (manual/browser, not pixel-diff).
2. **Gated:** disabled-module surfaces are absent (route 404 / hidden), not empty shells — checked against a `DIH_MODULES`-subset fixture.
3. **Quality:** `yarn lint` + `yarn prettier --check` + `jest` green; new jest snapshot(s) for the phase's key component(s).
4. **Leak gate (CI, add in Phase A):** ✅ landed as `app/frontend/leak-gate.sh` (run from `test.sh`). Grep fails on `#3E5EB9` and `Eswatini|Inkhundla|Tinkhundla` in ported user-visible strings (allow-list: `tokens.js`, `static/config.js` presets, `*.test.js`/`__tests__/`, comment lines). Negative-tested.

**Deferred to a dedicated follow-up:** Playwright screenshot-diff parity vs `cdie.ndrma.org.sz` (DIH-10 section 6 gate 2) and the genericity end-to-end screenshot run (gate 3). Track as "DIH-10 parity verification".

---

## 5. Sequencing, risks, open items

- **Order:** A → (B ∥ C) → D → E. A blocks all; D needs B+C; E last.
- **R1 theming decision** (section 1) is **locked** (user requirement: the wizard-selected theme drives the whole v2 design). Phase A executes it: indirect `tokens.js` brand slots to `--primary-*`, extend `THEME_PRESETS` + `resolveTheme()` with the ramp. No hardcoded brand palette enters the design system.
- **Phase C is backend-coupled:** the weather-off API contract lives in the unported `v1_weather` module. Phase C ships the frontend gating now; its full verification waits on that backend (or a stub).
- **Phase D depends on DIH-7 section 8b** host — the datasets "Other data" tab is the first concrete Insights consumer; confirm the `v1_datasets` API shape (`/datasets/{key}`, `/periods`) is stable (it is, PR #27).
- **WS-3 note:** per DIH-10's multi-tenancy banner, config source will later move from the `appConfig` cookie to host-keyed `tenant-info` (MT-7). Keep colour/label/logo/`features` reads behind the existing hooks (`useAdminLabel`/`useModule`/`appConfig`) so the source swap is a one-point change, not a per-component rewrite.
- **`DashboardLayout` reconciliation** (Phase A): ✅ resolved (D-A1) — keep the hub's split (`Navbar` public + `DashboardLayout` auth); `AppShell` not adopted.

## 6. Not in scope here
Backend module ports (`v1_weather`, `v1_iks`, `v1_indicators`, `v1_risk_level`), DIH-4 country pack (blocked on MT-1), and Playwright parity tooling. Each is its own task.
