#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
[ "$#" -le 1 ] || exit 2
part=${1-all}
case "$part" in
    studies|numerics|all) ;;
    *) exit 2 ;;
esac
. tests/maintenance/env.sh
export LC_STRD="$PWD/build/standards"
python3 tests/science/acquire.py

contracts() {
    group=$1
    shift
    if [ "$part" = all ] || [ "$part" = "$group" ]; then
        for suite do
            python3 "tests/contract/$suite.py" "$exe"
        done
    fi
}

contracts studies motion interface allocation validation lifetimes slow_upload upload_crash supervision \
    differences compare_keys library version_pages formats text_bounds parquet_pages partitions \
    interpretation binary_edges quantities temperature reductions transform trees budget changes \
    ancestry providers provider_settings provider_access provider_late provider_quarantine domain \
    populations design_rules membership recovery pressure activity reduced_limits retention_policy \
    components damage consumer aggregate_grants access replay exchange_check stages private_replay canary

contracts numerics matrix families comparisons secondary rare_events subnormal unit_scale centres \
    nearly_affine affine_limits contrast_bounds ordinal models thresholds width math_checks \
    translation tails quantiles count_limits count_replay inversion wide_t tiny_t scaled_inputs tiny_f small_shapes normal_offsets

contracts studies browser replay_browser provider_browser record_browser provider_edits \
    owner_browser effects_browser component_browser import_browser choices_browser matrix_browser family_browser \
    member_browser result_browser digits_browser prepare_browser
