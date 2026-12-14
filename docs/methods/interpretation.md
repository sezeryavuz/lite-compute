# From a source field to a usable measurement

Check the units, coding manual and sampling unit **before** accepting a
suggested type. The preview is a prefix. Complete validation can still
refuse a later value. The original bytes and the reviewed interpretation
have separate identities. A correction creates another version.

## Are zeros and missing values different?

Consider these synthetic measurements.

```csv
id,reading
001,0
002,-999
003,ND
004,NA
005,2.75
```

Preserve the first column as an identifier. In the second, enter one
missing token per line and select its reason using the source documentation.
For example, only if the codebook identifies these meanings, use

```json
{
  "format": "csv",
  "columns": [
    {"id": "sample", "name": "id", "type": "id"},
    {
      "id": "r", "name": "reading", "type": "decimal", "unit": "mg/L",
      "scale": 2, "nulls": ["-999", "ND", "NA"],
      "nullReasons": {
        "-999": "failed_measurement",
        "ND": "left_censored",
        "NA": "not_applicable"
      }
    }
  ]
}
```

Record 1 contributes a measured zero. The profile counts five records
and three missing readings. Inspect **Explore records and sources** to see
each reason. A detection limit contains partial information. Dropping
these observations or treating them as zero can bias the estimate. A
left- or right-censored measure blocks ordinary calculations, even when
an available-case rule is selected. Review the profile or frequencies.
This build provides no censored-outcome model.

The default label for an unmatched code selected as missing is `sentinel`.
Other labels include `structural` and `right_censored`. In JSON, an absent
key, an explicit null and an empty string are different. Empty text is
present unless you deliberately map it to missing. Numeric parsing errors
stop validation. An unknown token needs review.

Record views retain individual reasons on carried fields, including
through reordering, stacking and lookup. An unmatched lookup produces a
structural absence. Grouped reductions have a membership digest. To
inspect the reasons for the individual inputs, follow the source version.
New calculated nulls can have several contributing fields. Trace the
inputs before assigning a cause.

For arithmetic and scale conversions see [Quantities and calculations](units.md).

## Does the representation change the measurement?

* Use decimal with an explicit scale for up to 38 digits. For example,
  `1.2e-8` needs at least nine fractional places. Increasing the scale
  reduces the available integer digits. Numeric tokens allow at most
  128 ASCII characters. The exact decimal reader limits the written
  exponent to an absolute value of 308. For binary64 the exponent may
  use up to three digits. After conversion the value must be finite and
  a nonzero source must remain nonzero. For example, `5e-324` rounds
  to the smallest positive number and requires rounding review.
  `1e-324` rounds to zero and is refused. `5e-324` and `6e-324` in
  a single column are refused because they would become equal.
* Use text or an ID to distinguish `001` from `1`. Use a signed integer
  for whole numbers in range. Beyond 2⁵³ some integers cannot be
  represented exactly as binary64.
* A decimal fraction such as `0.1` generally changes in binary. Inspect
  `binaryRounding` for the observed count and `binary64Distinct` for the
  resulting number of distinct values. An explicit floating review is
  required for rounding. A conversion that merges distinct observations
  in one column stops even after review. `1.0` and `1.00` are one numeric
  value. `1` and `1.0000000000000001` must remain distinct.
* For Parquet, values already stored as floating point cannot recover
  earlier lost digits. Rounding checks compare the supplied numeric
  representation. Keep instrument file provenance.

A date uses `YYYY-MM-DD`. An instant uses the unambiguous subset of
RFC 3339 with uppercase T and Z or a numeric offset, seconds and up to
six fractional digits. Unknown offsets, missing offsets, named zones,
leap seconds and excess precision stop validation. For example,
`2024-02-29T23:59:59.123456-06:00` becomes
`2024-03-01T05:59:59.123456+00:00`. The source record retains `-06:00`.
An already normalized Parquet timestamp supplies its stored instant.

