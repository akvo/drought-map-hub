#!/usr/bin/env python3
"""CDP-1 raw-data fetch CLI — the in-house replacement for the NDMC download.

Fetches, for the configured bbox and a month range, the raw monthly fields the
four CDI inputs need, one bbox-subset file per month under input_data/raw/.
Idempotent and resumable: a re-run fetches only missing months (D-7). Called by
background-jobs/job_01_fetch-raw.sh, the pipeline's sole acquisition step (D-5).

    python fetch_raw.py --param spi --from 1986-01 --to 2026-09
    python fetch_raw.py --param all --from 2012-01 --to 2026-10 [--force] [--dry-run]

exit 0 = every requested month is present or not-yet-published (skipped);
exit 1 = one or more months failed for a real reason (network/auth/corrupt).
Design: docs/global-dih/1-cdi-data-pipeline/CDP-1_raw-data-fetch.md
"""
from __future__ import annotations

import json
import sys
import time
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path

from libs.config_reader import ConfigParser
from libs.fetch_sources import (
    PARAM_PROVIDER,
    PROVIDERS,
    SourceNotAvailable,
    bounds_from_config,
    fetch_era5land_year,
    missing_months,
    month_range,
    output_path,
    viirs_sensors_for,
)

HERE = Path(__file__).resolve().parent
RAW_DIR = (HERE / ".." / ".." / "input_data" / "raw").resolve()
PARAMS = ("spi", "sm", "esi", "evi2")
RETRIES = 3  # per month, exponential backoff (UAC §2)


def _slug(region: str) -> str:
    return region.strip().lower().replace(" ", "_")


def _targets(param, year, month):
    """(output_path, sensor) pairs for one month — two for EVI2 in the overlap."""
    if param == "evi2":
        return [(output_path(RAW_DIR, param, REGION, year, month, s), s)
                for s in viirs_sensors_for(year, month)]
    return [(output_path(RAW_DIR, param, REGION, year, month), None)]


def _retry(call):
    """Run call() with 3× exponential backoff (UAC §2). SystemExit (credential/
    licence) is fatal, not retryable. Raises on the final failure."""
    for attempt in range(RETRIES):
        try:
            return call()
        except (SystemExit, SourceNotAvailable):
            raise  # fatal / not-yet-published: no point retrying
        except Exception:  # noqa: BLE001 — transient network/server errors
            if attempt == RETRIES - 1:
                raise
            time.sleep(2 ** attempt)


def _run_param(param, months, force, dry_run) -> list:
    todo = months if force else missing_months(RAW_DIR, param, REGION, months)
    print(f"[{param}] {len(todo)}/{len(months)} month(s) to fetch"
          f"{' (force)' if force else ''}")
    if dry_run:
        for y, m in todo:
            print(f"  would fetch {y}-{m:02d}")
        return []
    if param == "esi":
        return _run_esi(todo)
    return _run_per_month(param, todo)


def _run_per_month(param, todo) -> list:
    fn = PROVIDERS[PARAM_PROVIDER[param]]
    failures = []
    for y, m in todo:
        for out, sensor in _targets(param, y, m):
            label = f"{y}-{m:02d}" + (f"_{sensor}" if sensor else "")
            try:
                _retry(lambda: fn(y, m, BOUNDS, out, sensor=sensor))
                print(f"  {out.name}")
            except SourceNotAvailable as exc:  # not published yet — skip, not fail
                print(f"  SKIP {param} {label}: {str(exc)[:200]}")
            except Exception as exc:  # noqa: BLE001 — record, keep going
                print(f"  FAILED {param} {label}: {str(exc)[:200]}",
                      file=sys.stderr)
                failures.append(label)
    return failures


def _run_esi(todo) -> list:
    """ESI: one CDS request per YEAR (D-3), not per month — CDS queues each
    request. The multi-month response is sliced into per-month files inside
    fetch_era5land_year()."""
    by_year = {}
    for y, m in todo:
        by_year.setdefault(y, []).append(m)
    failures = []
    for year, yr_months in sorted(by_year.items()):
        try:
            written = _retry(
                lambda: fetch_era5land_year(year, yr_months, BOUNDS,
                                            RAW_DIR, REGION))
            for p in written:
                print(f"  {p.name}")
        except Exception as exc:  # noqa: BLE001 — record, keep going
            print(f"  FAILED esi {year} {sorted(yr_months)}: "
                  f"{str(exc)[:200]}", file=sys.stderr)
            failures.extend(f"{year}-{m:02d}" for m in yr_months)
    return failures


def _write_log(results: dict) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    log_path = RAW_DIR / "fetch_log.json"
    log = {}
    if log_path.exists():
        try:
            log = json.loads(log_path.read_text())
        except ValueError:
            log = {}
    now = datetime.now(timezone.utc).isoformat()
    for param, info in results.items():
        log[param] = {
            "last_run": now,
            "requested": info["requested"],
            "failures": info["failures"],
        }
    log_path.write_text(json.dumps(log, indent=2))


def main(argv=None) -> int:
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--param", required=True,
                    choices=("spi", "sm", "esi", "evi2", "all"))
    ap.add_argument("--from", dest="from_ym", required=True, help="YYYY-MM")
    ap.add_argument("--to", dest="to_ym", required=True, help="YYYY-MM")
    ap.add_argument("--force", action="store_true",
                    help="re-fetch months already on disk")
    ap.add_argument("--dry-run", action="store_true",
                    help="list what would be fetched, fetch nothing")
    args = ap.parse_args(argv)

    config = ConfigParser()
    global REGION, BOUNDS
    REGION = _slug(config.get("region_name"))
    BOUNDS = bounds_from_config(config.get("bounds"))

    months = month_range(args.from_ym, args.to_ym)
    params = PARAMS if args.param == "all" else (args.param,)

    results, any_fail = {}, False
    for param in params:
        failures = _run_param(param, months, args.force, args.dry_run)
        results[param] = {"requested": len(months), "failures": failures}
        any_fail = any_fail or bool(failures)

    if not args.dry_run:
        _write_log(results)
    if any_fail:
        print("One or more months failed; see failures above.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
