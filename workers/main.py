# SPDX-License-Identifier: Apache-2.0
"""Fixed worker entry. Only the coordinator chooses a stage or data path."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import Reject, canonical, need
from guard import restrict


def main():
    source, right, stage, profile = sys.argv[1:]
    inputs = [s for s in (source, right) if s]
    large = profile == "large"
    if stage == "stats-probe":
        # Verify the stats confinement path. Inventory verification covers
        # every numerical library, which loads only for an actual analysis.
        restrict(inputs, large)
        return {}
    if stage == "stats":
        import statistics_worker as worker

        db = None
        restrict(inputs, large)
    else:
        import _duckdb as duckdb
        import data_worker as worker
        import population  # noqa: F401 - load reviewed code before confinement
        import transforms  # noqa: F401 - load reviewed code before confinement

        restrict(inputs, large)
        db = duckdb.connect(
            config={
                "threads": "1",
                "autoinstall_known_extensions": "false",
                "autoload_known_extensions": "false",
                "allow_community_extensions": "false",
                "allow_persistent_secrets": "false",
                "preserve_insertion_order": "true",
                "memory_limit": "768MiB" if large else "192MiB",
                "temp_directory": os.path.join(os.getcwd(), "spill"),
                "max_temp_directory_size": {"large": "8GiB", "small": "512MiB", "laptop": "1GiB"}[
                    profile
                ],
            }
        )
        db.execute("SET allowed_directories = ?", [[os.getcwd() + "/"]])
        if inputs:
            db.execute("SET allowed_paths = ?", [inputs])
        db.execute("SET enable_external_access=false")
        db.execute("SET lock_configuration=true")
        for setting in (
            "enable_external_access",
            "autoload_known_extensions",
            "autoinstall_known_extensions",
        ):
            need(db.execute("SELECT current_setting(?)", [setting]).fetchone() == (False,))
    if stage == "probe":
        if db:
            for sql in (
                "SET enable_external_access=true",
                "SELECT * FROM read_csv('/etc/passwd')",
                "LOAD 'litecompute_missing_extension'",
            ):
                try:
                    db.execute(sql)
                except duckdb.Error:
                    continue
                raise RuntimeError("engine isolation unavailable")
            db.close()
        return {}
    q = json.loads(sys.stdin.buffer.read(2 << 20))
    try:
        return worker.execute(q, db, source, right)
    finally:
        if db:
            db.close()


if __name__ == "__main__":
    try:
        out = main()
        encoded = canonical(out)
    except Reject as exc:
        encoded = canonical({"error": exc.error})
    except (ValueError, OverflowError, ArithmeticError, KeyError, TypeError, IndexError):
        encoded = canonical(
            {"error": {"code": "INVALID_INPUT", "message": "Review values, schema and recipe."}}
        )
    except Exception:
        # Exceptions from embedded libraries can contain source values and paths.
        sys.exit(70)
    sys.stdout.buffer.write(encoded)
