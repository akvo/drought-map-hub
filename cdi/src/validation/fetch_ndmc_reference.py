"""Pin a checksummed NDMC reference snapshot for CDP-5 validation.

NDMC re-publishes its percentile files (it backfilled the whole Southern
Africa series on 11 Aug 2026). A validation report must compare against a
*fixed* reference, or its numbers drift under it. This tool downloads the
published Eswatini percentiles once into ``input_data/ndmc_reference/`` and
writes ``manifest.json`` (per file: URL, SHA256, HTTP ``Last-Modified``); a
re-run — or a third party — reuses the pinned bytes and reproduces the same
reference.

The files are region-wide (Southern Africa); CDP-5's ``compare_ndmc`` crops
them to the country window. The download is deliberately **sequential** — one
request at a time — so the run is reproducible and gentle on NDMC's server.

Usage:
    python fetch_ndmc_reference.py --region Eswatini --from 2012-01 --to latest
"""
import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import requests

# NDMC authoritative published files (CDP-S D-3; never GeoNode / cached).
NDMC_BASE = (
    "https://droughtcenter.unl.edu/Outgoing/"
    "Regional_Percentiles/Southern_Africa"
)
# param -> Regional_Percentiles dataset directory (confirmed in the NDMC
# method-references note: all four carry 2012-01 onward since the backfill).
NDMC_DATASET = {
    "esi": "era5_esi_1mn",
    "spi": "chirps_spi_3mn",
    "evi2": "evi2_1mn",
    "sm": "noah_soilm_1mn",
}
REQUEST_TIMEOUT = 120
# Guard against a misbehaving or malicious --base-url: NDMC monthly tifs are a
# few MB, so anything past this is not a reference file we should pin.
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024


def ndmc_url(dataset, year, month, base_url=NDMC_BASE):
    return f"{base_url}/{dataset}/{year}/{dataset}_{year}-{month:02d}-01.tif"


def sha256_of(data):
    return hashlib.sha256(data).hexdigest()


def month_range(start, end):
    """Inclusive list of (year, month) from 'YYYY-MM' start to end."""
    sy, sm = start
    ey, em = end
    out = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def parse_month(s, *, latest):
    """'YYYY-MM' -> (year, month); 'latest' -> the current calendar month."""
    if s == "latest":
        return latest
    try:
        d = datetime.strptime(s, "%Y-%m")
    except ValueError:
        raise SystemExit(f"Bad month '{s}', expected YYYY-MM or 'latest'.")
    return (d.year, d.month)


def load_manifest(out_dir):
    """Prior manifest by (param, year, month), for hash-drift warnings."""
    path = out_dir / "manifest.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    return {
        (f["param"], f["year"], f["month"]): f
        for f in data.get("files", [])
    }


def fetch_one(session, param, dataset, year, month, out_dir, base_url, prior):
    """Pin one file. Returns (entry | None, missing | None).

    A file already on disk is authoritative and never re-downloaded — that is
    the pin. Only a missing file is fetched; a 404 means NDMC has not
    published that month yet (recorded, not fatal).
    """
    url = ndmc_url(dataset, year, month, base_url)
    filename = f"{dataset}_{year}-{month:02d}-01.tif"
    dest = out_dir / filename
    key = (param, year, month)

    if dest.exists() and dest.stat().st_size > 1000:
        digest = sha256_of(dest.read_bytes())
        was = prior.get(key)
        if was and was.get("sha256") and was["sha256"] != digest:
            print(f"  WARN {filename}: on-disk bytes differ from manifest")
        last_modified = was.get("last_modified") if was else None
        return {
            "param": param, "dataset": dataset, "year": year, "month": month,
            "url": url, "filename": filename, "sha256": digest,
            "last_modified": last_modified, "size": dest.stat().st_size,
        }, None

    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    if resp.status_code == 404:
        print(f"  miss {filename}: not published (404)")
        return None, {"param": param, "year": year, "month": month, "url": url}
    resp.raise_for_status()

    declared = resp.headers.get("Content-Length")
    if declared and declared.isdigit() and int(declared) > MAX_DOWNLOAD_BYTES:
        raise SystemExit(
            f"{filename}: server declares {declared} B, over the "
            f"{MAX_DOWNLOAD_BYTES} B cap"
        )
    data = resp.content
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise SystemExit(
            f"{filename}: downloaded {len(data)} B, over the "
            f"{MAX_DOWNLOAD_BYTES} B cap"
        )
    digest = sha256_of(data)
    tmp = dest.with_suffix(".tif.tmp")
    tmp.write_bytes(data)
    tmp.rename(dest)

    was = prior.get(key)
    if was and was.get("sha256") and was["sha256"] != digest:
        print(f"  WARN {filename}: NDMC re-published since pin (hash changed)")
    print(f"  pin  {filename} ({len(data)} B)")
    return {
        "param": param, "dataset": dataset, "year": year, "month": month,
        "url": url, "filename": filename, "sha256": digest,
        "last_modified": resp.headers.get("Last-Modified"),
        "size": len(data),
    }, None


def fetch_reference(region, start, end, params, out_dir, base_url=NDMC_BASE):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    prior = load_manifest(out_dir)

    files, missing = [], []
    session = requests.Session()
    for param in params:
        dataset = NDMC_DATASET[param]
        print(f"[{param}] {dataset}")
        for year, month in month_range(start, end):
            entry, miss = fetch_one(
                session, param, dataset, year, month,
                out_dir, base_url, prior,
            )
            if entry:
                files.append(entry)
            if miss:
                missing.append(miss)

    manifest = {
        "region": region,
        "base_url": base_url,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "from": f"{start[0]}-{start[1]:02d}",
        "to": f"{end[0]}-{end[1]:02d}",
        "params": params,
        "files": files,
        "missing": missing,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"\nPinned {len(files)} file(s), {len(missing)} not published. "
          f"Manifest: {out_dir / 'manifest.json'}")
    return manifest


def main(argv=None):
    today = date.today()
    parser = argparse.ArgumentParser(description="Pin an NDMC reference.")
    parser.add_argument("--region", default="Eswatini")
    parser.add_argument("--from", dest="start", default="2012-01")
    parser.add_argument("--to", dest="end", default="latest")
    parser.add_argument(
        "--params", default="esi,spi,evi2,sm",
        help="comma-separated: " + ",".join(NDMC_DATASET),
    )
    parser.add_argument("--out", default="input_data/ndmc_reference/")
    parser.add_argument("--base-url", default=NDMC_BASE)
    args = parser.parse_args(argv)

    params = [p.strip() for p in args.params.split(",") if p.strip()]
    unknown = [p for p in params if p not in NDMC_DATASET]
    if unknown:
        raise SystemExit(f"Unknown param(s): {unknown}")

    latest = (today.year, today.month)
    start = parse_month(args.start, latest=latest)
    end = parse_month(args.end, latest=latest)
    if start > end:
        raise SystemExit(f"--from {args.start} is after --to {args.end}.")

    fetch_reference(args.region, start, end, params, args.out, args.base_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
