"""Run the CI dispatcher offline with an isolated stub for the test client."""

# SPDX-License-Identifier: Apache-2.0
import os
import subprocess
import tempfile
from pathlib import Path


def unique_modules(root):
    # Some contracts also import independent calculators. Prepending their
    # directory to sys.path must never replace another contract's helper.
    modules = {}
    for section in ("contract", "science", "performance", "maintenance"):
        for path in (root / section).glob("*.py"):
            key = path.stem.casefold()
            assert key not in modules, (path, modules.get(key))
            modules[key] = path


def inventory():
    root = Path("tests/contract")
    runnable = {p.stem for p in root.glob("*.py") if "__main__" in p.read_text()}
    # Historical comparisons need a separate reviewed binary. Fault cases
    # are launched from the disposable instrumented build in the quality job.
    history = {p.stem for p in root.glob("*_upgrade.py")} | {"upgrade", "retired_browser"}
    injected = {"interruption", "snapshot_cuts", "migration"}
    assert injected | history <= runnable
    cut = Path("tests/maintenance/fault_binary.py").read_text()
    assert all(name + ".py" in cut for name in injected)
    return runnable - history - injected


def dispatch(directory, *args, fail="", code=0):
    run = subprocess.run(
        ["sh", "studies.sh", *args],
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
        env={"PATH": os.defpath, "FAIL": fail},
    )
    assert run.returncode == code, (args, run.returncode, run.stderr)
    return run.stdout.splitlines()


def check():
    unique_modules(Path("tests"))
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-checks-") as temp:
        folder = Path(temp)
        (folder / "tests/maintenance").mkdir(parents=True)
        for section in ("contract", "science"):
            path = folder / "tests" / section
            path.mkdir()
            (path / "units.py").touch()
        try:
            unique_modules(folder / "tests")
        except AssertionError:
            pass
        else:
            raise AssertionError("ambiguous contract module accepted")
        source = Path("tests/maintenance/studies.sh").read_bytes()
        (folder / "studies.sh").write_bytes(source)
        # No study is run and no program is installed. A deliberate failure
        # must propagate, including from the middle of a shell function.
        (folder / "tests/maintenance/env.sh").write_text(
            "exe=synthetic\n"
            "python3() {\n"
            '    if [ "$1" = tests/science/acquire.py ]; then return 0; fi\n'
            '    [ "$2" = "$exe" ] || exit 91\n'
            "    testname=${1#tests/contract/}\n"
            "    testname=${testname%.py}\n"
            '    printf "%s\\n" "$testname"\n'
            '    if [ "$testname" = "$FAIL" ]; then return 37; fi\n'
            "}\n"
        )
        whole = dispatch(folder)
        assert whole == dispatch(folder, "all")
        assert len(whole) == len(set(whole)) and set(whole) == inventory()
        combined = []
        for mode in ("rest", "browser", "estimators", "distributions"):
            group = dispatch(folder, mode)
            assert len(group) > 1
            assert dispatch(folder, mode, fail=group[1], code=37) == group[:2]
            assert dispatch(folder, mode) == group
            combined.extend(group)
            print(mode, len(group), "contracts, fail-fast and clean rerun checked")
        assert sorted(whole) == sorted(combined)
        rest = dispatch(folder, "rest")
        browser = dispatch(folder, "browser")
        assert dispatch(folder, "studies") == rest + browser
        assert {name for name in whole if "browser" in name} | {"provider_edits"} == set(browser)
        assert {"motion", "interface", "providers", "validation", "recovery"} <= set(rest)
        estimators = dispatch(folder, "estimators")
        distributions = dispatch(folder, "distributions")
        assert dispatch(folder, "numerics") == estimators + distributions
        assert {"normal_offsets", "small_shapes", "tails", "inversion"} <= set(distributions)
        assert {"models", "unit_scale", "affine_limits", "matrix"} <= set(estimators)
        for args in [("missing",), ("",), ("all", "studies"), ("estimators", "distributions")]:
            assert not dispatch(folder, *args, code=2)
        assert (folder / "studies.sh").read_bytes() == source


if __name__ == "__main__":
    check()
