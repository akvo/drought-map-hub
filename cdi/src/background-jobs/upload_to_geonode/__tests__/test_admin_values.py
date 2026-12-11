import json

import pytest

from ..admin_values import (
    get_category,
    load_admin_values,
    reduce_raster_to_admin_values,
    save_admin_values,
)


@pytest.mark.parametrize("value,cat", [
    (-0.5, -9999),  # none / no data
    (0.0, 5),       # D4
    (0.02, 5),      # D4 (upper edge)
    (0.021, 4),     # D3
    (0.05, 4),      # D3 (upper edge)
    (0.08, 3),      # D2
    (0.15, 2),      # D1
    (0.25, 1),      # D0
    (0.5, 0),       # normal
])
def test_get_category_thresholds(value, cat):
    """Mirror the hub's get_category boundaries exactly."""
    assert get_category(value) == cat


def test_admin_values_sidecar_roundtrip(tmp_path):
    path = str(tmp_path / "out" / "vals.json")
    assert load_admin_values(path) == {}  # missing is not an error

    data = {"42": [{"administration_id": 1, "value": 0.1, "category": 2}]}
    save_admin_values(data, path)
    assert load_admin_values(path) == data


def _write_raster(tmp_path, data, nodata=-9999.0):
    import numpy as np
    import rasterio
    from affine import Affine

    arr = np.asarray(data, dtype="float32")
    # North-up grid: origin top-left (0, nrows), 1-degree pixels.
    transform = Affine.translation(0, arr.shape[0]) * Affine.scale(1, -1)
    path = tmp_path / "raster.tif"
    with rasterio.open(
        path, "w", driver="GTiff",
        height=arr.shape[0], width=arr.shape[1], count=1,
        dtype="float32", crs="EPSG:4326", transform=transform, nodata=nodata,
    ) as dst:
        dst.write(arr, 1)
    return str(path)


def _write_boundaries(tmp_path, polygons):
    """polygons: list of (admin_id, ring) where ring is [[x, y], ...]."""
    features = [
        {
            "type": "Feature",
            "properties": {"administration_id": aid},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        }
        for aid, ring in polygons
    ]
    path = tmp_path / "boundaries.json"
    path.write_text(json.dumps(
        {"type": "FeatureCollection", "features": features}
    ))
    return str(path)


def test_reduce_matches_hub_formula(tmp_path):
    pytest.importorskip("rasterio")
    pytest.importorskip("geopandas")

    data = [[v / 100.0 for v in row] for row in [
        [0, 1, 2, 3],
        [4, 5, 6, 7],
        [8, 9, 10, 11],
        [12, 13, 14, 15],
    ]]
    raster = _write_raster(tmp_path, data)
    full = [[0, 0], [0, 4], [4, 4], [4, 0], [0, 0]]
    boundaries = _write_boundaries(tmp_path, [(7, full)])

    results = reduce_raster_to_admin_values(raster, boundaries)

    assert len(results) == 1
    r = results[0]
    assert r["administration_id"] == 7
    # min=0.0, mean=0.075 -> (0 + 0.075) * 0.5 = 0.0375
    assert r["value"] == pytest.approx(0.0375)
    assert r["category"] == 4  # D3: 0.02 < 0.0375 <= 0.05


def test_reduce_excludes_negatives_and_marks_missing(tmp_path):
    pytest.importorskip("rasterio")
    pytest.importorskip("geopandas")

    # -1 is a missing-data sentinel (not the nodata value), so it stays in the
    # raster but must be dropped by the >= 0 filter, matching the hub.
    raster = _write_raster(tmp_path, [[-1, 0.1], [0.2, 0.3]])
    inside = [[0, 0], [0, 2], [2, 2], [2, 0], [0, 0]]
    far_off = [[10, 10], [10, 11], [11, 11], [11, 10], [10, 10]]
    boundaries = _write_boundaries(tmp_path, [(1, inside), (2, far_off)])

    results = {
        r["administration_id"]: r
        for r in reduce_raster_to_admin_values(raster, boundaries)
    }

    # admin 1: positives {0.1, 0.2, 0.3} -> (0.1 + 0.2) * 0.5 = 0.15
    assert results[1]["value"] == pytest.approx(0.15)
    assert results[1]["category"] == 2  # D1: 0.1 < 0.15 <= 0.2
    # admin 2: polygon does not overlap the raster -> no data
    assert results[2]["value"] is None
    assert results[2]["category"] is None
