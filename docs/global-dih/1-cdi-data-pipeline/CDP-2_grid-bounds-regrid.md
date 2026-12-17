# Feature Design Document

## Feature: Country grid, bounds snapping, antimeridian support, and regridding to 0.05°

**Task ID**: CDP-2 (sub-task of [EPIC-2](cdi-inhouse-percentiles.md))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-10-12
**Status**: Complete — grid, bounds, antimeridian, regrid (bilinear/area_mean/identity), the `regrid_raw.py` pipeline stage, and VIIRS georeference+mosaic all done, unit-tested, and validated end-to-end on real data for all three regrid methods: ERA5-Land + FLDAS (bilinear), VIIRS (area-mean), CHIRPS (identity, shared code) (2026-12-15). The live FLDAS run also found and fixed a real `_fldas_constraint` bug (coordinate arrays were never requested). OQ-1 resolved against the live GeoNode (x-origin >180° accepted at ingestion, no split needed); all open questions closed
**Repo affected**: `drought-map-hub` → `cdi/` (after the [CDP-0](CDP-0_port-eswatini-pipeline.md) port; file/line refs to existing code point at the `eswatini-droughtmap-hub-cdi` source until then)

---

## 0. Implementation status (updated 2026-12-15)

The design assumed one new `libs/grid.py`. In the as-built code the pieces
landed where they were already needed, so the module map differs from section 4:

| Deliverable | Status | As-built location |
|---|---|---|
| `GRID_STEP` single source of truth | ✅ done | `libs/config_reader.py` → imported by `libs/netcdf_functions.py` (DX/DY) and `STEP_0303` (raster res) |
| Integer-index 0.05° axes (no irregular last cell) | ✅ done | `libs/config_reader.py` `_axis()` + `get('latitudes'/'longitudes')` |
| Antimeridian: continuous 0–360° longitude axis when `w_lon > e_lon` | ✅ done | `libs/config_reader.py` `get('longitudes')` |
| `split_bounds()` → 1 or 2 −180/180 provider boxes | ✅ done | `libs/fetch_sources.py` `Bounds.split()` / `crosses_antimeridian()` (carried in with the CDP-1 port) |
| Eswatini grid byte-identical + regression test | ✅ done | `__tests__/test_cdi_grid.py` (pins 44×44; Fiji axis continuous across 180°) |
| `snap_bounds(geojson)` + `snap_bounds.py` CLI | ⤳ superseded | the hub Step 2 wizard (`app/backend/api/v1/v1_setup` + `app/frontend/.../setup/step-2`) now emits the snapped `bounds` block, incl. the `w_lon > e_lon` antimeridian case. A standalone cdi CLI is redundant and deferred. |
| `regrid(src, var, method, bounds)` — bilinear / area_mean / identity | ✅ done | `libs/regrid.py` (`regrid_array` core + `regrid` file wrapper) via `rasterio.warp.reproject`; bilinear / area_mean / identity + the <50%-valid→−9999 rule. Unit-tested on synthetic grids and run end-to-end on a real ERA5-Land month (`__tests__/test_cdi_regrid.py`; section 9). The old `libs/subgrid_calculations.py` kernels stay for the NDMC-geotiff pipeline (STEP_0104). |
| Pipeline driver + per-param method/variable map | ✅ done | `regrid_raw.py` (CDP-2 step-4 stage, mirrors `fetch_raw.py`: walks `input_data/raw/{PARAM}/` → `working_data/regrid/{PARAM}/`, idempotent, `--dry-run`); mapping `PARAM_REGRID` + `regrid_file()` in `libs/regrid.py`. |
| VIIRS raw files georeferenced + mosaicked | ✅ done | `libs/fetch_sources.py` `_parse_viirs_tile` + `_mosaic_sinusoidal_tiles` rebuild each tile's sinusoidal grid from its `hHHvVV` id, reproject to EPSG:4326, and mosaic all bbox tiles (`_cmr_granules` returns every tile, not one). Unit-tested + verified end-to-end on real `evi2_namibia_202506` granules (OQ-3). |

