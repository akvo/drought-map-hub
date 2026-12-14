"""Sync raster metadata + per-administration values to the drought portal.

Two modes, chosen by whether GeoNode is configured (GEONODE_URL):

  - GeoNode mode (GEONODE_URL set): read back the raster resources GeoNode
    now holds and push their metadata to every hub, keyed by geonode_id. The
    per-administration values are taken from the sidecar the upload job wrote.
  - GeoNode-less mode (GEONODE_URL unset): no GeoNode at all. Walk the local
    GeoTiffs, reduce each to per-administration values, and push them to the
    hub keyed by (category, year_month). This is the GeoNode-independent path
    (DIH-1 section 11 / CDP-8): the hub gets everything it needs to build a
    publication without any external raster store.

In GeoNode mode each resource is pushed to two hub endpoints:

  - POST /api/v1/rasters            -> the core Raster asset (authoritative;
                                       present on every hub, geonode module or
                                       not). Its result decides success.
  - POST /api/v1/geonode/publications -> the optional GeoNode metadata cache.
                                       Best-effort: a 404 means the hub runs
                                       with the geonode module off, which is
                                       expected, not a failure.

Several hubs (staging, production) can read the same GeoNode, so both env
vars accept a comma-separated list.
"""
import os
import sys
from datetime import datetime

import requests

# Dual import: run both as a script (no package context) and imported in tests.
try:
    from .admin_values import (
        ADMIN_VALUES_PATH,
        TOPOJSON_PATH,
        load_admin_values,
        reduce_raster_to_admin_values,
    )
except ImportError:  # pragma: no cover
    from admin_values import (
        ADMIN_VALUES_PATH,
        TOPOJSON_PATH,
        load_admin_values,
        reduce_raster_to_admin_values,
    )

geonode_url = os.getenv("GEONODE_URL")
username = os.getenv("GEONODE_USERNAME")
password = os.getenv("GEONODE_PASSWORD")
hub_url = os.getenv("DROUGHTMAP_HUB_URL")
hub_api_key = os.getenv("DROUGHTMAP_HUB_API_KEY")

VERIFY = True
REQUEST_TIMEOUT = (10, 60)
PAGE_SIZE = 20

CATEGORIES = [
    "cdi-raster-map",
    "spi-raster-map",
    "esi-raster-map",
    "evi2-raster-map",
    "sm-raster-map",
]

# GeoNode-less mode: the local GeoTiffs the pipeline just exported, by index
# directory. STEP_0303 writes output_data/GeoTiffs/<INDEX>/..._<YYYYMM>.tif.
GEOTIFFS_DIR = "../../output_data/GeoTiffs"
INDEX_TO_CATEGORY = {
    "CDI": "cdi-raster-map",
    "SPI": "spi-raster-map",
    "ESI": "esi-raster-map",
    "EVI2": "evi2-raster-map",
    "SM": "sm-raster-map",
}

# Hub payload field -> GeoNode resource field. Optional on both sides; the
# hub rejects empty strings for its URL fields, so blanks are dropped.
OPTIONAL_FIELDS = {
    "detail_url": "detail_url",
    "embed_url": "embed_url",
    "thumbnail_url": "thumbnail_url",
    "download_url": "download_url",
    "file_size": "filesize",
}


def parse_targets():
    """Pair each hub URL with its API key. Returns a list of (url, key).

    Both env vars are comma-separated and positional, so the counts have to
    match exactly: zipping a short list would silently send one server's key
    to another server's host. Refuse the whole run instead.
    """
    urls = [u.strip().rstrip("/") for u in (hub_url or "").split(",")]
    keys = [k.strip() for k in (hub_api_key or "").split(",")]
    urls = [u for u in urls if u]
    keys = [k for k in keys if k]
    if not urls or not keys:
        return []
    if len(urls) != len(keys):
        raise SystemExit(
            f"DROUGHTMAP_HUB_URL lists {len(urls)} host(s) but "
            f"DROUGHTMAP_HUB_API_KEY lists {len(keys)} key(s). Refusing to "
            "sync: a mismatch would send one portal's key to another host."
        )
    return list(zip(urls, keys))


