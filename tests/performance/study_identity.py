"""Independently bind the archived and current recipes to the reviewed source sets."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path

# The fixture at 8463f08 and the shared numerical worker at 796909d.
# An edit to the reviewed source list or its contents needs a fresh review.
previous = "cc4bf8b0d4ea22fd968aae97ef7aa742d48b6cbf38e2403bc8ee896d3add06ff"
current = "25204cf82df5eb9f53f136461fd656bb54903be936fba8e0cfa2c29979804f93"
names = """
centering common data_worker discrete inference linear main normal_cutoff
options population precision readers reductions row_io scaled statistics_worker
student tails tallies units
""".split()
methods = {"A": "ols1@1.0.0", "B": "welch@1.0.2", "C": "linear@1.0.4"}


def checksum(value):
    if not isinstance(value, bytes):
        # The three synthetic recipes contain only strings, lists,
        # booleans and mappings. No float number formatting is needed.
        value = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(value).hexdigest()


def binding(name, recipe, old=False):
    identity = {"method": recipe["method"]}
    if name != "A":
        identity["implementation"] = previous if old else current
    return {"method": checksum(identity), "recipe": checksum(recipe)}


def transition(name, before, after, recipe, implementation):
    assert implementation == current
    assert recipe["method"] == methods[name]
    original = dict(recipe, method="linear@1.0.3") if name == "C" else recipe
    for hashes, expected in ((before, binding(name, original, True)), (after, binding(name, recipe))):
        assert all(hashes[key] == value for key, value in expected.items())
    changed = {key for key in ("method", "recipe") if before[key] != after[key]}
    assert changed == dict(A=set(), B={"method"}, C={"method", "recipe"})[name]
    return changed


def source_files():
    root = Path(__file__).resolve().parents[2]
    files = [root / "workers" / (name + ".py") for name in names] + [root / "packaging/runtime.lock.json"]
    assert len(files) == len({file.name for file in files}) == 21
    assert checksum({file.name: checksum(file.read_bytes()) for file in files}) == current
    return root


def check():
    root = source_files()
    # Also check the archive with a separately specified recipe, unrelated
    # to the client requests that create new synthetic exports.
    unit = dict(kind="independent", unitKey="sample", independent=True, allocation="specimen")
    recipes = dict(
        A=dict(
            method=methods["A"],
            x="c1",
            y="c2",
            missing="complete_pairs",
            where=[dict(column="c1", op="between", bounds=["0", "5"], unit="s")],
        ),
        B=dict(
            method=methods["B"],
            response="level",
            group="arm",
            contrast=["B", "A"],
            design=unit,
            missing="complete_cases",
            where=[dict(column="role", op="eq", value="specimen")],
            alternative="two-sided",
            confidence="0.95",
            floatReview=True,
        ),
        C=dict(method=methods["C"], response="y", predictors=["x", "z"], design=unit, floatReview=True),
    )
    rejected = 0
    for name, recipe in recipes.items():
        old = json.loads((root / "testdata/replay-8463f08" / (name + ".json")).read_bytes())["hashes"]
        expected = binding(name, recipe)
        transition(name, old, expected, recipe, current)
        for tampered in [
            (dict(old, method="0" * 64), expected, recipe, current),
            (dict(old, recipe="1" * 64), expected, recipe, current),
            (old, dict(expected, method=expected["recipe"]), recipe, current),
            (old, dict(expected, recipe=expected["method"]), recipe, current),
            (old, expected, dict(recipe, missing="silent"), current),
            (old, expected, dict(recipe, method="retired"), current),
            (old, expected, recipe, previous),
        ]:
            try:
                transition(name, *tampered)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError("Unexpected study method or recipe accepted")
    assert rejected == 21
    print("21 source files, three method and recipe transitions and 21 counterexamples checked")


if __name__ == "__main__":
    check()