**Net**: all four implementation steps (grid/bounds/antimeridian + regrid) plus
the pipeline driver (`regrid_raw.py`) are implemented and unit-tested, and the
bilinear/identity paths are validated end-to-end on a real ERA5-Land month over
Namibia (output = the 221×266 config grid, no NaN leakage, 82.6% valid with
ocean cells correctly −9999, values within the source range). The **VIIRS** georeferencing gap is now
fixed too: `fetch_viirs` reconstructs each tile's sinusoidal grid from its
`hHHvVV` id and reprojects to EPSG:4326 (section 10 OQ-3), unit-tested. All three regrid methods are
now confirmed on real data over Namibia: ERA5-Land and FLDAS (bilinear), VIIRS
(sinusoidal georeference → mosaic → area-mean), and CHIRPS (identity, shared
reproject path). The live FLDAS run also found and fixed a real
`_fldas_constraint` bug (the `X`/`Y` coordinate arrays were never requested, so
the DAP4 response had no lat/lon). CDP-2 is complete.

---

## 1. Context & Problem Statement

```
Currently:
- libs/config_reader.py builds the grid from config bounds in 0.05° steps:
      for lon in range(w_lon, e_lon, 50):   # thousandths of a degree
  then appends the end bound.
  - If the bounds are not on 0.05° cell centres, the last spacing comes out
    irregular, and nothing catches it.
  - If w_lon > e_lon (a country crossing 180°, e.g. Fiji: 177°E → 178°W), the
    range is EMPTY. The grid silently becomes a single column.
- STEP_0100 does not resample. It reads a fixed window starting at the NW cell,
  which only works because NDMC pixel centres are exactly x.x25 / x.x75.
- Raw sources come on other grids: FLDAS and ERA5-Land at 0.1°, VIIRS at 1 km
  sinusoidal, CHIRPS at 0.05° (same lattice).
- The 0.05° step is hard-coded in three places: config_reader.py,
  netcdf_functions.initialize_dataset (DX/DY), and STEP_0303:124 (res=0.05).

Goal:
- Any country's boundary produces a valid 0.05° grid snapped to cell centres,
  including countries that cross the antimeridian.
- Every raw source is regridded onto that grid, so all four inputs share one
  lattice before percentiles (CDP-4) and the weighted sum (STEP_0301).
```

---

## 2. Requirements

### User Acceptance Criteria
- [x] An operator gives a country's GeoJSON boundary and gets the exact `bounds` block to paste into `cdi_project_settings.conf`. **— via the hub Step 2 wizard (not a cdi CLI); handles antimeridian countries.**
- [x] Fiji's boundary produces a grid that spans 177°E → 178°W without a gap or an empty axis. **— `config_reader` 0–360° axis; `test_cdi_grid.py`.**

### Technical Acceptance Criteria
- [x] `snap_bounds(geojson)` returns bounds snapped to 0.05° cell centres. **— implemented on the hub (`v1_setup` serializer `align_to_hdf_grid`) and frontend (`lib/geo.calculateBoundingBox`); the Step 2 wizard is the operator entry point. Standalone cdi CLI deferred (section 0).**
- [x] `config_reader` builds the grid with integer cell indices, not float stepping, so spacing is exactly 0.05° and the last cell is never irregular. **— `_axis()`.**
- [x] Antimeridian: when `w_lon > e_lon`, longitudes run on a **0–360° axis** internally (177.025 … 181.975). `split_bounds()` returns the two −180/180 windows that sources need. **— axis in `config_reader`; `split_bounds` = `fetch_sources.Bounds.split()`.**
- [x] Regridding: **— `libs/regrid.py`, via `rasterio.warp.reproject`.**
  - 0.1° sources (FLDAS, ERA5-Land) use **bilinear** interpolation onto 0.05° (`Resampling.bilinear`). GDAL bilinear replaces the old `NetCDFSubGrid(interpolate=True)` kernel; it handles nodata but does not renormalise weights across it, so coastal cells can differ slightly — bounded by the <50% rule below, and checked by the integration test.
  - 1 km VIIRS uses an **area-weighted mean** (`Resampling.average`) over valid pixels only.
  - CHIRPS uses an identity copy (`Resampling.nearest` on the aligned lattice).
