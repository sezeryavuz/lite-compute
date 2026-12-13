"""A cutoff needs a valid bracket, convergence and a correct forward tail."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
import student
from common import Reject


def check():
    tiny = math.nextafter(0, 1)
    normalizer = student.shape(100)
    check = student.inverse(tiny, 100, normalizer)
    assert abs(check - 16559.999468166723) < 1e-6
    cases = [
        ("optimize.brentq", tiny, dict(side_effect=ValueError("unbracketed"))),
        ("optimize.brentq", tiny, dict(side_effect=RuntimeError("solver failed"))),
        ("optimize.brentq", tiny, dict(return_value=(math.log(check), SimpleNamespace(converged=False)))),
        (
            "optimize.brentq",
            tiny,
            dict(return_value=(math.log(check) + 0.1, SimpleNamespace(converged=True))),
        ),
        ("special.hyp2f1", tiny, dict(return_value=math.inf)),
        ("special.hyp2f1", tiny, dict(return_value=0.5)),
        ("special.hyp2f1", tiny, dict(return_value=math.nan)),
    ]
    cases += [
        ("optimize.brentq", tiny, dict(return_value=(r, SimpleNamespace(converged=True))))
        for r in (math.nan, math.inf, -0.1, student.LOG_MAX + 1)
    ]
    cases += [
        ("special.betaincinv", 1e-10, dict(return_value=r))
        for r in (math.nan, math.inf, -0.1, 0, 1.1, 0.25)
    ]
    for method, p, override in cases:
        with patch("student." + method, **override):
            try:
                student.inverse(p, 100, normalizer)
            except Reject as e:
                assert e.error["code"] == "NUMERICAL_FAILURE"
            else:
                raise AssertionError((method, p))
    print(len(cases), "Student solver, integral and inverse faults refused")


if __name__ == "__main__":
    check()
