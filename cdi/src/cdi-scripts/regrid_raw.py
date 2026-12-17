#!/usr/bin/env python3
"""CDP-2 step 4 driver: regrid fetched raw sources onto the 0.05-degree grid.

Reads the native-grid month files fetch_raw.py wrote under
input_data/raw/{PARAM}/ and writes config-grid files under
working_data/regrid/{PARAM}/ (CDP-2 section 3) -- the input CDP-4 percentiles
consume. Idempotent and resumable like fetch_raw: a present output is skipped
unless --force. Runs on files already on disk; no network.

    python regrid_raw.py --param all [--force] [--dry-run]
    python regrid_raw.py --param sm --force

exit 0 = every present raw file is regridded (or skipped); exit 1 = one or
more files failed (unreadable / missing variable / bad grid).
Design: docs/global-dih/1-cdi-data-pipeline/CDP-2_grid-bounds-regrid.md
"""
import sys
from argparse import ArgumentParser
from pathlib import Path

from libs.config_reader import ConfigParser
from libs.regrid import PARAM_REGRID, regrid_file

HERE = Path(__file__).resolve().parent
RAW_DIR = (HERE / ".." / ".." / "input_data" / "raw").resolve()
REGRID_DIR = (HERE / ".." / ".." / "working_data" / "regrid").resolve()
PARAMS = tuple(PARAM_REGRID)


def _present(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


def _slug(region: str) -> str:
    return region.strip().lower().replace(" ", "_")


def _run_param(param, region, bounds, force, dry_run) -> list:
    src_dir = RAW_DIR / param.upper()
    out_dir = REGRID_DIR / param.upper()
    # Region-filtered, like derive_indices / STEP_0110: a shared raw/ dir may
    # still hold another instance's months (or legacy pre-fix caches), and
    # those must not be regridded against this region's grid — nor fail the run.
    raw_files = (sorted(src_dir.glob(f"{param}_{region}_*.nc"))
                 if src_dir.is_dir() else [])
    todo = [f for f in raw_files
            if force or not _present(out_dir / f.name)]
    print(f"[{param}] {len(todo)}/{len(raw_files)} file(s) to regrid"
          f"{' (force)' if force else ''}")
    failures = []
    for src in todo:
        out = out_dir / src.name
        if dry_run:
            print(f"  would regrid {src.name}")
            continue
        try:
            regrid_file(src, param, bounds, out)
            print(f"  {out.name}")
        except Exception as exc:  # noqa: BLE001 — record, keep going
            print(f"  FAILED {param} {src.name}: {str(exc)[:200]}",
                  file=sys.stderr)
            failures.append(src.name)
    return failures


def main(argv=None) -> int:
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--param", required=True,
                    choices=PARAMS + ("all",))
    ap.add_argument("--force", action="store_true",
                    help="re-regrid files already present")
    ap.add_argument("--dry-run", action="store_true",
                    help="list what would be regridded, write nothing")
    args = ap.parse_args(argv)

    config = ConfigParser()
    bounds = config.get("bounds")
    region = _slug(config.get("region_name"))
    params = PARAMS if args.param == "all" else (args.param,)

    any_fail = False
    for param in params:
        failures = _run_param(param, region, bounds, args.force, args.dry_run)
        any_fail = any_fail or bool(failures)

    if any_fail:
        print("One or more files failed; see above.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
