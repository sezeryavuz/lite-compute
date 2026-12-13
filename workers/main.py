# SPDX-License-Identifier: Apache-2.0
"""Fixed worker entry. Only the coordinator chooses a stage or data path."""

import json
import os
import struct
import sys
import zoneinfo

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from common import Reject, canonical, need
from guard import restrict, supervise, watch_parent


def fixed_utc():
    # RFC 9636 §§3.1–3.2. A generated fixed-offset TZif record with
    # no transitions, leap seconds, system lookup or geographical rules.
    # The Python DuckDB client requests a ZoneInfo when fetching instants.
    path = os.path.join(os.getcwd(), "UTC")
    with open(path, "xb") as out:
        out.write(struct.pack(">4s16x6IiBB4s", b"TZif", 0, 0, 0, 0, 1, 4, 0, 0, 0, b"UTC\0"))
    zoneinfo.reset_tzpath([os.getcwd()])
    zoneinfo.ZoneInfo.clear_cache()
    return zoneinfo.ZoneInfo("UTC")


def main():
    source, right, stage, profile = sys.argv[1:]
    supervise(profile)
    inputs = [s for s in (source, right) if s]
    large = profile == "large"
    scratch_bytes = int(os.environ.pop("LC_SCRATCH_BYTES"))
    if not 0 < scratch_bytes <= {"large": 8192, "small": 512, "laptop": 1024}[profile] << 20:
        raise RuntimeError("invalid scratch limit")
    buffer_mib = int(os.environ.pop("LC_BUFFER_MIB"))
    if not 0 < buffer_mib <= (768 if large else 192):
        raise RuntimeError("invalid buffer limit")
    if stage == "stats-probe":
        # Verify the stats confinement path. Inventory verification covers
        # every numerical library, which loads only for an actual analysis.
        restrict(inputs, large, scratch_bytes)
        watch_parent()
        return {}
    if stage == "stats":
        import statistics_worker as worker

        db = None
        restrict(inputs, large, scratch_bytes)
        watch_parent()
    else:
        import _duckdb as duckdb
        import data_worker as worker
        import population  # noqa: F401 - load reviewed code before confinement
        import transforms  # noqa: F401 - load reviewed code before confinement

        restrict(inputs, large, scratch_bytes)
        watch_parent()
        utc = fixed_utc()
        db = duckdb.connect(
            config={
                "threads": "1",
                "autoinstall_known_extensions": "false",
                "autoload_known_extensions": "false",
                "allow_community_extensions": "false",
                "allow_persistent_secrets": "false",
                "preserve_insertion_order": "true",
                "memory_limit": f"{buffer_mib}MiB",
                "temp_directory": os.path.join(os.getcwd(), "spill"),
                "max_temp_directory_size": f"{scratch_bytes}B",
            }
        )
        db.execute("SET TimeZone='UTC'")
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
        actual = db.execute("SELECT current_setting('memory_limit')").fetchone()[0]
        if actual != f"{buffer_mib}.0 MiB":
            raise RuntimeError("unexpected buffer allowance")
        instant = db.execute("SELECT TIMESTAMPTZ '2024-02-29T23:59:59.123456-06:00'").fetchone()[0]
        need(instant.tzinfo == utc and instant.isoformat() == "2024-03-01T05:59:59.123456+00:00", "CLOCK")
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
        need(q["limits"]["buffer"] == buffer_mib, "RESOURCE_LIMIT")
        result = worker.execute(q, db, source, right)
        if db and "table" in result:
            result["table"]["quality"]["bufferMiB"] = buffer_mib
        return result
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