The worker generates one fixed UTC record in private scratch after
confinement. It uses the [TZif v1 layout](https://www.rfc-editor.org/rfc/rfc9636.html#section-3.1)
with zero transitions and a fixed zero offset. The
[Python time-zone lookup path](https://docs.python.org/3.13/library/zoneinfo.html#zoneinfo.reset_tzpath)
is limited to scratch. No geographic time-zone database participates.
The environment record names this convention.

Run the [synthetic checks](../../tests/contract/interpretation.py) with

```sh
python3 -B tests/contract/interpretation.py ./litecompute
```

### Check a small decimal after import

The general readers preserve the selected number of fractional places.
At scale 8 a value of `1e-8` appears as `0.00000001` and zero appears as
`0.00000000`. These are strings in the record and comparison responses.
Keep the strings or use an exact decimal reader when checking a correction.
A saved source can have a different spelling from the typed measurement.

Earlier builds through `633e847` could accept those observations but
return HTTP 503 `INVALID_WORKER_RESULT` on a record page or changed
cell. The display code could emit an exponent where the coordinator
required fixed-point text. Open the same library on a corrected build.
No import or scale change is needed. The code change affects the parser,
preparation and numerical implementation identifiers for general tables.
Review those differences during replay. The [upgrade test](../../tests/contract/decimal_upgrade.py)
checks both the layer changes and the unchanged scientific results.

```sh
python3 -B tests/contract/formats.py ./litecompute
python3 -B tests/contract/decimal_upgrade.py "$earlier" ./litecompute
```

For the second command set `earlier` to a verified executable built
from `633e847`. Both executables need their matching worker directories.

### Copying a field with its source notes

Consider two instruments that reported the same instant.

| Reading in the source | Stored instant | Original offset |
| --- | --- | --- |
| `2024-12-01T13:00:30.001-03:30` | `2024-12-01T16:30:30.001000+00:00` | `-03:30` |
| `2024-12-01T16:30:30.001Z` | `2024-12-01T16:30:30.001000+00:00` | `Z` |

**Change type** can read a text field as a timestamp. Choose
**Calculate a column** with that field as its only operand. Open
the field view in **Explore records and sources** and check the
offset on both the converted field and the copy. A stable sort may
bring the two observations together. Each keeps its own offset.

In the [JSONL example](../../tests/contract/interpretation.py), the
distance was measured once. Four distances were missing. One instrument
reported `NA` for a failed measurement. Another record had a blank
for a structural absence. The fourth record contained JSON null and
the fifth omitted the key. Profile the distance and its copy. Both
show one of each reason. A result of four generic nulls loses the
distinction between the instrument failure and the structural absence.

For a [flagged earlier table](../api.md#reviewing-copied-fields-and-time-offsets),
rebuild from the original. A restored snapshot keeps its earlier
limitations. The following offline checks use synthetic records.
For the last command, set `earlier` to a verified `5cd8243` executable
with matching workers. The browser checks use the separate maintainer
tools and a local Chrome installation.

```sh
python3 -B tests/contract/interpretation.py ./litecompute
python3 -B tests/contract/unit_labels_browser.py ./litecompute
python3 -B tests/contract/annotation_upgrade.py "$earlier" ./litecompute
```

## Which fields identify the same observation?

When two files use the same sampling key, a unique value in each one
can still be ambiguous across files. Choose an ID or another exact
field. Review leading zeros, [blank keys](population.md#present-text-and-unknown-identities)
and changes of type. The [run comparison](../api.md#matching-records-across-files-and-visits)
checks both input histories. When the key cannot identify a record,
**Position 1** in a comparison means the first row in each version.
Reordering rows could change both the measurement and the participant
at that position.

A paired analysis deliberately repeats the unit ID. Use the same visit
field in both analyses and inspect the [two-part comparison](../api.md#follow-a-visit-after-reordering).
A repeated unit and visit outside the analysis population still prevents
a unique match across the full files. The comparison leaves selection
and exclusion rules unchanged.

## Read flat text safely

For CSV, TSV and JSONL use UTF-8 with LF or CRLF line endings. Quote
embedded delimiters and double quotes according to the selected format.
Keep JSON table cells scalar. Choose a top-level array of objects for
JSON or one object per nonblank line for JSONL. Brackets and colons
inside strings remain data. Duplicate keys, nested containers and
nonfinite numbers stop review. Check the first reported record and
preserve the unmodified source for comparison. An invalid byte sequence
or an unpaired surrogate needs repair in a separate source version.

Headers are limited to 256 UTF-8 bytes per column, fields to 1 MiB and
records to 8 MiB. Profile limits apply at the same time. Preview checks
a prefix, clips long values and suggests text when clipping would hide
part of a value. The full table is checked before freezing. Reproduce
the size, escape and syntax cases with
`python3 tests/contract/text_bounds.py ./litecompute`.

## When two labels look the same

An instrument can write a line break inside a quoted label. A second
instrument may store a different sequence of characters for the same
visual break. LiteCompute preserves the difference. Check the coding
manual before combining levels.

The browser quotes text that might otherwise look like a missing value
or a different string. For example, `"missing"` is text, `""` is empty
text and an unquoted **missing** marks a missing cell. A tab appears as
`\t`, a carriage return as `\r` and a line feed as `\n`. Two adjacent
ordinary spaces appear as `\u0020\u0020`. A literal backslash appears
twice inside the quotes. The browser shows invisible separators and
direction controls such as a zero-width space (`\u200b`) or a nonbreaking
space (`\u00a0`) as Unicode escapes. The original bytes stay in the library.

| Record | Label as shown | Measurement, m |
| ---: | --- | ---: |
| 1 | `"A\r\nB"` | 1 |
| 2 | `"A\nB"` | 2 |
| 3 | `"A\nB"` | 3 |
| 4 | `"A\nB"` | 4 |

To select an exact label, choose **Add filter**, select its column and
choose **Equal to**. When the sample contains a quoted value, open
**Copy literal value from the sample**. Press Enter on a record.
The buttons offer distinct strings of at most 256 UTF-16 code units in
the saved sample. The filter uses the actual characters. A copied
multiline value stays read-only until you clear or replace it. For a
value outside the sample you can use **Inspect or edit recipe** and
supply a JSON string. Typing `\n` in an ordinary literal field enters
a backslash followed by n.

Selecting the label of record 2 gives the vector length
√(2² + 3² + 4²) = √29 m. If the source owner confirms the first label
should be identical, import a new version with that one correction.
The same filter now includes record 1. The length is √30 m.
Compare both calculations and expand **Changed positions**. These are
source positions. Check order or use verified observation keys before
attributing a change to the same individual.

The replacement form preserves a column with a multiline missing token,
multiline level or empty category as a whole. Inspect **Preserved column**
and use **Advanced schema** to change it. The one-entry-per-line editor
cannot represent a line break inside an entry.

The [browser example](../../tests/contract/quoted_browser.py) checks
selection, contrasts, reusing a category dictionary and comparing the
two lengths with a keyboard. The [reader example](../../tests/contract/text_bounds.py)
also checks four equivalent files, the missing sentinel, source line
spans, the receipt and the original bytes.

### Follow a group comparison

In the [contrast example](../../tests/contract/quoted_browser.py), three
independent measurements labelled `"A\r\nB"` are 1, 3 and 5 m. The other
three, labelled `"A\nB"`, are 7, 9 and 11 m. The difference in means
in that order is 3 − 9 = −6 m. Change the last reading to 14 m in a
new version. The first mean stays at 3 m, the second becomes 10 m,
and the new difference is −7 m. Check the labels on the contrast and
in the comparison table. A level called `A minus B` appears in quotes
when it is an operand, as in `"A minus B" minus C`.

Open **Inspect diagnostic rows** and choose **Show rows**. Each group
has its own normal scores in a mean comparison. Choose **Group shown in
these plots** to inspect the observations for one group at a time. The
axes reflect the displayed points. Check their ranges before comparing
plots. The table and the links to the original observations retain all
groups on the page. The selector appears only when multiple groups are
present on that page. For example, at 45 readings per group, a page
beginning at position 41 can show the last five from the first group
and the first 35 from the other. Switching groups leaves the calculation
and its row selection unchanged.

## Verify typed partitions

Inspect `table.quality.partitionEnds` for inclusive, one-based end
positions. `partitionBytes` gives the corresponding row payload sizes.
Form the longest source-order prefix of up to 8,192 complete rows
whose canonical row bytes total at most 8 MiB. Continue from the next
row. Count each compact UTF-8 JSON row including its brackets and quotes,
before adding array framing or commas between rows. A row is indivisible.
Hash the compact JSON array of each partition with SHA-256. The typed
digest covers the ordered types, total row count and ordered triples of
zero-based partition number, row count and lowercase digest. A projection
preserving the same values, types and order retains the digest.

The [independent examples](../../tests/science/partition_reference.py)
include a full 8 MiB, 8,193 short rows and a single-byte overrun on a
multibyte table. Use `python3 tests/contract/partitions.py ./litecompute`.
Earlier readers split only at the row limit. For a large-field table
that crossed the byte limit, preserve the old run. Expect a reader and
possibly a typed digest difference after the upgrade. Compare records
and units before attributing a change to the measurements.

## Review Parquet before freezing

Choose the local Parquet reader for a single flat file. Inspect the
physical storage and nullability beside each suggested interpretation.
Check integer width and sign, decimal precision and scale, and the unit
of a UTC timestamp. The preview counts row groups, pages, dictionaries
and optional page checksums. A missing checksum gives no assurance of
integrity. Retain the original file and verify its source digest.

The reader checks the [Parquet page and metadata format](https://github.com/apache/parquet-format/blob/master/src/main/thrift/parquet.thrift)
inside the isolated data worker before opening value columns. It rejects
external chunks, encryption, overlapping chunks, multiple dictionary
pages per chunk, mismatched counts and lengths, ambiguous times,
nested data and incompatible annotations. Limits include 10,000 row
groups, a 16 MiB footer, 1 MiB per page header and 16 MiB each for
encoded and uncompressed page bodies. Dictionary entries cannot exceed
the row group count or two million. Each optional page CRC covers the
stored body. Gzip verification accepts one complete member.

Plain, Snappy, gzip, Brotli, Zstandard and raw LZ4 are covered. See the
[codec definitions](https://parquet.apache.org/docs/file-format/data-pages/compression/)
and the [locked decoder](https://github.com/duckdb/duckdb/blob/v2.0.1/extension/parquet/column_reader.cpp).
Page decompression uses bounded destinations. The service charges
uncompressed page sizes including headers, and separately checks logical
values using fixed physical widths plus variable payloads on every row.
Each measure must fit both the profile allowance and 100 times the original
file size. Highly repetitive inputs can legitimately exceed that ratio.
Export a smaller permitted table from the original source and review it
again. The general typed payload limit also applies.

Run `python3 tests/contract/parquet_pages.py ./litecompute` for plain
and compressed checks, independent v1 and v2 page fixtures, a repeated
dictionary, the 16 MiB boundary and malformed inputs.
