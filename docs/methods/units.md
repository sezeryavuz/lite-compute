# Quantities and calculations

Give each measured column its unit. Choose `1` for a dimensionless
quantity. Composite units support products, quotients, grouped factors
and integer powers. For example, `(mg/L)^2` is the variance unit for
a concentration. `mg/L^2` would square only the denominator.

LiteCompute treats unfamiliar symbols literally. It does not infer a
scale from the field name, convert algebraically equivalent expressions
or determine whether the study used a correct unit. Convert to one
declared representation before adding, comparing or joining values.

| Quantity | Recognized symbols | Example |
| --- | --- | --- |
| Length | m, cm, mm | 25 cm = 0.25 m |
| Duration | s, ms, min | 0.5 min = 30 s |
| Voltage | V, mV, µV, uV | 3 mV = 0.003 V |
| Mass concentration | g/L, mg/L, µg/L, ug/L | 0.012 g/L = 12 mg/L |
| Temperature | °C, K | 0 °C = 273.15 K |
| Temperature change | deltaC, deltaK | 10 deltaC = 10 deltaK |

`deltaC` and `deltaK` are application labels for differences. The
[SI relation between Celsius and kelvin](https://www.nist.gov/pml/special-publication-811/nist-guide-si-chapter-4-two-classes-si-units-and-si-prefixes)
uses an offset of 273.15 for an absolute reading. The offset cancels
in a difference. Adding that difference to a temperature gives another
temperature on the same scale. The sum of two absolute readings and
a vector norm of those readings are withheld. Means retain the location
unit. A spread uses the difference unit.

## Exact tables

Use the exact CSV route for additive measures in a single scale. For
a mixed column, use general CSV and convert each row before fitting.
Exact headers keep the six-place decimal contract. A unit can contain
atoms separated by `*` or `/`, with a signed nonzero integer exponent
of at most two digits after `^`. A product of temperature changes uses
`deltaK`. For a Celsius reading, choose a general table and use `°C`.

A line requires two distinct columns. Its slope compares changes.
A response in kg and a predictor in m/s give a slope in `kg/(m/s)`.
Equal units cancel to `1`. A response in K over seconds gives an
intercept in K, a slope in deltaK/s and a residual sum of squares in
deltaK². The line omits the sum of absolute temperatures. The standalone
exact summary requires an additive column. For the mean of an absolute
temperature, choose **Grouped moments** in a general table.

An older study may show the earlier slope label beside a warning.
Check its predictor, response and units. Recompute and compare the
estimate and receipt before quoting the units. Previously saved rows
remain readable if the label needs revision. Use a newly reviewed import
to correct a mixed or ambiguous label. The version history is retained.

Run `python3 -B tests/contract/temperature.py ./litecompute` to check
the elementary identities and refusals. Use
`tests/contract/temperature_upgrade.py` with separately built executables
from `ab7d60b` and the current build in that order to rehearse the
read-only warning and corrected replay.

## Inspect a conversion

Use **Convert units**. For heterogeneous readings, review the numeric
column as `mixed` and choose the source label column. Preserve unrecognized
values for a separate review. Each row must have a recognized label and
the target dimension must match. A successful step records the old and
new units, changed ordinals and the parameters for each encountered
scale. The output is `(input × factor + offset) / divisor`. Calculations
use exact decimal arithmetic and must fit the selected scale. A missing
number remains missing. The source version is unchanged.

## Two measurements share one unit column

Suppose a technician records two distances using the same scale in each
row. The instrument can change from centimetres to millimetres. A
label is part of both readings.

| Record | Near | Far | Source label | Near in m | Far in m |
| --- | ---: | ---: | --- | ---: | ---: |
| 01 | 25 | 40 | cm | 0.250 | 0.400 |
| 02 | 0 | 12 | cm | 0.000 | 0.120 |
| 03 | missing | 500 | mm | missing | 0.500 |
| 04 | 2 | missing | m | 2.000 | missing |

1. Preserve the leading zeros in the identifier. Use decimal for
   both readings, declare both units `mixed`, and identify the
   missing token. Keep the source symbols as text.
2. In **Convert units**, choose the first reading, the shared symbol
   column, metres and three fractional places. Review the conversion
   factors. The editor keeps the source labels while another field
   still uses mixed units.
3. Choose **Keep steps and add another**. Convert the second reading
   with the same symbol column. Leave **Keep the original unit labels**
   checked. The measurement headings now give the converted units.
   The symbol column still tells you how the distances were recorded.
4. Inspect both results in the preview and freeze a new version.
   Reversing the two steps or storing an intermediate version must
   give the same measurements. If labels belong to just one field,
   replacing them is a separate choice.

### Check an earlier preparation

An earlier conversion could replace `cm` with `m` after converting
the near reading, so the far reading in record 01 became **40 m**.
The correct result is **0.400 m**. In the [eight-record control](../../tests/science/shared_units.py)
this changed five of the seven available far readings. The previous
sum was 4,892 m. The corrected sum is 26.42 m. A replay under the
earlier rules also reproduced the incorrect sum exactly.

Open **Study history**. Follow **Explore records and sources** to the
original observations. A shared-label warning identifies a risk, even if
every recorded symbol happened to equal the target. Verify how each
instrument recorded the two measurements. Rebuild from the source
version and check the contributing rows and denominators before
interpreting the result. The stored calculation and replay evidence
remain unchanged. The warning covers dependent preparations and the
[API](../api.md#keep-a-source-unit-column) also stops further use.
Check copies exported before this review separately.

Run these controls with the [maintainer tools](../maintenance/implementation.md).
The last command needs separately built executables in different directories.
Use `c98e63b` only for the synthetic historical input, with no network
provider enabled.

```sh
python3 -IB tests/science/shared_units.py
python3 -B tests/contract/unit_labels.py "$exe"
python3 -B tests/contract/unit_labels_browser.py "$exe"
python3 -B tests/contract/unit_labels_upgrade.py "$older" "$exe"
```

## Derive a column

Use **Calculate a column**. Choose a stable new ID, name and expression
from the closed operation list. A dimensionless ratio can be passed to
the natural logarithm. To take a square root, supply a nonnegative
dimensionless number or a square unit. Division, square root, logarithm,
exponential and negative powers require floating review. Zero to a
nonpositive power, a zero denominator, a negative square root, nonpositive
log input, nonfinite output and nonzero products that underflow to zero
stop the operation. To exclude an observation, explain the exclusion in
a separate filter and review the changed population.

The [quantity checks](../../tests/contract/quantities.py) verify the
hand calculations, sign of each change, disallowed arithmetic, invalid
precision and protected domains on a disposable version.

```sh
python3 -B tests/contract/quantities.py ./litecompute
```

## Deep expressions

The form builds a tree with at most 64 nodes and eight levels, counting
each column or literal as a node. On the wire, shallow expressions can
nest operations under `args`. A deep expression uses a `prefix` array.
Read each operation first and then its operands from left to right.
For example, the absolute difference between compatible measurements
`a` and `b` has this representation.

```json
{"prefix":[{"op":"abs"},{"op":"sub"},{"column":"a"},{"column":"b"}]}
```

Unary operations consume one operand. Binary operations consume two.
The conditional `if` takes a Boolean test, the true branch and the false
branch in order. Every operand must be present, and the final one must
complete the tree. There are no node references. A direct API client
should use the flat form for five or more levels. This keeps an exported
recipe replayable within the 16-level envelope limit. To test both
boundaries, run `python3 tests/contract/trees.py ./litecompute`.
