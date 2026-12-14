# SPDX-License-Identifier: Apache-2.0
"""Inject solver failures in an isolated test process. No test hooks in production."""

import json
import math
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
import linear
import statistics_worker
from common import Reject


def powers():
    # Exercise every representable binary exponent, including the smallest
    # subnormal. The normalization must be reversible on the given data.
    for exponent in range(-1074, 1024):
        value = math.ldexp(1.0, exponent)
        original = linear.np.array([-value, 0.0, value])
        normalized = original.copy()
        shift = linear.shift(original)
        assert shift == (exponent if abs(exponent) > 200 else 0)
        linear.normalize(normalized, shift)
        assert math.ldexp(1.0, -200) <= normalized[2] <= math.ldexp(1.0, 200)
        assert [linear.restore(x, shift) for x in normalized] == list(original)
    for values in [
        [math.ldexp(1.0, 800), math.ldexp(1.0, -800)],
        [math.ldexp(1.0, 600), math.ldexp(1.1, -470)],
    ]:
        column = linear.np.asarray(values)
        try:
            linear.normalize(column, linear.shift(column))
        except Reject as exc:
            assert exc.error["code"] == "NUMERICAL_FAILURE" and list(column) == values
        else:
            raise AssertionError("Irreversible input scaling accepted")
    for value, exponent in [(1.1, -1074), (0.5, -1074), (-0.5, -1074)]:
        try:
            linear.restore(value, exponent)
        except Reject as exc:
            assert exc.error["code"] == "NUMERICAL_FAILURE"
        else:
            raise AssertionError("Unreliable output scaling accepted")
    print("2,098 binary exponents and five irreversible scale changes checked")


def check():
    header = {
        "ids": ["y", "x"],
        "result": {"counts": {"used": 5}, "warnings": [], "diagnostics": [], "hashes": {}},
    }
    q = {
        "schema": {"columns": [{"id": k, "type": "int64", "unit": "1"} for k in header["ids"]]},
        "recipe": {"method": "linear@1.0.4", "response": "y", "predictors": ["x"]},
    }
    Path("population.json").write_text(json.dumps(header))
    Path("matrix").write_text(
        "".join(json.dumps([i, str(y), str(i)]) + "\n" for i, y in enumerate([1, 2, 6, 7, 10], 1))
    )
    actual = linear.linalg.lstsq

    def disagree(*args, **kwargs):
        estimate, *rest = actual(*args, **kwargs)
        estimate[1] += 1
        return (estimate, *rest)

    failure = linear.linalg.LinAlgError("synthetic solver did not converge")
    for method, problem, code in [
        ("lstsq", failure, "NUMERICAL_FAILURE"),
        ("qr", failure, "NUMERICAL_FAILURE"),
        ("solve_triangular", failure, "NUMERICAL_FAILURE"),
        ("lstsq", disagree, "SOLVER_DISAGREEMENT"),
    ]:
        with mock.patch.object(linear.linalg, method, side_effect=problem):
            try:
                statistics_worker.execute(q, None, None, None)
            except Reject as exc:
                assert exc.error["code"] == code and "synthetic" not in repr(exc.error)
                assert Path("detail").stat().st_size == 0
            else:
                raise AssertionError("Fault produced a result")
    with mock.patch.object(linear, "stationarity", return_value=linear.np.array([1e5, 1e5])):
        try:
            statistics_worker.execute(q, None, None, None)
        except Reject as exc:
            assert exc.error["code"] == "ORTHOGONALITY"
        else:
            raise AssertionError("Residual check passed invalid scores")
    fresh = statistics_worker.execute(q, None, None, None)["result"]
    assert fresh["estimates"]["rank"] == 2 and len(fresh["diagnostics"]) == 5


if __name__ == "__main__":
    powers()
    original = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-solver-") as tmp:
        try:
            os.chdir(tmp)
            check()
        finally:
            os.chdir(original)
    print("SVD, QR and triangular failures, disagreement and orthogonality refused. Fresh solve passed.")
