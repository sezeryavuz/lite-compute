"""Review an earlier family and check a recalculation without replacing the evidence."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from client import Client, service
from family_probabilities import compare, specs, study
from review_record import review_record, review_screen
from stages import versions

previous = "bh@1.0.0"
replacement = "bh@1.0.1"


def archive(root, old):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        data = study(c, "half")
        run = c.fit(data, specs(previous, 3))
        misses = compare(run, "bh", "half")
        assert [i for _, _, i, _, _ in misses] == [1, 2]
        assert "logAdjusted" not in run["result"]["estimates"]
        return data, run, c.export(run)


def verify_sources(older, latest):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
    import study_identity as pins

    # The first build predates both corrections. The second already
    # contains the corrected preparation. Neither study grouped any rows.
    earlier = {
        pins.before_spread: pins.previous_spread,
        pins.before_adjustment: pins.pre_visit_preparation,
    }
    start = older["environment"]["implementations"]
    assert start == dict(
        parser=pins.pre_visit_reader, transform=earlier[start["analysis"]], analysis=start["analysis"]
    )
    end = latest["environment"]["implementations"]
    assert (
        end
        == versions()
        == dict(parser=pins.reader, transform=pins.new_preparation, analysis=pins.current)
    )
    for name in ["parser", "transform"]:
        assert older["result"]["hashes"][name] == latest["result"]["hashes"][name]
    assert older["result"]["hashes"]["method"] != latest["result"]["hashes"]["method"]


def check(base, old, new):
    folder = base / "rest"
    data, run, export = archive(folder, old)
    with service(folder, False, executable=new) as (host, code, _):
        c = Client(host, code)
        fresh = review_record(c, data, run, export, replacement)
        assert fresh["recipe"] == dict(run["recipe"], method=replacement)
        assert compare(fresh, "bh", "half") == []
        verify_sources(run, fresh)
        prior = run["result"]["estimates"]
        updated = fresh["result"]["estimates"]
        assert prior["ids"] == updated["ids"] and prior["raw"] == updated["raw"]
        assert updated["adjusted"] == [None, None, 1]
        assert (
            updated["logAdjusted"][0] == updated["logAdjusted"][1] and updated["logAdjusted"][2] is None
        )
        assert "LOG_ADJUSTED" in fresh["result"]["warnings"]
        assert "LOG_ADJUSTED" not in run["result"]["warnings"]
        comparison = c.get("/runs/" + run["id"] + "/compare?with=" + fresh["id"])
        assert comparison["before"] == prior and comparison["after"] == updated
        assert "method" in comparison["differences"]
    print(
        "Preserved the original family and export, refused old replay, checked fresh logs and exact replay"
    )
    folder = base / "browser"
    archive(folder, old)
    review_screen(
        folder,
        new,
        previous,
        replacement,
        "An extremely small adjusted probability could lose precision",
        "The probability is positive.",
        design=False,
        cells=("See log", "5e-324"),
    )
    print("Keyboard review of earlier adjustments and new tail display at 320 px passed")


if __name__ == "__main__":
    old, new = [Path(k).resolve(strict=True) for k in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-family-review-") as tmp:
        check(Path(tmp), old, new)
