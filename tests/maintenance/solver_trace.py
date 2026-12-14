"""Trace the independent solutions of the fixed, synthetic balanced regression."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "tests/science"), str(root / "workers")]
from factorial_diagnostics import same
from factorial_tails import compare_fit
from refinement import cells, copies, edge, n, neighbors, projections

# This is a test-only subprocess. No choice of library target or diagnostic
# logging is exposed to the application, its workers or a study recipe.
targets = {
    "Haswell",
    "Katmai",
    "Cooperlake",
    "SkylakeX",
    "SapphireRapids",
    "Zen",
    "Nehalem",
    "Sandybridge",
    "Prescott",
    "Barcelona",
    "ARMV8",
    "NeoverseN1",
    "NeoverseV1",
    "NeoverseV2",
    "CortexA57",
    "CortexA72",
    "CortexA76",
    "ThunderX2T99",
}


def reported_targets(data):
    lookup = {target.lower(): target for target in targets}
    found = re.findall(r"^Core: ([0-9A-Za-z]{1,32})$", data, re.MULTILINE)
    return [lookup.get(item.lower(), "unclassified") for item in found]


def trial():
    import linear
    from statistics_worker import plain

    np = linear.np
    x, z, error = np.tile(cells, (copies, 1)).astype(np.float64).T
    y = 10 + 2 * x - 3 * z + error

    class Study:
        def __init__(self):
            self.n = n
            self.kind = "linear"
            self.r = {"predictors": ["x", "z"]}
            self.unit = "mV"
            self.y = "y"
            self.cols = {key: {"unit": "1"} for key in ("x", "z")}
            self.warnings = []
            self.data = {"_id": range(1, n + 1)}
            self.count = 0

        def vector(self, name):
            return {"x": x, "z": z, "y": y}[name].copy()

        def point(self, row):
            i = row["record"] - 1
            assert i == self.count
            same(row["fitted"], float(y[i] - error[i]))
            same(row["residual"], float(error[i]))
            same(row["leverage"], 3 / n)
            same(row["cook"], 1 / (n - 3))
            assert not row["influential"]
            self.count += 1

    # A diagonal triangular factor suffices for this orthogonal fixture.
    # The first three columns and the centered response are exactly integral.
    design = np.column_stack((np.ones(n), x, z))
    r = math.sqrt(n) * np.eye(3)
    refine = linear.refine
    for offset in neighbors():
        guess = np.array([float(offset), 2, -3])
        result = refine(design, y - 10, r, guess)
        exact, rounded = projections(offset)
        assert exact[0] != 0 and (result[0] == guess[0]) == (rounded[0] == 0)
        assert result[1:].tolist() == [2, -3]

    stages = []

    def observe(matrix, response, factor, beta):
        assert np.array_equal(matrix, design) and np.array_equal(response, y - 10)
        corrected = refine(matrix, response, factor, beta)
        stages.append((beta.copy(), corrected.copy()))
        return corrected

    data = Study()
    with patch.object(linear, "refine", side_effect=observe):
        fit = linear.fit(data)
    assert data.count == n and len(stages) == 2
    # Apply the same JSON number conversion as the worker boundary before
    # using the independent comparison for exported estimates.
    compare_fit(plain(fit))
    same(fit["orthogonality"], 0)
    same(fit["qrDifference"], 0)
    assert fit["r2"] == 13 / 14
    before, after = zip(*stages, strict=True)
    delta = np.abs(after[0] - after[1])
    assert float(delta.max()) == fit["qrDifference"]
    for pair in after:
        for actual, expected in zip(pair, (0, 2, -3), strict=True):
            same(actual, expected)
    # A nonzero intercept gap can occur whether or not both estimates are
    # inside the shorter rounding interval. Report the actual classification.
    print(
        json.dumps(
            dict(
                before=[arr.tolist() for arr in before],
                corrected=[arr.tolist() for arr in after],
                discrepancy=fit["qrDifference"],
                components=[bool(value) for value in delta],
                inside=[abs(float(arr[0])) <= edge for arr in after],
                restored=[float(arr[0]) + 10 for arr in after],
            ),
            allow_nan=False,
        )
    )


def run(target=""):
    env = {key: "1" for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")}
    env["OPENBLAS_VERBOSE"] = "2"
    if target:
        assert target == "Haswell"
        env["OPENBLAS_CORETYPE"] = target.upper()
    proc = subprocess.run(
        [sys.executable, "-IB", Path(__file__).resolve(), "--trial"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        text=True,
        env=env,
        timeout=120,
    )
    labels = reported_targets(proc.stderr)
    values = json.loads(proc.stdout)
    print(
        "Balanced regression",
        json.dumps(
            dict(
                request=target or "auto",
                reported=labels,
                **values,
            ),
            sort_keys=True,
            allow_nan=False,
        ),
    )
    return labels


def check():
    sample = "Core: neoversen1\nCore: SkylakeX\nCore: Unknown\nextra\nCore: not a target\n"
    assert reported_targets(sample) == ["NeoverseN1", "SkylakeX", "unclassified"]
    labels = run()
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        return
    # Only try the documented Haswell target on capable Linux x86-64 CPUs.
    # No flags or host identities are printed. A request need not be honored.
    if labels and all(x in {"Cooperlake", "SkylakeX", "SapphireRapids", "Zen"} for x in labels):
        with Path("/proc/cpuinfo").open() as stream:
            flags = [set(line.split(":", 1)[1].split()) for line in stream if line.startswith("flags")]
        if flags and all({"avx2", "fma", "bmi1", "bmi2"} <= f for f in flags):
            run("Haswell")


if __name__ == "__main__":
    if sys.argv[1:] == ["--trial"]:
        trial()
    else:
        assert len(sys.argv) == 1
        check()
