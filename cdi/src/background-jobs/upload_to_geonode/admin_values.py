"""Reduce a CDI raster to per-administration values for the platform push.

This is the pipeline-side twin of the hub reducer
``api.v1.v1_jobs.job.generate_initial_cdi_values``: same masking, the same
``(min + mean) * 0.5`` formula over non-negative pixels, and the same drought
category thresholds. The pipeline runs it at upload time (where each local
GeoTIFF is bound to the GeoNode resource id it produced) and pushes the
reduced ``values`` to the hub, so the hub builds a publication straight from
them instead of downloading the raster back from GeoNode.

Keep this in lockstep with the hub reducer: both must return identical results
for the same raster + boundaries, or a publication's initial values would
depend on which path produced them.

Heavy geospatial imports (geopandas/rasterio/numpy) live inside
``reduce_raster_to_admin_values`` on purpose: the sync job imports the sidecar
helpers below, and its CI job does not install those libraries. Only the
upload path, which does install them, pays the import cost.
"""
import json
import os

# Where the pipeline writes, and the sync job reads, the reduced values:
# {str(geonode_id): [ {administration_id, value, category}, ... ]}. It lives
# under output_data so it rides along with the GeoTiffs the upload job walks.
ADMIN_VALUES_PATH = "../../output_data/raster_admin_values.json"

# Client-specific boundaries, provisioned per instance into the cdi config
# mount (/app/config). Mirrors the hub's ./source/country.topojson; the CDI
# pipeline runs on a separate VM, so it needs its own copy.
TOPOJSON_PATH = "../../config/country.topojson"

# Verbatim copy of the hub's DroughtCategory codes + get_category thresholds
# (api/v1/v1_publication). Integers, matching what the hub stores.
_NONE = -9999
_NORMAL = 0
_D0, _D1, _D2, _D3, _D4 = 1, 2, 3, 4, 5


def get_category(value):
    value = round(value, 3)
    if value < 0:
        return _NONE
    if value <= 0.02:
        return _D4
    if value <= 0.05:
        return _D3
    if value <= 0.1:
        return _D2
    if value <= 0.2:
        return _D1
    if value <= 0.3:
        return _D0
    return _NORMAL


def reduce_raster_to_admin_values(tif_path, topojson_path=TOPOJSON_PATH):
    """Return ``[{administration_id, value, category}]`` per admin polygon.

    ``value``/``category`` are ``None`` where the polygon is empty, does not
    overlap the raster, or has no non-negative data under it - exactly as the
    hub reducer leaves them. Values are plain JSON types so the result can be
    posted straight to the hub.
    """
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio.mask import mask

    gdf = gpd.read_file(topojson_path)
    # Boundaries are lon/lat; force it in case the source omits a CRS, then
    # reproject to the raster's CRS so the mask lines up (hub does the same).
    gdf.crs = "epsg:4326"

    results = []
    with rasterio.open(tif_path) as src:
        gdf = gdf.to_crs(src.crs)
        for _, row in gdf.iterrows():
            admin_id = int(row["administration_id"])
            geom = row["geometry"]
            empty = {
                "administration_id": admin_id,
                "value": None,
                "category": None,
            }

            if geom is None or geom.is_empty:
                results.append(empty)
                continue

            try:
                masked_arr, _ = mask(
                    dataset=src,
                    shapes=[geom],
                    crop=True,
                    nodata=src.nodata,
                    filled=False,
                )
            except ValueError:
                # No overlap between the polygon and the raster.
                results.append(empty)
                continue

            valid_data = masked_arr[0].compressed()
            if valid_data.size == 0:
                results.append(empty)
                continue

            positive_values = valid_data[np.where(valid_data >= 0)]
            if positive_values.size == 0:
                results.append(empty)
                continue

            final_value = float(
                (np.min(positive_values) + np.mean(positive_values)) * 0.5
            )
            results.append({
                "administration_id": admin_id,
                "value": final_value,
                "category": get_category(final_value),
            })

    return results


def load_admin_values(path=ADMIN_VALUES_PATH):
    """Read the sidecar written by the upload job; {} if absent or corrupt."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        print(f"Could not read admin values {path}: {e}")
        return {}


def save_admin_values(values_by_id, path=ADMIN_VALUES_PATH):
    """Persist {str(geonode_id): values} for the sync job to pick up."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w") as fh:
            json.dump(values_by_id, fh)
    except OSError as e:
        print(f"Could not write admin values {path}: {e}")
