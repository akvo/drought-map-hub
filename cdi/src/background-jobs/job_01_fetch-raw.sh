#!/bin/bash

# CDP-1 / D-5: raw-data fetch. The thin shell wrapper (orchestration); the
# fetch itself is Python (cdi-scripts/fetch_raw.py), exactly like
# job_02_run_cdi.sh wraps STEP_0000. This is the pipeline's sole acquisition
# step for every region (D-8) — it replaces the NDMC download, which covered
# Southern Africa only.
#
# Weight gating: a layer whose weight is 0 is skipped (EPIC-2 D-7). The month
# range comes from MODE: "recent" = last ~1 year, "all" = full history from
# DATA_START_YEAR.

DATA_START_YEAR=${DATA_START_YEAR:-2012}  # NDMC export window; overridable

fetch_raw_data() {
    local MODE=${1:-recent}
    local to_ym from_ym
    to_ym="$(date -u +%Y-%m)"
    if [ "$MODE" = "all" ]; then
        from_ym="${DATA_START_YEAR}-01"
    else
        from_ym="$(date -u -d '1 year ago' +%Y-01 2>/dev/null || date -u +%Y-01)"
    fi

    activate_python_env
    local PY
    PY=$(python_bin) || { echo "Raw fetch failed: no Python interpreter."; exit 1; }

    local rc=0
    for param in esi evi2 spi sm; do
        local weight
        weight=$(get_weight_from_config "$param")
        if ! is_weight_positive "$weight"; then
            echo "${param} weight (${weight}) = 0, skipping raw fetch"
            continue
        fi
        echo "Fetching raw ${param} ${from_ym}..${to_ym} (weight ${weight})"
        if ! "${PY}" -u ../cdi-scripts/fetch_raw.py \
                --param "$param" --from "$from_ym" --to "$to_ym"; then
            echo "Raw fetch reported failures for ${param}" >&2
            rc=1
        fi
    done

    deactivate_python_env
    return $rc
}
