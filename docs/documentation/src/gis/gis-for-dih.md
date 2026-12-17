# GIS you need for this pipeline

You do not need to be a GIS specialist to work on `cdi/`, but a handful of
concepts come up constantly, and getting them wrong produces maps that are
subtly, silently off. This chapter is the GIS primer for the pipeline: each
concept, why it matters *here*, and what to study if you want to go deeper.

## Coordinate reference systems (CRS)

A CRS says what the numbers in a coordinate mean. The pipeline works almost
entirely in **EPSG:4326** — plain longitude/latitude in degrees on the WGS84
ellipsoid. Every output raster is EPSG:4326.

The one exception is **VIIRS**, delivered on a **sinusoidal** projection (metres
from a central meridian, in `hHHvVV` tiles). The regrid stage reconstructs each
tile's sinusoidal grid from its tile id and **reprojects** it to EPSG:4326
before anything else touches it.

**Study deeper:** what a datum vs a projection is; why area/shape/distance can't
all be preserved at once; `pyproj` / `rasterio.crs`.

(cell-centres)=
## Raster grids and cell centres

A raster is a grid of cells. The two things that bite:

- **A cell has an extent, not a point.** Its coordinate is the **centre**. Our
  grid steps 0.05° and its centres sit on `…025` / `…075` (e.g. 30.625, 30.675).
  CHIRPS and NDMC use the same lattice, which is why CHIRPS needs no resampling.
- **Bounds must snap to cell centres.** If a country's bounding box is not on
  0.05° centres, the last cell comes out a different size and nothing warns you.
  So new-country bounds are **snapped** to the grid (the hub's Step-2 wizard does
  this) before they go into config. A half-cell offset here silently misaligns
  every comparison against NDMC — a real trap recorded in
  {ref}`grid alignment <grid-alignment>`.

The grid itself is built once in `libs/config_reader.py` with **integer cell
indices** (not float stepping, which accumulates rounding error), and the
0.05° step (`GRID_STEP`) is defined in exactly one place.

**Study deeper:** affine geotransforms (the 6 numbers mapping pixel → world);
`rasterio.transform`; pixel-is-area vs pixel-is-point.

(resampling)=
## Resampling — moving between grids

The four inputs arrive on different resolutions and must land on the one 0.05°
grid. **The method must match the direction:**

- **Upscaling** (coarse → fine, e.g. 0.1° FLDAS/ERA5-Land → 0.05°) is
  **interpolation** → `bilinear`.
- **Downscaling** (fine → coarse, e.g. 1 km VIIRS → 0.05°) is **aggregation** →
  **area-weighted mean** over valid pixels only.
- **Same lattice** (CHIRPS) → identity copy.

A cell is nulled (−9999) if under **50%** of its source area is valid, so edges
don't invent data. Picking the wrong resampler (e.g. nearest-neighbour for an
aggregation) throws away information or fabricates it.

**Study deeper:** `rasterio.warp.reproject` and the `Resampling` enum; nodata
handling across resampling; why nearest preserves categories but blurs nothing.

## File formats you will meet

:::{list-table}
:header-rows: 1

* - Format
  - Where
  - Note
* - **GeoTIFF**
  - pipeline output, GeoNode, the hub
  - a raster with CRS + geotransform baked in.
* - **COG** (Cloud-Optimized GeoTIFF)
  - CHIRPS source
  - lets us read a **window** over HTTP (`/vsicurl/`) without downloading the
    whole global file.
* - **NetCDF**
  - all intermediate working files
  - multi-dimensional arrays + metadata; `(time, lat, lon)` here.
* - **HDF-EOS5 / sinusoidal**
  - VIIRS source
  - tiled, projected; needs georeferencing + mosaicking before use.
* - **TopoJSON**
  - admin boundaries (`eswatini.topojson`)
  - polygon boundaries used for per-administration aggregation.
:::

**Study deeper:** GDAL virtual file systems (`/vsicurl/`, `/vsimem/`); why COG
matters for server-side subsetting; `xarray` for NetCDF.

## Windowed / server-side reads

Generation 1 downloaded ~100 GB of global rasters to serve one country. The
in-house pipeline never does: it subsets **at the server** — a `rasterio`
windowed read of a COG, a CDS `area=[N,W,S,E]` request, an OPeNDAP index-range
constraint, or a tile search by bounding box. A month of FLDAS is ~45 KB this
way. If you add a source, the first question is always "how do I subset this at
the server?"

(zonal-stats)=
## Zonal statistics — raster to admin units

Partners see **one D-class per administrative unit** (per Inkhundla in
Eswatini), not pixels. Collapsing a raster to per-polygon values is **zonal
statistics**. The rule that matters:

- Use **`all_touched=True`**. An administrative unit smaller than a 0.05° cell
  (~30 km², smaller than many atolls and some Tinkhundla) is otherwise **dropped
  entirely** — its centroid misses every pixel. `all_touched` counts any pixel
  the polygon touches. The same failure hit CHIRPS normals in Eswatini and would
  hit every small-island admin unit.

The pipeline and the validation harness both aggregate this way, with the same
rule, so they agree.

**Study deeper:** `rasterstats`, `rasterio.features.geometry_mask`; the
difference between centroid, majority and `all_touched` zonal rules.

(antimeridian)=
## The antimeridian

Longitude wraps from +180° to −180° at the International Date Line. A country
that straddles it — **Fiji** runs 177°E → 178°W — breaks naive code: building a
grid from `w_lon` to `e_lon` gives an **empty range** when `w_lon > e_lon`, so
the grid silently collapses to a single column.

The fix: when `w_lon > e_lon`, the longitude axis runs on a **continuous 0–360°**
scale internally (177.025 … 181.975), and a `split_bounds()` helper hands
providers the one or two −180/180 windows they expect. Only the source reads and
the GeoTIFF export need to know about the wrap; the blend maths stays untouched.
GeoNode accepts a GeoTIFF whose x-origin is above 180°, so no split is needed at
upload.

**Study deeper:** why the antimeridian and the poles are the classic GIS edge
cases; how `-180/180` vs `0/360` longitude conventions coexist.

## A mental checklist when touching geospatial code

- What CRS is this in? Is it EPSG:4326 yet?
- Are coordinates cell **centres**, and are the bounds snapped to the grid?
- Upscaling or downscaling — is the resampler right for the direction?
- Is nodata preserved (−9999), or is it leaking into real values?
- Does this country cross the antimeridian?
- For admin aggregation: is `all_touched=True` set?
