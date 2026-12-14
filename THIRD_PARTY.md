# Attribution and distribution boundaries

LiteCompute contributors provide the original programs, executable examples,
UI source, tests and migrations under [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0).
Retain LICENSE and NOTICE and mark changes. No license to trademarks is implied.
The original guides, diagrams and synthetic screenshots use
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en).
Attribute LiteCompute contributors, link the project and license and identify
changes. Original synthetic tables in `web/examples` and dedicated generated
fixtures in `testdata` use [CC0-1.0](https://creativecommons.org/publicdomain/zero/1.0/legalcode.en)
to the extent the contributors hold rights. No dedication extends to an
external reference or user input. The interface uses system fonts.

## Source and binary components

The source checkout contains dependency specifications and independently
written tests. It does not vendor the runtime, standards data or development
tools. Offline candidates include upstream notices at the locations below.
Use the exact lock, build provenance, SPDX document and file tree for a given
target. The top-level licenses do not cover every linked component.

| Input | License or primary terms | Pinned source and notice location |
| --- | --- | --- |
| Go 1.27.5 and standard library | BSD-3-Clause | `packaging/toolchain.json`, `licenses/Go` |
| golang.org/x/sys, google/uuid, bigfft and modernc.org modules | BSD-3-Clause | `go.mod` and `go.sum`, per-module directories under `licenses` |
| go-humanize, go-isatty, go-strftime | MIT | Same module locks and individual notices |
| SQLite | [SQLite dedication](https://sqlite.org/copyright.html), wrapper terms above | modernc.org/sqlite source ID and version recorded at runtime |
| CPython 3.13.18 standalone | Python license and bundled library notices | `packaging/runtime.lock.json` and `packaging/notices.py`, `licenses/standalone` |
| DuckDB 2.0.1 | MIT, upstream bundled notices apply | `duckdb-2.0.1.dist-info/licenses` |
| NumPy 2.5.0 | BSD-3-Clause, 0BSD, MIT, Zlib and CC0-1.0 plus bundled libraries | `numpy-2.5.0.dist-info/licenses` |
| SciPy 1.18.0 | BSD-3-Clause and bundled libraries | `scipy-1.18.0.dist-info/LICENSE.txt` |
| macOS linear algebra | System Accelerate | OS component supplied by the operator |
| Linux linear algebra | OpenBLAS, LAPACK and compiler runtime terms in the wheels | NumPy and SciPy notices under `python/lib/python3.13/site-packages` |
| Container system files | Debian package terms including GNU runtime licenses | Dockerfile base digests, `licenses/system/versions`, package copyright and common license files |

Packaging checks `packaging/licenses.json` against the installed Go and
module licenses, supplemental notices, standalone interpreter licenses
and target-specific wheel notice sets. It also compares the project's
three attribution files to the checked-out sources. Keep the full
notices, including copyright holders, license exceptions and disclaimer
text, when copying a binary. The Linux wheels include notices for the GCC
runtime exception and LGPL libquadmath. Before distributing binaries,
review the actual shipped objects and relinking and corresponding-source
obligations for each target, including Debian libraries and the CA trust
store. Preserve required sources alongside binaries when applicable. The
unsigned local candidate alone does not establish distribution clearance.

## Verification-only inputs

`tests/maintenance/requirements.txt` fixes Python check tools and wheel
digests. The OpenAPI check uses the MIT-licensed `jsonschema-rs` and a
[dated schema](https://spec.openapis.org/oas/3.1/schema/2026-11-05)
acquired separately with a pinned digest. The public interface description
in this repository is original. `tests/maintenance/tools/go.mod` and `go.sum` in that directory
fix the workflow and Go vulnerability tools. Chrome, Node and the host C
toolchain are local verification prerequisites. The R image reference is
pinned in `tests/science/reference.sh`. These tools are excluded from the
product archive. The R vectors are numerical comparisons generated for
synthetic inputs. No external R package code is included.

The [NIST Statistical Reference Datasets](https://www.itl.nist.gov/div898/strd/)
are separate verification inputs. The checkout stores source locations,
integrity digests and numerical targets. The acquisition script keeps
downloaded data outside Git and packages. Check the [NIST rights statement](https://www.nist.gov/copyrights-disclaimers)
and any third-party notices on the specific dataset before reuse. No
endorsement is implied. Provider data retains its own rights and source
citation through transformations, exports and withdrawal.
