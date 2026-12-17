import time
import sys

from argparse import ArgumentParser

# In-house chain (CDP-6 D-1): regrid -> derive indices -> percentiles writes the
# STEP_0100_*_pct_rank_{region}.nc contract, then the shared tail (0301 -> 0303)
# runs unchanged. There is no NDMC GeoTIFF ingest and no percentile_source
# switch — the pipeline derives percentiles in-house for every region.
from regrid_raw import main as regrid_raw
from derive_indices import main as derive_indices
from STEP_0110_compute_inhouse_percentiles import main as step_0110
from STEP_0301_CDI_weighted_sum import main as step_0301
from STEP_0302_rank_cdi_pooled import main as step_0302
from STEP_0303_export_ranking_data_rasters import main as step_0303

"""
Runs inside the cdi container (system Python) or a host venv. Packages:
netCDF4, numpy, scipy, rasterio.
"""


def log_time(step_name, func, *args):
    start_time = time.time()
    try:
        print(f"Executing {step_name}...")
        func(*args)
    except Exception as e:
        print(f"Error in {step_name}: {e}")
        sys.exit(1)
    finally:
        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"{step_name} completed in {elapsed_time:.2f} seconds.\n")


def log_cli(step_name, func, argv):
    """Run a CLI main(argv) that returns an exit code; abort on non-zero."""
    def run():
        rc = func(argv)
        if rc:
            raise RuntimeError(f"{step_name} exited {rc}")
    log_time(step_name, run)


def main(args):
    # CDP-2 regrid + CDP-3 derive + CDP-4 percentiles — all offline, on the raw
    # months fetch_raw already acquired.
    log_cli("Regrid (CDP-2)", regrid_raw, ["--param", "all"])
    log_cli("Derive indices (CDP-3)", derive_indices, ["--param", "all"])
    log_cli("Percentiles STEP_0110 (CDP-4)", step_0110,
            ["--param", "all", "--mode", args.mode])
    # Shared tail, unchanged.
    log_time("Step 0301", step_0301)
    log_time("Step 0302", step_0302)
    log_time("Step 0303", step_0303, args)
    print("Finished processing CDI data")


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument(
        "-m", "--mode", default="recent",
        help="Export mode: 'recent' (latest month only) or 'all' (every "
             "month). Ingestion and analysis always use the full staged "
             "history regardless of this flag. Default is recent")
    main(parser.parse_args())
