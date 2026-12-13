#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
export LC_STRD="$PWD/build/standards"
python3 tests/science/acquire.py
for suite in motion interface allocation validation lifetimes slow_upload supervision differences compare_keys library version_pages formats text_bounds parquet_pages partitions interpretation binary_edges quantities temperature reductions transform trees budget changes ancestry providers provider_settings provider_access provider_late provider_quarantine domain populations design_rules matrix families comparisons membership secondary rare_events subnormal unit_scale centres nearly_affine affine_limits contrast_bounds ordinal models thresholds width math_checks translation tails quantiles count_limits inversion wide_t tiny_t recovery pressure activity reduced_limits retention_policy components damage consumer aggregate_grants access replay stages private_replay canary; do
    python3 "tests/contract/$suite.py" "$exe"
done
for test in browser replay_browser provider_browser record_browser provider_edits owner_browser component_browser import_browser choices_browser matrix_browser family_browser member_browser result_browser digits_browser prepare_browser; do
    python3 "tests/contract/$test.py" "$exe"
done
