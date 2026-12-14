#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
. tests/maintenance/env.sh
ruff check --no-cache workers packaging tests examples
ruff format --no-cache --check workers packaging tests examples
for file in web/*.js; do node --check "$file"; done
node tests/maintenance/upload.cjs
make check
./litecompute probe
python3 -B tests/contract/motion.py ./litecompute
python3 -B tests/maintenance/client_workflow.py ./litecompute
go test ./internal/exact -run '^$' -fuzz '^FuzzParser$' -fuzztime=5s -parallel=2
python3 -IB tests/maintenance/compiler.py
python3 -IB tests/maintenance/transfers.py
python3 -IB tests/maintenance/offline_inputs.py
python3 -IB tests/maintenance/image_inputs.py
python3 -IB tests/maintenance/image_probe.py
python3 -IB tests/maintenance/meter.py
python3 -IB tests/maintenance/driver_reads.py
python3 -IB tests/performance/study_identity.py
python3 -IB tests/performance/estimate_digest.py | cmp - testdata/worker-cores.json
python3 tests/maintenance/events.py
python3 -IB tests/maintenance/suites.py
python3 tests/performance/guards.py
python3 tests/performance/exceeded.py
python3 tests/performance/report.py docs/evidence/cold-*.jsonl docs/evidence/run-*.jsonl docs/evidence/spill-*.jsonl >/dev/null
python3 tests/performance/report.py --require-drills docs/evidence/spill-large-mac-368aaf3.jsonl >/dev/null
python3 tests/maintenance/runbooks.py
python3 tests/maintenance/repository.py
python3 tests/maintenance/artwork.py
python3 tests/maintenance/usage.py
python3 tests/maintenance/evidence.py
python3 -IB tests/maintenance/observations.py
python3 -IB tests/maintenance/runner_observations.py
python3 -IB tests/maintenance/solver_observations.py
python3 -IB tests/maintenance/target_observations.py
python3 -IB tests/maintenance/container_targets.py
python3 -IB tests/maintenance/dispatch_observations.py
python3 -I -B tests/maintenance/cgroups.py
case "$target" in
    linux-*) "build/$target/python/bin/python3" -I -B tests/maintenance/cgroups.py --worker ;;
esac
python3 tests/maintenance/apispec.py
python3 -IB tests/science/reference_rank_order.py | cmp - testdata/rank-order.json
python3 -IB tests/science/reference_order_statistics.py | cmp - testdata/order-statistics.json
python3 -IB tests/science/order_limits.py | cmp - testdata/order-limits.json
python3 -IB tests/science/family_tails.py | cmp - testdata/family-tails.json
python3 -IB tests/science/check_order_statistics.py
python3 -IB tests/science/reference_rank_balance.py | cmp - testdata/rank-balance.json
python3 -IB tests/science/study_bytes.py | cmp - testdata/study-bytes.json
python3 -IB tests/science/range_grid.py
python3 -IB tests/science/fitted_changes.py
python3 -IB tests/science/diagnostic_overview.py
python3 -IB tests/science/extrema_targets.py
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 \
    "build/$target/python/bin/python3" -IB tests/science/extrema.py
python3 tests/science/range_reference.py | cmp - tests/science/range.json
python3 tests/science/range_reference.py --unequal | cmp - tests/science/range-unequal.json
"build/$target/python/bin/python3" -IB tests/science/check_ranks.py
"build/$target/python/bin/python3" -IB tests/science/check_rank_order.py
"build/$target/python/bin/python3" -IB tests/science/check_adjustments.py
"build/$target/python/bin/python3" -IB tests/science/range_check.py
"build/$target/python/bin/python3" -IB tests/maintenance/row_streams.py
python3 -IB tests/science/accumulator.py
python3 -IB tests/science/centred_checks.py
python3 -IB tests/science/reference_affine_limits.py
python3 -IB tests/science/tiny.py
python3 -IB tests/science/factorial_tails.py
python3 -IB tests/science/refinement.py
"build/$target/python/bin/python3" -IB tests/maintenance/solver_trace.py
python3 -IB tests/science/reference_unit_scale.py
python3 -IB tests/science/fit_scales.py
python3 -IB tests/science/continuous.py
python3 -IB tests/science/scaled_limits.py
python3 -IB tests/science/shape_limits.py | cmp - tests/science/shape_limits.json
python3 -IB tests/science/check_shapes.py
python3 -IB tests/science/shape_inverses.py | cmp - tests/science/shape_inverses.json
python3 -IB tests/science/reference_normal_offsets.py | cmp - tests/science/normal_offsets.json
python3 -IB tests/science/quantile_reference.py
python3 -IB tests/science/count_bounds.py
python3 -IB tests/science/conditional.py | cmp - tests/science/conditional.tsv
python3 -IB tests/science/conditioning.py | cmp - tests/science/conditioning.json
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/science/ordering.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/odds_fault.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/solver_fault.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/student_fault.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/scaled_fault.py
python3 tests/science/legacy.py | cmp - testdata/legacy.json
python3 -IB tests/science/spill_bytes.py | cmp - testdata/spill-bytes-laptop.json
python3 tests/science/spill_reference.py | cmp - testdata/spill.json
python3 -IB tests/science/partition_reference.py | cmp - tests/science/partitions.json
make bundle
sh tests/maintenance/package.sh
sh tests/maintenance/rebuild.sh
python3 -B tests/maintenance/fault_binary.py "$exe"