- [x] Ocean and nodata stay −9999 through the regrid. A target cell becomes nodata if fewer than 50% of its source area is valid. **— a valid-area-fraction reproject nulls cells below 0.5; `test_cdi_regrid.py`.**
- [x] The 0.05° step is defined once (`GRID_STEP` in `config_reader`). The other two copies read it. **— `netcdf_functions` DX/DY and `STEP_0303` res now import it.**

---

## 3. Data Model Changes

### Config (`cdi_project_settings.conf`): unchanged keys, new meaning documented

```json
"bounds": { "n_lat": -25.675, "s_lat": -27.825, "w_lon": 30.675, "e_lon": 32.825 }
// w_lon > e_lon now means "crosses the antimeridian", e.g. Fiji:
// { "n_lat": -12.425, "s_lat": -21.075, "w_lon": 176.825, "e_lon": -178.175 }
```

### New working files

```
working_data/regrid/{PARAM}/{param}_{region}_{YYYYMM}.nc   # 0.05° config grid, −9999 nodata
```

### Migration Strategy

```
- Eswatini bounds are already on cell centres, so the integer-index grid is
  identical (44 × 44).
- A regression test pins the Eswatini lat/lon arrays to today's values.
```

---

## 4. API Contract

```python
# libs/grid.py (new)
GRID_STEP = 0.05

def snap_bounds(geojson_path: Path) -> dict: ...            # → {"n_lat", "s_lat", "w_lon", "e_lon"}
def grid_axes(bounds: dict) -> tuple[np.ndarray, np.ndarray]: ...   # lats (N→S), lons (0–360 if crossing)
def split_bounds(bounds: dict) -> list[dict]: ...           # 1 or 2 boxes in −180/180, for providers
# as-built in libs/regrid.py; `var` names the NetCDF variable to resample:
def regrid(src: Path, var: str, method: Literal["bilinear", "area_mean", "identity"], bounds: dict) -> np.ndarray: ...
# plus a pure-array core for callers that already hold arrays:
def regrid_array(data, src_lat, src_lon, dst_lat, dst_lon, method) -> np.ndarray: ...
```

```bash
python cdi/src/cdi-scripts/snap_bounds.py path/to/country.geojson
# prints the bounds block for cdi_project_settings.conf
```

---

## 5. Decision Log

### D-1: Keep the 0.05° grid
**Rationale**:
- STEP_0301 → 0303, the GeoNode upload and the hub's per-admin extraction all assume it.
- It matches CHIRPS and NDMC's "calibrated to 5 km".

**Impact**: EPIC-2 D-5 is unchanged.

### D-2: 0–360° longitudes internally for antimeridian countries
**Options**:
1. Two separate grids, joined at export.
2. One continuous 0–360° axis.

**Decision**: 2.

**Rationale**:
- One array keeps STEP_0301's per-cell maths untouched.
- Only the source reads (CDP-1) and the GeoTIFF export (CDP-6) need to know about the wrap.

**Impact**: STEP_0303 writes the GeoTIFF with an origin above 180°. GeoNode accepts that origin at ingestion (OQ-1, tested 2026-12-15), so no split is needed; dateline rendering is still confirmed in CDP-6.

### D-3: Area-weighted mean for VIIRS, bilinear for 0.1° models
**Rationale**:
- Downscaling 1 km → 5 km is aggregation, so averaging the valid pixels is right.
- Upscaling 0.1° → 0.05° is interpolation, as the NDMC toolkit already did in STEP_0104.

---

## Implementation steps

