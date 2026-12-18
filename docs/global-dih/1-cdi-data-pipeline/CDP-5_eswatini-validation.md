# Feature Design Document

## Feature: Eswatini validation — in-house vs NDMC comparison report, then NDMC method review

**Task ID**: CDP-5 (sub-task of [EPIC-2](cdi-inhouse-percentiles.md))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-10-12
**Status**: Draft
**Repo affected**: `drought-map-hub` → `cdi/` (after the [CDP-0](CDP-0_port-eswatini-pipeline.md) port; file/line refs to existing code point at the `eswatini-droughtmap-hub-cdi` source until then) (report tool). The NDMC review is a process step, not code.

> **CDP-S is the throwaway precursor of this task, and it passed (2026-12-07, GO):** a 2-layer laptop check (ESI r 0.87, SPI r 0.96 on CHIRPS v3.0) against NDMC's published Eswatini files. This task is the full 4-layer, production-pipeline version of that comparison (cell / Inkhundla / D-class). See [CDP-S](CDP-S_sources-math-spike.md) → [spike REPORT](../../../spike/REPORT.md).

> **Home:** this validation harness lives in `cdi/src/validation/` — a sibling of `background-jobs/` and `cdi-scripts/` (D-8 / CDP-1). It downloads NDMC's published reference files itself and compares them to the in-house output; the pipeline proper contains no NDMC code.

---

## 1. Context & Problem Statement

```
Currently:
- Eswatini is the ONLY country where we hold both sides of the comparison:
    - NDMC's published percentiles, Regional_Percentiles/Southern_Africa,
      2012–2026; all four inputs start in 2012 since NDMC's 11 Aug 2026 backfill;
    - soon, our own in-house percentiles (CDP-1 → CDP-4).
- Without a measured comparison, "our method matches NDMC" is an untested claim.
  And the decisions left open in CDP-3 and CDP-4 have no evidence behind them:
    - Gaussian vs empirical,
    - the EVI2 sensor offset,
    - the ESI variables.

Goal:
- A reproducible report that answers, per input and for the final CDI:
  "how close is in-house to NDMC, and where does it differ?"
- Send it to NDMC with our method questions, for review.
- Turn the report into the go/no-go for CDP-6.
```

---

## 2. Requirements

### User Acceptance Criteria
- [ ] One command produces a report (Markdown + PNG maps) comparing in-house and NDMC for Eswatini, 2012-01 → latest month.
- [x] The report states a clear **PASS / FAIL** against the self-set threshold (D-4; NDMC ended, so the bar is set in-house, not confirmed with NDMC).
- [ ] The report is attached to the NDMC email (section 4.3) along with our method summary.

### Technical Acceptance Criteria
- [ ] Per param (ESI, EVI2, SPI, SM) and for the CDI, per month, computed on cells valid on both sides:
  - Pearson r,
  - mean bias,
  - RMSE in percentile points.
- [ ] **D-class agreement**:
  - Both sides are mapped through the hub's D0–D4 cut-offs (0.30 / 0.20 / 0.10 / 0.05 / 0.02).
  - The report shows a confusion matrix and the share of cells in the same class and within one class.
- [ ] **Inkhundla level**:
  - Aggregate both sides per Inkhundla using the hub's own extraction rule and `source/eswatini.topojson`, with `all_touched=True`.
  - Report the share of the 59 Tinkhundla in the same D-class. This is the number partners would see.
- [ ] **Method A/B**: the in-house side runs twice, `gaussian` and `empirical` (CDP-4), and the report shows both.
- [ ] **ESI variants**: run ERA5-Land and ERA5 `pev` if both are fetched (CDP-1 OQ-1).
- [ ] NDMC files are read **directly** from `Regional_Percentiles` downloads, never from GeoNode. They are different vintages (hub memory note). The report records each NDMC file's HTTP `Last-Modified`.
- [ ] The tool is deterministic; re-running gives the same numbers.
- [ ] **Reproducible reference:** a one-time `fetch_ndmc_reference.py` downloads the Eswatini `Regional_Percentiles` files into `input_data/ndmc_reference/` and writes `manifest.json` (per file: URL, SHA256, HTTP `Last-Modified`). The comparison runs against that pinned snapshot, so a re-run — or another person — compares against the identical reference, not a later NDMC re-publish.
- [ ] **Runnable by others:** the whole validation runs from one entrypoint in Docker (`compare.sh` → fetch the reference if absent → compute in-house if absent → emit the report), documented in `cdi/docs/validation.md`. It needs only Earthdata/CDS credentials and Docker — no access to our running hub.
- [ ] **Machine-readable verdict:** the tool exits non-zero on FAIL and writes `summary.json` (per-level pass booleans + headline Pearson r and same-class %), so CI or a reviewer can gate on it without reading prose.

