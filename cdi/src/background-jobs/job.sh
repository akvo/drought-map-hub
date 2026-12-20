#!/bin/bash

# Processing mode: "recent" (last 2 years, for post-refactor validation) or
# "all" (full 2012-present history, for VM production deployment).
# --refresh (anywhere in the args) pulls the hub config at run start; without
# it the run uses the config already on disk. Strip the flag out first so it
# never shifts MODE or the rebuild-baseline <year> positional.
REFRESH=false
_args=()
for _a in "$@"; do
    case "$_a" in
        --refresh) REFRESH=true ;;
        *) _args+=("$_a") ;;
    esac
done
set -- "${_args[@]}"
MODE=${1:-recent}

# Get the root directory of the project
root_path="$(dirname "$(dirname "$(dirname "$(realpath "$0")")")")"

# Load environment variables from .env if present (dev/host runs). In the cdi
# container the compose `environment:` block already provides these and
# `docker exec` inherits them, so a missing file is fine.
if [ -f "$root_path/.env" ]; then
  export $(grep -v '^#' "$root_path/.env" | xargs)
fi

# Change to the directory of the script
cd "$(dirname "$0")"

# Ensure scaffolding dirs exist (container builds / prod named volumes start empty).
mkdir -p ../../logs ../../input_data ../../output_data

# Config delivery over HTTP (CDP-6 D-4). In a split deploy (k8s hub + separate
# CDI VM) there is no shared filesystem for post-installation.sh to cp across,
# so the hub owns the two per-country files (section 4.1) and we pull them on
# demand (--refresh). The config rarely changes, so a normal run reuses the
# on-disk copy; pass --refresh after a setup/config change to re-pull.
# Unset creds => use whatever is already on disk (co-located dev / offline
# rerun). A non-2xx or empty body aborts the run rather than computing on a
# stale config.
# ponytail: first hub only — DROUGHTMAP_HUB_URL may list several (push mirrors),
# but the config source is one. Per-tenant config source is MT-11.
pull_config_from_hub() {
    local hub_url="${DROUGHTMAP_HUB_URL%%,*}"
    local hub_key="${DROUGHTMAP_HUB_API_KEY%%,*}"
    hub_url="${hub_url%/}"
    if [ -z "$hub_url" ] || [ -z "$hub_key" ]; then
        echo "Hub creds unset; using on-disk config."
        return 0
    fi

    mkdir -p "$root_path/config"
    local pairs=(
        "cdi/project-settings:$root_path/config/cdi_project_settings.json"
        "cdi/country-topojson:$root_path/config/country.topojson"
    )
    local pair endpoint dest tmp
    for pair in "${pairs[@]}"; do
        endpoint="${pair%%:*}"
        dest="${pair##*:}"
        tmp="${dest}.tmp"
        if ! curl -fsS -H "X-API-KEY: $hub_key" \
                "$hub_url/api/v1/$endpoint" -o "$tmp"; then
            echo "Failed to pull $endpoint from hub ($hub_url); aborting." >&2
            rm -f "$tmp"
            exit 1
        fi
        if [ ! -s "$tmp" ]; then
            echo "Empty response for $endpoint from hub; aborting." >&2
            rm -f "$tmp"
            exit 1
        fi
        mv "$tmp" "$dest"
        echo "Pulled $endpoint -> $dest"
    done
}
if [ "$REFRESH" = true ]; then
    pull_config_from_hub
else
    echo "Config refresh skipped (pass --refresh to pull config from hub)."
fi

# Host runs (Rundeck + venv) don't get the docker bind-mount that maps
# config/cdi_project_settings.json onto the scripts' .conf, so region/bounds/
# weights would stay stale. Sync it here so there's one source of truth
# regardless of how the pipeline is launched (host or container).
client_conf="$root_path/config/cdi_project_settings.json"
runtime_conf="$root_path/src/cdi-scripts/cdi_project_settings.conf"
if [ -f "$client_conf" ] && ! cmp -s "$client_conf" "$runtime_conf"; then
    cp "$client_conf" "$runtime_conf"
    echo "Synced client config -> cdi_project_settings.conf"
fi