def fetch_resources(category, page):
    """Return one page of GeoNode raster resources for a category."""
    url = (
        f"{geonode_url}/api/v2/resources"
        f"?filter{{category.identifier}}={category}"
        f"&filter{{subtype}}=raster"
        f"&page={page}&page_size={PAGE_SIZE}&sort[]=-date"
    )
    response = requests.get(
        url,
        auth=(username, password),
        verify=VERIFY,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


_admin_values_cache = None


def admin_values():
    """Lazily load the per-administration values the upload job wrote.

    Cached: the sidecar is read once per run and keyed by str(geonode_id).
    """
    global _admin_values_cache
    if _admin_values_cache is None:
        _admin_values_cache = load_admin_values(ADMIN_VALUES_PATH)
    return _admin_values_cache


def build_payload(resource, category):
    """Map a GeoNode resource onto the hub push payload, or None if unusable."""
    geonode_id = resource.get("pk")
    date_str = resource.get("date") or ""
    try:
        year_month = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
    except ValueError:
        print(f"Skipping resource {geonode_id}: bad date '{date_str}'")
        return None
    if not geonode_id or not resource.get("title"):
        print(f"Skipping resource {geonode_id}: missing id or title")
        return None

    payload = {
        "geonode_id": geonode_id,
        "category": category,
        "title": resource.get("title"),
        "year_month": year_month.replace(day=1).isoformat(),
    }
    for field, source in OPTIONAL_FIELDS.items():
        value = resource.get(source)
        if value:
            payload[field] = value
    # The pipeline-reduced per-admin values, if this raster was uploaded this
    # run. Present -> the hub builds the publication without downloading the
    # raster back from GeoNode; absent -> metadata-only push (hub falls back).
    values = admin_values().get(str(geonode_id))
    if values is not None:
        payload["values"] = values
    return payload


def _payload_label(payload):
    """Human label for logs: geonode_id if any, else category+year_month."""
    if payload.get("geonode_id"):
        return "geonode_id={}".format(payload["geonode_id"])
    return "{}@{}".format(payload.get("category"), payload.get("year_month"))


def push_publication(payload, target, include_geonode_cache=True):
    """Push one raster to one hub. Returns True on success.

    The core Raster endpoint is authoritative. The GeoNode cache endpoint is
    best-effort (a 404 means the geonode module is off) and is skipped in
    GeoNode-less mode, where there is no GeoNode metadata to cache.
    """
    url, api_key = target
    headers = {"X-API-Key": api_key}

    res = requests.post(
        f"{url}/api/v1/rasters",
        json=payload,
        headers=headers,
        verify=VERIFY,
        timeout=REQUEST_TIMEOUT,
    )
    if res.status_code not in (200, 201):
        print(
            f"Raster push to {url} failed for "
            f"{_payload_label(payload)}: {res.status_code} {res.text}"
        )
        return False

    if not include_geonode_cache:
        return True

    gn = requests.post(
        f"{url}/api/v1/geonode/publications",
        json=payload,
        headers=headers,
        verify=VERIFY,
        timeout=REQUEST_TIMEOUT,
    )
    if gn.status_code not in (200, 201, 404):
        print(
            f"GeoNode cache push to {url} failed for "
            f"{_payload_label(payload)}: {gn.status_code} {gn.text}"
        )
    return True


def sync_category(category, targets):
    """Push every raster in a category to every hub. Returns (ok, failed)."""
    synced = failed = 0
    page = 1
    while True:
        try:
            data = fetch_resources(category, page)
        except requests.exceptions.RequestException as e:
            print(f"Failed to fetch {category} page {page}: {e}")
            return synced, failed + 1

        resources = data.get("resources") or []
        if not resources:
            break

        for resource in resources:
            payload = build_payload(resource, category)
            if not payload:
                continue
            # One hub being down must not skip the others: every target is
            # attempted and the failures are counted, not raised.
            for target in targets:
                try:
                    ok = push_publication(payload, target)
                except requests.exceptions.RequestException as e:
                    print(
                        f"Push to {target[0]} failed for "
                        f"{payload['geonode_id']}: {e}"
                    )
                    ok = False
                synced += ok
                failed += not ok

        if page * PAGE_SIZE >= data.get("total", 0):
            break
        page += 1

    print(f"{category}: {synced} pushed, {failed} failed.")
    return synced, failed


def build_local_payload(tif_path, category):
    """GeoNode-less payload for one local GeoTIFF: metadata + reduced values.

    year_month comes from the ``..._<YYYYMM>.tif`` suffix; returns None if it
    cannot be parsed. Values are omitted (and the gap logged loudly) when no
    boundaries file is present - without them the hub cannot build a
    publication, so this must not pass silently.
    """
    stem = os.path.basename(tif_path)[:-len(".tif")]
    ym_part = stem.split("_")[-1]
    try:
        year_month = datetime.strptime(ym_part, "%Y%m").date()
    except ValueError:
        print(f"Skipping {stem}: no YYYYMM suffix")
        return None

    payload = {
        "category": category,
        "title": stem,
        "year_month": year_month.replace(day=1).isoformat(),
    }
    if os.path.exists(TOPOJSON_PATH):
        try:
            payload["values"] = reduce_raster_to_admin_values(
                tif_path, TOPOJSON_PATH
            )
        except Exception as e:
            print(f"Could not reduce {stem} to admin values: {e}")
    else:
        print(
            f"No boundaries at {TOPOJSON_PATH}; pushing {stem} without values. "
            "Provision country.topojson so the hub can build publications."
        )
    return payload


def sync_local_to_portal(targets):
    """GeoNode-less sync: push every local GeoTIFF's values to every hub.

    Returns the number of failed pushes.
    """
    pushed = failed = 0
    for index, category in INDEX_TO_CATEGORY.items():
        directory = os.path.join(GEOTIFFS_DIR, index)
        if not os.path.isdir(directory):
            continue
        for name in sorted(os.listdir(directory)):
            if not name.endswith(".tif"):
                continue
            payload = build_local_payload(
                os.path.join(directory, name), category
            )
            if not payload:
                continue
            for target in targets:
                try:
                    ok = push_publication(
                        payload, target, include_geonode_cache=False
                    )
                except requests.exceptions.RequestException as e:
                    print(
                        f"Push to {target[0]} failed for "
                        f"{_payload_label(payload)}: {e}"
                    )
                    ok = False
                pushed += ok
                failed += not ok
    print(f"GeoNode-less sync: {pushed} pushed, {failed} failed.")
    return failed


def main():
    targets = parse_targets()
    if not targets:
        # ponytail: opt-in step — deployments without a hub just skip it.
        print(
            "DROUGHTMAP_HUB_URL/DROUGHTMAP_HUB_API_KEY not set, "
            "skipping portal sync."
        )
        return

    hosts = ", ".join(url for url, _ in targets)

    if not geonode_url:
        # GeoNode-less mode: push local rasters' values keyed by
        # category+year_month. No GeoNode read, no geonode_id.
        print(
            f"GEONODE_URL not set - GeoNode-less sync to "
            f"{len(targets)} portal(s): {hosts}"
        )
        total_failed = sync_local_to_portal(targets)
    else:
        print(f"Syncing GeoNode metadata to {len(targets)} portal(s): {hosts}")
        total_failed = 0
        for category in CATEGORIES:
            _, failed = sync_category(category, targets)
            total_failed += failed

    if total_failed:
        print(f"\n=== Portal sync finished with {total_failed} failure(s) ===")
        sys.exit(1)
    print("\n=== Portal sync completed ===")


if __name__ == "__main__":
    main()
