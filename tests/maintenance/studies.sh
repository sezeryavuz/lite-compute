#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
[ "$#" -le 1 ] || exit 2
part=${1-all}
case "$part" in
    rest|browser|studies|estimators|distributions|numerics|all) ;;
    *) exit 2 ;;
esac
. tests/maintenance/env.sh
export LC_STRD="$PWD/build/standards"
if [ "$part" != distributions ] && [ "$part" != browser ]; then
    python3 tests/science/acquire.py
fi

contracts() {
    group=$1
    shift
    # Preserve the combined entry points used by local checkouts.
    case "$part:$group" in
        all:*|studies:rest|studies:browser|numerics:estimators|numerics:distributions) ;;
        *) [ "$part" = "$group" ] || return 0 ;;
    esac
    for suite do
        python3 "tests/contract/$suite.py" "$exe"
    done
}

contracts rest motion installation interface allocation validation lifetimes slow_upload upload_crash supervision \
    differences compare_keys compare_visits compare_evaluations library version_pages formats text_bounds parquet_pages partitions \
    interpretation binary_edges quantities temperature reductions transform matching key_names selection_bounds numeric_levels unit_labels trees budget changes \
    ancestry providers provider_settings provider_access provider_metadata provider_sharing provider_late provider_quarantine domain \
    populations design_rules membership recovery pressure activity reduced_limits retention_policy \
    components damage consumer receipt_checks aggregate_grants access replay exchange_check runtime_identity stages private_replay canary overview

contracts estimators matrix families family_probabilities family_replay comparisons secondary rare_events subnormal unit_scale centres \
    nearly_affine affine_limits contrast_bounds ordinal rank_balance rank_order models thresholds width math_checks \
    translation regression_scale order_statistics

contracts distributions tails quantiles count_limits count_replay inversion wide_t tiny_t \
    scaled_inputs tiny_f small_shapes normal_offsets

contracts browser browser samples_browser replay_browser verification_browser provider_browser provider_transfer_browser provider_export_browser record_browser provider_edits \
    owner_browser effects_browser summary_browser counts_browser count_changes_browser contrast_changes_browser visits_browser evaluations_browser omnibus_changes_browser variance_browser variance_controls_browser component_browser import_browser consent_browser navigation_browser version_browser jobs_browser choices_browser matrix_browser association_changes_browser family_browser \
    member_browser result_browser digits_browser coefficients_browser prepare_browser matching_browser selection_bounds_browser numeric_levels_browser quoted_browser unit_labels_browser exact_changes_browser line_browser overview_browser