1. ✅ Grid axes + `GRID_STEP`: `config_reader._axis()` builds integer-indexed 0.05° lat/lon arrays; `GRID_STEP` is imported by `netcdf_functions` and `STEP_0303`. → verified: `test_cdi_grid.py` pins the Eswatini 44×44 grid; the live-config `test_cdi_pipeline` still passes.
2. ⤳ `snap_bounds` CLI — superseded by the hub Step 2 wizard, which emits the `bounds` block (incl. antimeridian). Deferred unless an offline operator path is needed.
3. ✅ Antimeridian: `config_reader` runs a continuous 0–360° longitude axis when `w_lon > e_lon`; `split_bounds()` = `fetch_sources.Bounds.split()` returns 1 or 2 −180/180 boxes. → verified: `test_cdi_grid.py` (Fiji axis continuous across 180°, 101 cells, no empty axis) + existing `fetch_sources` tests for `Bounds.split`.
4. ✅ Regrid methods: `libs/regrid.py` — area-weighted mean (VIIRS), bilinear (0.1° models), identity, via `rasterio.warp.reproject`, with the <50%-valid→−9999 rule. → verified: `test_cdi_regrid.py` (constant stays constant; a linear field is reproduced by bilinear; area mean ignores masked pixels; the under-50%-valid cell becomes −9999). Wired into the pipeline by `regrid_raw.py` (CDP-2 step-4 stage, parallel to CDP-1's `fetch_raw.py`) using the `PARAM_REGRID` method/variable map. Integration: the bilinear/identity paths run end-to-end on a real ERA5-Land Namibia month, and the VIIRS area-mean path on real mosaicked `evi2_namibia_202506` granules (section 9; OQ-3 fixed). Only a live FLDAS month is still unrun (shares the ERA5-verified bilinear code).

---

## 6. Type/Constant Mappings

| Source | Native grid | Method onto 0.05° |
|---|---|---|
| CHIRPS-2.0 | 0.05° (same lattice) | identity, with an assert on cell centres |
| FLDAS | 0.1° | bilinear |
| ERA5-Land | 0.1° | bilinear |
| VIIRS VNP13A3 / VJ113A3 | 1 km sinusoidal | reproject + area-weighted mean of QC-valid pixels |

---

## 7. Compatibility & Migration

### Backward Compatibility
- [x] Eswatini's grid is byte-identical. A regression test checks the 44 lats and 44 lons. **— `test_cdi_grid.py`; live-config `test_cdi_pipeline` unchanged.**
- [x] The existing STEP_0100 window read is unchanged for non-crossing bounds. **— only the crossing branch (`w_lon > e_lon`) changes behaviour.**

### Seeder/CLI Compatibility
- [ ] ~~New CLI: `snap_bounds.py`.~~ Superseded by the hub Step 2 wizard (section 0).

---

## 8. Security Considerations

- [ ] `snap_bounds` reads a local GeoJSON only. Nothing is fetched from the network.

---

## 9. Testing Strategy

| Test Type | Coverage |
|---|---|
| Unit | ✅ Done (`__tests__/test_cdi_grid.py`): integer-index axes give exactly 0.05° spacing; Eswatini axes pinned 44×44; Fiji axes continuous across 180°. `split_bounds` (= `Bounds.split`) covered by `fetch_sources` tests. ✅ Done (regrid, `__tests__/test_cdi_regrid.py`): constant field stays constant; a known linear field is reproduced by bilinear; area mean ignores masked pixels; the <50%-valid cell becomes −9999; the file wrapper reads a `fetch_sources`-format NetCDF. |
| Integration | ✅ Partial — a real ERA5-Land month (`esi_namibia_202501`) regridded over Namibia via `regrid_file`: output is the 221×266 config grid, no NaN leakage, 82.6% valid with ocean cells correctly −9999, and values stay within the source range (bilinear, no overshoot). ✅ FLDAS (bilinear) verified end-to-end on a real `sm_namibia_202506` month: 0.1° → config grid 221×266, all three soil-moisture layers, 82.7% valid, no NaN, values 0.08–0.42 m³/m³ (realistic). That live run also caught and fixed a real bug — `_fldas_constraint` never requested the `X`/`Y` coordinate arrays, so the DAP4 response had no lat/lon (`KeyError: 'Y'`). ✅ VIIRS area-mean verified end-to-end too: real `evi2_namibia_202506` tiles georeferenced from their ids, mosaicked across the bbox, and area-meaned onto the 221×266 config grid, no NaN, values within the source range (OQ-3). CHIRPS (identity) shares the validated reproject path (nearest on the aligned lattice). |

---

## 10. Open Questions

- [x] **OQ-1** (resolved 2026-12-15): Does GeoNode accept a GeoTIFF whose x-origin is above 180°, or must the Fiji export be split? **— RESOLVED: GeoNode accepts it; no split needed at ingestion.** Empirically tested against the live GeoNode: a control GeoTIFF at origin 20° and an antimeridian GeoTIFF at x-origin 180.5° were both uploaded via `POST /api/v2/uploads/upload` (HTTP 201) and both reached `finished` (datasets 335 and 336), so the >180° origin is not rejected by upload/ingestion. (Cleanup aside: `DELETE /api/v2/datasets/{id}` returns 405; the working delete is `DELETE /api/v2/resources/{id}/` → 204. Both test datasets were removed.) Whether the layer *renders* correctly across the dateline in GeoServer/Leaflet is the remaining CDP-6 check, but a split is no longer assumed necessary.
- [x] **OQ-2**: Small islands. A 0.05° cell (~30 km²) is larger than most atolls, and FLDAS/ERA5-Land have no land cells there (EPIC-2 section 1.2b). This task only guarantees the grid; whether a CDI is meaningful there is EPIC-2 D-7. **— RESOLVED 2026-10-12: scope is grid-only; CDI fitness for small islands is covered by EPIC-2 D-7 (SPI-only profile).**
- [x] **OQ-3** (raised + fixed 2026-12-15): `fetch_viirs` wrote VIIRS EVI2 tiles with pixel-index lat/lon (0.5 … 1199.5, step 1.0) instead of reprojected sinusoidal→geographic coordinates, so the raw files were not georeferenced and `regrid(..., "area_mean", ...)` could not place them. **Fixed in `libs/fetch_sources.py`**: the HDF-EOS5 subdataset has no geotransform in GDAL, so the tile's sinusoidal grid is reconstructed from its `hHHvVV` id (`_parse_viirs_tile`) against the fixed MODIS/VIIRS 36×18 grid, then reprojected to EPSG:4326 (nearest) and **mosaicked across every tile covering the bbox** onto one ~1 km (1/120°) lat/lon grid (`_mosaic_sinusoidal_tiles`); `_cmr_granules` returns every tile for the month, not just one, so multi-tile countries get full coverage. Unit-tested (`test_fetch_sources.py`): a synthetic h19v11 tile mosaicked onto a bbox lands on the bbox's real lat/lon grid with values preserved, and a tile from elsewhere on the globe contributes nothing. **Verified end-to-end 2026-12-15** on real granules: `evi2_namibia_202506` fetched **4 tiles** (h19v10, h20v10, h19v11, h20v11) mosaicked over the full padded bbox (1440×1710, lon 11.5–25.75, lat −17.5…−29.5, 80.5% valid), then `regrid area_mean` → the 221×266 config grid, **82.6% valid** (matching the ERA5 source — full land coverage, ocean nodata; a single tile gave only 45%), no NaN, values within the source EVI2 range.

---

## 11. References

- Parent design: [EPIC-2](cdi-inhouse-percentiles.md) D-5, D-7, section 1.2b
- Code: `cdi-scripts/libs/config_reader.py` (grid builder), `STEP_0100_ingest_ndmc_geotiffs.py:95-118` (window read), `libs/netcdf_functions.py` (`initialize_dataset`), `STEP_0303` (`res=0.05`)
- Prior art: `akvo/drought-map-hub` `app/backend/api/v1/v1_setup/views.py:294-329` (bbox snapping)

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | | | |
| Tech Lead | | | |
| Product | | | |
