"""Independently bind the archived and current recipes to the reviewed source sets."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path

# The archived source, regression and key changes, and quoted line breaks.
# An edit to the reviewed source list or its contents needs a fresh review.
previous = "cc4bf8b0d4ea22fd968aae97ef7aa742d48b6cbf38e2403bc8ee896d3add06ff"
before_keys = "25204cf82df5eb9f53f136461fd656bb54903be936fba8e0cfa2c29979804f93"
before_alignment = "d81f3f45e2a1e4e5d434c2c923ab01146c51e2fb82e2c4e3a8604477555b1992"
prior_analysis = "7d253b22800c6a6fdc8c0f2f9bd84d75877adade20988d3a1a95a459912829ef"
pre_visit_analysis = "c3871ea493b91466619cd0a4f01c5664d8b967ef77fab91725fc64dcc5da00b1"
pre_decimal_analysis = "adf1d2521f42477a4dca1ac15a4f7ea6e36664350bc3e934858c567d053fdb2f"
current = "9c8ddbbc01a5579948f7a280c01b0f2125d22a4189401f6e7b528cfe32b345a3"
before_adjustment = "8f59f1290741ebf7c3842c2361cba038a480a84c272556d029eab65f3786653b"
before_spread = "47889f8a52095e883b89b2eb3c352c502af1a835da0fd4bf6676e32b2c52e657"
before_order = "a9319c8a13c2b9792f9e73dbffa72351bff70f594cc9f3e18ebc1092fbaf2343"
before_ranks = "8452257a55c7361969262be7f50bf261ed7b4448fd04d7d1190c1cae670f86c4"
before_levels = "0e099e10b2eb5d09f2272f69f6211b403ba111a62d5da2457982f2820ef86400"
earlier_reader = "4ba106756cf2111609b91da2c67d65b98d9e38ccb416a95331d2ff3e8349cb32"
prior_reader = "9e1ea2068c0cc45fd14b3f7ed053d3f594f7aebb8654075bb8be24593f03d00b"
pre_visit_reader = "03ec553f6b17a8009e4f3470c4cc60d2c71443823fa64121ccd4468c24b1fb9d"
pre_decimal_reader = "ab21982c0118e22d5db2cd32828b37e5483f46749029d0cc63d61e241aa3662a"
reader = "7e46520a21381b3b65114adf621310f43c1f899e9f06604ffd62042039cb6593"
reader_sources = "common main parquet_guard precision readers units data_worker inspection".split()
names = """
centering common data_worker discrete inference linear main normal_cutoff
options population precision readers reductions row_io scaled statistics_worker
student tails tallies units
""".split()
methods = {"A": "ols1@1.0.0", "B": "welch@1.0.2", "C": "linear@1.0.4"}


def checksum(value):
    if not isinstance(value, bytes):
        # The three synthetic recipes contain only strings, lists,
        # integers, booleans and mappings. No float formatting is needed.
        value = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(value).hexdigest()


old_preparation = "94b03758b79e104e498f88953b6862a96a5cc143fad86f482d94729915702172"
shared_labels = "1cc34b5f6268cdfc8176a6cc21c8de1585aa1d557731ad98e05bfedb4feb49a2"
first_keys = "01d9bb0c9c863c4f8fd0493a5d50ada976e70c963ea89092cefcb65c3e0567ca"
prepared_keys = "009b76ddb9e7cbde4c9159549566111866fd25d0277ce73bef171f204193a118"
prior_preparation = "2940a3b6d4039d7a681bcd486f7a727c016f8efd8fcbd6c7171e4fa280bb53ef"
pre_visit_preparation = "0de8d9afcc5d5a8ab0413add9c3ce3866e13ca8a35508faba25f10c3d77da2e8"
pre_decimal_preparation = "8e7e90b82209eafa1c8406b326d7e29a86a82896970751888ded22648b83eec6"
pre_annotation_preparation = "2918b37c4a6823c1ac7f8c8e28ccd57e7a40c6a645528b0743a79c3494622d60"
new_preparation = "457fa126e7f08130da7b8f999be32590ef17ff88b682df977a3ddac39ffd802b"
previous_spread = "7642889fe307272761b55e9e2bcbee80424fc115feb8df452ba8fdcfd7d79961"
preparation_sources = """
common main parquet_guard precision readers units data_worker expressions
grouping provenance reductions transforms
""".split()


def assay_preparation():
    # Independent materialization of the nine specimens and a control, including
    # the two missing values. Record 005 is 12000 micrograms per litre.
    levels = ["A", "B"]
    units = "mg/L"
    columns = [
        dict(id="sample", name="sample", type="id"),
        dict(id="arm", name="arm", type="category", levels=levels, reference="A"),
        dict(id="level", name="level", type="decimal", unit=units, nulls=["", "NA"], scale=3),
        dict(id="unit", name="unit", type="text"),
        dict(id="role", name="role", type="text"),
    ]
    steps = [
        dict(op="recode", column="arm", mapping={"B ": "B"}, levels=levels, reference="A"),
        dict(op="convert", column="level", unitColumn="unit", scale=3, to=units),
    ]
    values = [10, 11, 12, None, 12, 12, 13, 15, None, 90]
    records = []
    for i, level in enumerate(values, 1):
        response = None if level is None else f"{level}.000"
        role = "control" if i == 10 else "specimen"
        records.append([f"{i:03d}", "A" if i <= 4 else "B", response, units, role])
    types = [c["type"] for c in columns]
    typed = checksum(dict(types=types, chunks=[[0, 10, checksum(records)]], rows=10))
    return dict(steps=steps), dict(format="parquet", columns=columns), typed


def inspect_preparation(name, sources):
    # Verify the actual exported graph as well as the receipt hashes.
    assert len(sources) == (2 if name == "B" else 1)
    assert not {"transform", "inputs"} & set(sources[0])
    if name == "A":
        assert not sources[0].get("implementation")
    else:
        assert sources[0]["implementation"] == reader
    if name == "B":
        step = sources[1]
        assert step["inputs"] == [0] and step["implementation"] == new_preparation
        assert (step["transform"], step["schema"], step["typed"]) == assay_preparation()


def preparation_binding(name, version):
    if name != "B":
        return checksum([])
    recipe, schema, typed = assay_preparation()
    return checksum([[[0], recipe, checksum(schema), typed, version]])


def reader_binding(name, version):
    return checksum(["csv@1.0.0"] if name == "A" else [["csv", version]])


def binding(name, recipe, old=False):
    identity = {"method": recipe["method"]}
    if name != "A":
        identity["implementation"] = previous if old else current
    out = {"method": checksum(identity), "recipe": checksum(recipe)}
    out["parser"] = reader_binding(name, earlier_reader if old else reader)
    out["transform"] = preparation_binding(name, old_preparation if old else new_preparation)
    if name == "B":
        out["typed"] = assay_preparation()[-1]
    return out


def transition(name, before, after, recipe, implementation, preparation, parser):
    assert implementation == current and preparation == new_preparation and parser == reader
    assert recipe["method"] == methods[name]
    original = dict(recipe, method="linear@1.0.3") if name == "C" else recipe
    for hashes, expected in ((before, binding(name, original, True)), (after, binding(name, recipe))):
        assert all(hashes[key] == value for key, value in expected.items())
    changed = {key for key in ("method", "recipe", "transform", "parser") if before[key] != after[key]}
    assert (
        changed
        == dict(A=set(), B={"parser", "method", "transform"}, C={"parser", "method", "recipe"})[name]
    )
    return changed


def source_files():
    root = Path(__file__).resolve().parents[2]
    files = [root / "workers" / (name + ".py") for name in names] + [root / "packaging/runtime.lock.json"]
    assert len(files) == len({file.name for file in files}) == 21
    assert checksum({file.name: checksum(file.read_bytes()) for file in files}) == current
    transforms = [root / "workers" / (name + ".py") for name in preparation_sources] + [files[-1]]
    assert len(transforms) == len({f.name for f in transforms}) == 13
    assert checksum({f.name: checksum(f.read_bytes()) for f in transforms}) == new_preparation
    readers = [root / "workers" / (name + ".py") for name in reader_sources] + [files[-1]]
    assert len(readers) == len({f.name for f in readers}) == 9
    assert checksum({f.name: checksum(f.read_bytes()) for f in readers}) == reader
    return root


def study_recipes():
    # Also check the archive with a separately specified recipe, unrelated
    # to the client requests that create new synthetic exports.
    unit = dict(kind="independent", unitKey="sample", independent=True, allocation="specimen")
    return dict(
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


def mac_layers(
    name,
    *,
    prior_keys=False,
    prior_lines=False,
    prior_ranks=False,
    prior_spread=False,
    prior_adjustment=False,
    prior_visits=False,
    prior_decimals=False,
    prior_annotations=False,
):
    """Preserve the archived Apple silicon values and derive the changed bindings."""
    root = source_files()
    recipe = study_recipes()[name]
    old = json.loads((root / "testdata/replay-8463f08" / (name + ".json")).read_bytes())["hashes"]
    expected = {**old, **binding(name, recipe)}
    transition(name, old, expected, recipe, current, new_preparation, reader)
    assert (
        sum(
            (
                prior_keys,
                prior_lines,
                prior_ranks,
                prior_spread,
                prior_adjustment,
                prior_visits,
                prior_decimals,
                prior_annotations,
            )
        )
        <= 1
    )
    if prior_annotations:
        expected["transform"] = preparation_binding(name, pre_annotation_preparation)
    if prior_decimals:
        expected["parser"] = reader_binding(name, pre_decimal_reader)
        expected["transform"] = preparation_binding(name, pre_decimal_preparation)
        if name != "A":
            expected["method"] = checksum(
                dict(method=recipe["method"], implementation=pre_decimal_analysis)
            )
    if prior_ranks or prior_spread or prior_adjustment or prior_visits:
        expected["parser"] = reader_binding(name, pre_visit_reader)
    if prior_adjustment or prior_visits:
        expected["transform"] = preparation_binding(name, pre_visit_preparation)
        if name != "A":
            version = before_adjustment if prior_adjustment else pre_visit_analysis
            expected["method"] = checksum(dict(method=recipe["method"], implementation=version))
    if prior_ranks or prior_spread:
        expected["transform"] = preparation_binding(name, previous_spread)
        if name != "A":
            version = before_ranks if prior_ranks else before_spread
            expected["method"] = checksum(dict(method=recipe["method"], implementation=version))
    if prior_lines:
        expected["parser"] = reader_binding(name, prior_reader)
        expected["transform"] = preparation_binding(name, prior_preparation)
        if name != "A":
            expected["method"] = checksum(dict(method=recipe["method"], implementation=prior_analysis))
    if prior_keys:
        expected["parser"] = reader_binding(name, earlier_reader)
        expected["transform"] = preparation_binding(name, shared_labels)
        if name != "A":
            expected["method"] = checksum(dict(method=recipe["method"], implementation=before_keys))
    assert len(old) == len(expected) == 27
    return expected


def check():
    root = source_files()
    rejected = 0
    for name, recipe in study_recipes().items():
        old = json.loads((root / "testdata/replay-8463f08" / (name + ".json")).read_bytes())["hashes"]
        expected = binding(name, recipe)
        transition(name, old, expected, recipe, current, new_preparation, reader)
        flawed = [
            (old, expected, old_preparation),
            (old, expected, prior_preparation),
            (old, expected, previous_spread),
            (old, expected, pre_visit_preparation),
            (old, expected, pre_decimal_preparation),
            (old, expected, pre_annotation_preparation),
            (dict(old, transform="0" * 64), expected, new_preparation),
            (old, dict(expected, transform="1" * 64), new_preparation),
        ]
        if name == "B":
            earlier = mac_layers(name, prior_keys=True)
            assert (
                earlier["transform"] == "ab9f9ab2b9933923c000761b7b447b0e0a73f4c9b6b5c7e8d883a6047d6d201e"
            )
            assert {k for k, v in expected.items() if earlier[k] != v} == {
                "parser",
                "transform",
                "method",
            }
            flawed.extend(
                [
                    (old, earlier, new_preparation),
                    (
                        old,
                        dict(expected, transform=preparation_binding("B", first_keys)),
                        new_preparation,
                    ),
                    (old, expected, prepared_keys),
                    (old, expected, first_keys),
                    (old, expected, shared_labels),
                    (dict(old, typed="a" * 64), expected, new_preparation),
                    (old, dict(expected, typed="b" * 64), new_preparation),
                ]
            )
        for incorrect in flawed:
            left, right, version = incorrect
            try:
                transition(name, left, right, recipe, current, version, reader)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError("Unexpected preparation accepted")
        for tampered in [
            (dict(old, method="0" * 64), expected, recipe, current),
            (dict(old, recipe="1" * 64), expected, recipe, current),
            (dict(old, parser="2" * 64), expected, recipe, current),
            (old, dict(expected, parser="3" * 64), recipe, current),
            (old, dict(expected, method=expected["recipe"]), recipe, current),
            (old, dict(expected, recipe=expected["method"]), recipe, current),
            (old, expected, dict(recipe, missing="silent"), current),
            (old, expected, dict(recipe, method="retired"), current),
            (old, expected, recipe, previous),
            (old, expected, recipe, before_keys),
            (old, expected, recipe, before_alignment),
            (old, expected, recipe, prior_analysis),
            (old, expected, recipe, before_levels),
            (old, expected, recipe, before_ranks),
            (old, expected, recipe, before_order),
            (old, expected, recipe, before_spread),
            (old, expected, recipe, before_adjustment),
            (old, expected, recipe, pre_visit_analysis),
            (old, expected, recipe, pre_decimal_analysis),
        ]:
            try:
                transition(name, *tampered, new_preparation, reader)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError("Unexpected study method or recipe accepted")
        for stale in (earlier_reader, prior_reader, pre_visit_reader, pre_decimal_reader):
            try:
                transition(name, old, expected, recipe, current, new_preparation, stale)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError("Unexpected reader accepted")
        previous_build = mac_layers(name, prior_visits=True)
        difference = {k for k, v in mac_layers(name).items() if v != previous_build[k]}
        assert (
            difference == dict(A=set(), B={"parser", "transform", "method"}, C={"parser", "method"})[name]
        )
        prev = mac_layers(name, prior_adjustment=True)
        delta = {k for k, v in previous_build.items() if v != prev[k]}
        assert delta == (set() if name == "A" else {"method"})
        for prior in (mac_layers(name, prior_ranks=True), mac_layers(name, prior_spread=True)):
            difference = {k for k, v in previous_build.items() if v != prior[k]}
            assert difference == dict(A=set(), B={"method", "transform"}, C={"method"})[name]
        prior = mac_layers(name, prior_lines=True)
        difference = {k for k, v in mac_layers(name).items() if v != prior[k]}
        prior_pages = mac_layers(name, prior_decimals=True)
        assert {k for k, v in mac_layers(name).items() if v != prior_pages[k]} == difference
        assert (
            difference == dict(A=set(), B={"parser", "transform", "method"}, C={"parser", "method"})[name]
        )
        prior_notes = mac_layers(name, prior_annotations=True)
        delta = {k for k, v in mac_layers(name).items() if v != prior_notes[k]}
        assert delta == ({"transform"} if name == "B" else set())
    assert rejected == 100
    print(
        "Reader, analysis and preparation source sets, three study transitions and 100 counterexamples checked"
    )


if __name__ == "__main__":
    check()