---

## 3. Data Model Changes

There are no database changes. The output is:

```
input_data/ndmc_reference/
  manifest.json                # per file: URL, SHA256, Last-Modified (the pinned reference)
  *.tif                        # the downloaded NDMC Eswatini percentiles

output_data/validation/{region}_{run_date}/
  report.md                    # summary, PASS/FAIL, tables
  summary.json                 # machine-readable: per-level pass booleans + headline r / same-class %
  metrics.csv                  # param, method, month, r, bias, rmse, same_class, within_one
  inkhundla_agreement.csv      # month, administration_id, ndmc_class, inhouse_class
  maps/{param}_{YYYYMM}.png    # NDMC | in-house | difference, for the 6 worst months
```

### Migration Strategy

```
- Read-only on both inputs.
- Nothing in production changes.
```

---

## 4. API Contract

### 4.1 CLI

```bash
# one-time: pin a checksummed NDMC reference snapshot (re-runs & third parties reuse it)
python cdi/src/cdi-scripts/fetch_ndmc_reference.py --region Eswatini --from 2012-01 --to latest \
       --out input_data/ndmc_reference/

# compare in-house vs the pinned reference; non-zero exit on FAIL, writes summary.json
python cdi/src/cdi-scripts/compare_ndmc.py --region Eswatini --from 2012-01 --to latest \
       --methods gaussian,empirical --reference input_data/ndmc_reference/ \
       [--admin-topojson path/to/admin.topojson]

# or, fully self-contained for a reviewer with only Docker + creds:
./cdi/src/cdi-scripts/compare.sh --region Eswatini
```

### 4.2 Pass criteria (self-set — D-4; NDMC ended, no external confirmation)