source ./utils.sh
# No NDMC download here (D-8): the pipeline holds zero NDMC code. NDMC's
# published reference files are fetched only by the CDP-5 self-validation
# harness in cdi/src/validation/, never by the pipeline.
source ./job_01_fetch-raw.sh
source ./job_02_run_cdi.sh
source ./job_03_upload_to_geonode.sh
source ./job_04_sync_to_portal.sh

echo "Running pipeline in MODE=${MODE}"

# Yearly baseline roll-forward (CDP-4 / CDP-6): freeze a new vintage and exit.
# Manual, explicit, needs an approval before the new vintage goes live — never
# on the schedule. Runs on the index cache already on disk; no fetch, no export.
if [ "$MODE" = "rebuild-baseline" ]; then
    END_YEAR="${2:?Usage: job.sh rebuild-baseline <year>, e.g. 2026}"
    activate_python_env
    PY=$(python_bin) || { echo "No Python interpreter."; exit 1; }
    ( cd ../cdi-scripts && "${PY}" -u STEP_0110_compute_inhouse_percentiles.py \
        --rebuild-baseline --end-year "${END_YEAR}" )
    rc=$?
    deactivate_python_env
    exit $rc
fi

# Exit if wget, pup, and curl aren't available
for cmd in wget pup curl; do
    if ! command -v $cmd &>/dev/null; then
        echo "$cmd could not be found, please install it to proceed."
        exit 1
    fi
done
echo "All required commands are available."

# Function to get weight values from config file
get_weight_from_config() {
    local dataset_name="$1"
    local config_file="$root_path/src/cdi-scripts/cdi_project_settings.conf"

    if [ ! -f "$config_file" ]; then
        echo "Config file not found: $config_file" >&2
        return 1
    fi

    # Extract weight value using grep and sed
    local weight=$(grep -A 10 '"weights"' "$config_file" | grep "\"$dataset_name\"" | sed 's/.*: *\([0-9.]*\).*/\1/')

    if [ -z "$weight" ]; then
        echo "0"
    else
        echo "$weight"
    fi
}

# Function to check if weight is greater than 0
is_weight_positive() {
    local weight="$1"
    # Use awk to handle floating point comparison
    awk -v w="$weight" 'BEGIN { exit (w <= 0) }'
}

# Data acquisition (generic — any region). The pipeline derives percentiles
# in-house from raw sources for every region; there is no NDMC "mode" (D-8).
# NDMC published ready-made maps for Southern Africa only, so a global
# deployment cannot depend on it. NDMC reference files are fetched only by the
# CDP-5 validation harness (cdi/src/validation/), never by the pipeline.
# Per-layer weight gating (weight 0 = skip) lives inside fetch_raw_data (D-7).
fetch_raw_data "$MODE" || fetch_failed=1

cleanup_output_data

run_cdi_scripts "$MODE"

# GeoNode upload is the expensive network step. Set ENABLE_GEONODE_UPLOAD=false
# (in .env or the environment) to skip it on runs that don't need it, e.g. the
# rasters are already in GeoNode or this run only produces local GeoTIFFs.
# Default true keeps the normal behaviour.
ENABLE_GEONODE_UPLOAD=${ENABLE_GEONODE_UPLOAD:-true}

if [ -z "${GEONODE_URL:-}" ]; then
    # GeoNode-less mode: no raster store to upload to. The portal sync pushes
    # each local raster's per-admin values to the hub directly (keyed by
    # category+year_month), so the hub still gets everything it needs and the
    # run does not hard-fail just because GeoNode is not configured.
    echo "GEONODE_URL not set, skipping GeoNode upload (GeoNode-less mode)."
elif [ "$ENABLE_GEONODE_UPLOAD" = "true" ]; then
    # A failed upload (e.g. GeoNode briefly down) must not skip the portal
    # sync: whatever GeoNode already holds should still reach the hub. Record
    # the failure, run the sync, then exit non-zero so the run is flagged.
    upload_to_geonode || upload_failed=1
else
    echo "ENABLE_GEONODE_UPLOAD=$ENABLE_GEONODE_UPLOAD, skipping GeoNode upload."
fi

sync_geonode_to_portal

if [ -n "${fetch_failed:-}" ]; then
    echo "Pipeline finished, but raw fetch had failures (see fetch_log.json)."
    exit 1
fi

if [ -n "${upload_failed:-}" ]; then
    echo "Pipeline finished, but GeoNode upload had failures (see ../../logs/upload_failures.json)."
    exit 1
fi
