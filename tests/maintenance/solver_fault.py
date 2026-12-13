# SPDX-License-Identifier: Apache-2.0
"""Inject solver failures in an isolated test process. No test hooks in production."""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
import linear
import statistics_worker
from common import Reject


def check():
    header = {
        "ids": ["y", "x", "sample"],
        "result": {"counts": {"used": 5}, "warnings": [], "diagnostics": [], "hashes": {}},
    }
    q = {
        "schema": {
            "columns": [
                {"id": k, "type": "int64" if k != "sample" else "id", "unit": "1"} for k in header["ids"]
            ]
        },
        "recipe": {"method": "linear@1.0.3", "response": "y", "predictors": ["x"]},
    }
    Path("population.json").write_text(json.dumps(header))
    Path("matrix").write_text(
        "".join(json.dumps([i, y, i, str(i)]) + "\n" for i, y in enumerate([1, 2, 6, 7, 10], 1))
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
    original = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-solver-") as tmp:
        try:
            os.chdir(tmp)
            check()
        finally:
            os.chdir(original)
    print("SVD, QR and triangular failures, disagreement and orthogonality refused. Fresh solve passed.")