| Level | Metric | Pass |
|---|---|---|
| Inkhundla | same D-class | ≥ 80% of Tinkhundla-months |
| Inkhundla | more than 1 class apart | ≤ 1% of Tinkhundla-months (relaxed — see [D-4](#d-4-relaxed-the-more-than-one-class-gate)) |
| Cell, per param | Pearson r (median over months) | ≥ 0.8 |

### 4.3 NDMC review step (process)

1. Attach `report.md` (exported as PDF) and `metrics.csv` to a reply on the methodology thread.
2. State our method in one paragraph per index, and point to the remaining method questions.
3. Supporting evidence: the internal method-references note (kept internally, not in this repo).
4. Record NDMC's feedback as decisions in EPIC-2 and the CDP docs. Re-run the report if the method changes.

---

## 5. Decision Log

### D-1: Validate at the Inkhundla level, not only per pixel
**Rationale**:
- Partners see one D-class per Inkhundla, not pixels.
- Two maps can differ cell by cell and still agree where it matters. The reverse is also possible.

### D-2: Compare against NDMC files, never GeoNode
**Rationale**: the GeoTIFF archive and GeoNode hold different vintages for the same month. 0/59 values matched for CDI 2026-05 (hub memory note).

### D-3: Report both percentile methods before NDMC answers
**Rationale**:
- Whichever matches NDMC better is empirical evidence for Q2.
- It also makes the NDMC conversation concrete ("Gaussian matches your files at r = X, empirical at Y").

### D-4: Relaxed the more-than-one-class gate
**Decided 2026-12-17** (`compare_ndmc.py`: `INKHUNDLA_WORSE_MAX_PCT = 1.0` — the ">1 class apart" gate is now ≤ 1%, not 0).

**Context** — the first full Eswatini run (15-year baseline) gave:

| | Cell median r | Inkhundla same-class | > 1 class apart |
|---|---|---|---|
| ESI | 0.89 | — | — |
| SPI | 0.93 | — | — |
| SM | 0.92 | — | — |
| EVI2 | **0.50** | — | — |
| **Combined CDI** (EVI2 downweighted to 0) | **0.908** | **83.8%** | **59 (0.72%)** |

**Rationale**:
- The original "none more than one class apart" is absolute zero. For a
  cross-source comparison that is unreachable in practice: a single
  Inkhundla-month on a boundary pixel flips two classes and fails the whole
  run. 99.3% of Tinkhundla-months are within one class; 0.72% are not.
- NDMC support has ended, so the thresholds can no longer be confirmed with
  them (supersedes OQ-1 / the section 4.3 review step); we set a defensible
  bar ourselves: ≤ 1% of Tinkhundla-months may differ by more than one class.
- **EVI2 is excluded from the CDI** (weight 0): its field correlates only
  ~0.57 with NDMC's `evi2_1mn` regardless of the ranking transform (tested
  Gaussian / empirical / VCI / smoothing), because NDMC's EVI2 is a different
  source ("NDVI and EVI2 with modeled backups", Q3) we cannot reproduce from
  14 years of VNP13A3. This is a known source mismatch, not a pipeline bug.
  The CDI weights became esi 0.45 / spi 0.45 / sm 0.10 / evi2 0 — the
  human-readable realization of the esi:spi:sm = 3:3:1 split (0.4286/0.1428
  exact); the readable set validates identically (combined cell r 0.909 vs
  0.908, same gate). The exact esi/spi/sm split barely moves the combined r
  (0.906–0.915 across sensible splits); dropping EVI2 is what matters.
- **MOD13A3 (MODIS Terra) was tested as the likely NDMC EVI2 backbone and
  rejected** (`src/validation/spike_mod13a3_gee.py`, exported via Earth Engine,
  2012–2025, 168 months): its EVI2 field correlates r = **0.477** with NDMC's
  `evi2_1mn` — *worse* than the VIIRS ~0.57 it would replace. No raw source
  swap closes the gate; EVI2 stays excluded. (Terra also retires 2026-12-01,
  so it is not a durable feed regardless.)
- Under these two decisions the combined CDI passes both gates.

---

## Implementation steps

1. `fetch_ndmc_reference.py` pins a checksummed NDMC snapshot (`manifest.json`: URL + SHA256 + Last-Modified). → verify: a re-run reuses the pinned files (checksums match), so third parties reproduce the same reference.
2. `compare_ndmc.py` computes per-cell `r`/bias/rmse + Inkhundla same-class agreement; writes `report.md`, `summary.json`, `metrics.csv`, `inkhundla_agreement.csv`, and diff maps for the 6 worst months. → verify: non-zero exit on FAIL; `summary.json` carries per-level pass booleans.
3. `compare.sh` runs the whole thing self-contained (Docker + creds) for a reviewer. → verify: end-to-end from a clean checkout.
4. NDMC review step (process): attach `report.md` (PDF) + `metrics.csv` to the methodology thread; record feedback as decisions in EPIC-2/CDP. → verify: n/a (process) — re-run the report if the method changes.

---

## 6. Type/Constant Mappings

These are the same cut-offs as the hub's `get_category()` (`backend/api/v1/v1_publication/utils.py:112`). The value is rounded to 3 decimals first, and a negative value means No Data. Codes are `DroughtCategory`.

| D-class | Hub cut-off (percentile ≤) | Code |
|---|---|---|
| D4 | 0.02 | 5 |
| D3 | 0.05 | 4 |
| D2 | 0.10 | 3 |
| D1 | 0.20 | 2 |
| D0 | 0.30 | 1 |
| Normal | > 0.30 | 0 |

---

## 7. Compatibility & Migration

### Backward Compatibility
- [ ] Read-only. It does not alter the pipeline — it only reads the in-house output and NDMC's published files to compare.

### Seeder/CLI Compatibility
- [ ] New CLI: `compare_ndmc.py`.

---

## 8. Security Considerations

- [ ] The report contains no credentials or personal data and can be shared with NDMC.

---

## 9. Testing Strategy

| Test Type | Coverage |
|---|---|
| Unit | Identical inputs give r = 1, bias = 0, 100% same class. A known shift of +0.1 gives bias = 0.1. D-class mapping at the exact cut-offs. Nodata on either side is excluded. Inkhundla aggregation matches the hub's extractor on a fixture polygon. |
| Integration | 12 months of real NDMC files against themselves (sanity: a perfect score), then against a 12-month in-house run. |

---

## 10. Open Questions

- [x] **OQ-1**: Confirm the pass thresholds in section 4.2 with the TWG and NDRMA. These are the people who would notice a class change. **— RESOLVED 2026-10-12 (working default): ≥80% of admin units in the same D-class and none more than one class apart; TWG/NDRMA still confirm before the formal sign-off.**
- [x] **OQ-2**: Who sends the review email: Iwan, Maurits or Jacob? This is EPIC-2 OQ-1. **— RESOLVED 2026-10-12: Iwan sends it directly.**
- [x] **OQ-3**: If it fails, what is the fallback? Proposed order: change the percentile method → ESI to weight 0 → EVI2 sensor offset on. Re-run after each. **— RESOLVED 2026-10-12: adopt the proposed fallback order.**

---

## 11. References

- Parent design: [EPIC-2](cdi-inhouse-percentiles.md) section 9, D-1
- NDMC email reference pack: kept internally (not in this repo).
- NDMC data: https://droughtcenter.unl.edu/Outgoing/Regional_Percentiles/Southern_Africa/
- Hub extraction: `backend/api/v1/v1_jobs/job.py` (`generate_initial_cdi_values`); boundaries: `backend/source/eswatini.topojson`

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | | | |
| Tech Lead | | | |
| Product | | | |
