# SPDX-License-Identifier: Apache-2.0
"""Binary conversion must never turn two observations into an artificial tie."""

import os
from decimal import Decimal, localcontext

from common import need


def track(output, index, ordinal, original, binary):
    # Normalize numeric equality exactly. 1, 1.0 and 1e0 are one value.
    # Zero sign is immaterial for this distinctness check.
    d = Decimal(str(original))
    with localcontext() as ctx:
        ctx.prec = 128
        token = str(d.normalize()) if d else "0"
    encoded = binary.hex() if binary else "zero"
    output.write(f"{index}\t{ordinal}\t{encoded}\t{token}\n")
    return d != Decimal.from_float(binary)


def check(db, path, cols):
    result = {c["id"]: 0 for c in cols if c["type"] == "float64"}
    if os.stat(path).st_size:
        # Only exact tokens emitted above enter the fixed temporary format.
        # Aggregate in the bounded database. Never retain all values in Python.
        sql = r"""WITH per_number AS (
            SELECT fieldno,bits,min(sig) AS lo,max(sig) AS hi,
                   arg_min(recordno,sig) AS first_id,arg_max(recordno,sig) AS last_id
            FROM read_csv(?,header=false,auto_detect=false,delim='\t',parallel=false,
                 columns={'fieldno':'INTEGER','recordno':'BIGINT','bits':'VARCHAR','sig':'VARCHAR'})
            GROUP BY fieldno,bits)
            SELECT fieldno,count(*),first(first_id ORDER BY least(first_id,last_id)) FILTER (WHERE lo <> hi),
                first(last_id ORDER BY least(first_id,last_id)) FILTER (WHERE lo <> hi)
            FROM per_number GROUP BY fieldno ORDER BY fieldno"""
        for index, n, first, last in db.execute(sql, [path]).fetchall():
            key = cols[index]["id"]
            need(
                first is None,
                "COLLAPSED_VALUES",
                "Two distinct values round to the same binary64 number. Use decimal or preserve text.",
                column=key,
                records=sorted((first, last)) if first is not None else [],
            )
            result[key] = n
    os.unlink(path)
    return result
