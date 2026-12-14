# Which observations count?

Start with **Missing patterns and duplicate units**. Choose the columns
that must be jointly observed, then optionally choose a group and a
sampling key. Profile keeps missing rows. A row is complete when all
chosen columns are present. Include the key in that list to count a
declared missing ID as an incomplete row.

An ID is a label. Keep leading zeros. Each known ID contributes
one distinct unit. An additional record for that ID increments the
duplicate count. The number of records equals distinct units plus
duplicates plus unknown keys. A single unit can occur in several groups.
Compare the study-wide count to the group counts before deciding on
independence. A count alone cannot establish an independent design.

The first 1,000 distinct missingness patterns in row order have separate
counts. Later occurrences of those patterns still count there. Overflow
counts records from other patterns. Column totals cover every selected
row. For large labels a pattern can be a mask of zeros and ones in
recipe column order, with one indicating a missing field. The interface
decodes these masks. Reports with over 100,000 group by column cells or
an oversized response stop during review.

## Frequency tables

For **Frequencies and cross-tabulation**, choose one response and
optionally one group. Missing required fields stop the request until
you explicitly choose available cases. The denominator includes only
observed response and group pairs. Adding a sampling key to contextual
information does not remove observations with unknown keys from a
descriptive table. Use a profile to audit those keys. Model and test
requirements are stricter.

The following eight synthetic records exercise the boundaries.
An em dash marks a missing field. The literal label None is present.

| ID | Group | Outcome |
| --- | --- | --- |
| a | L | yes |
| a | L | no |
| b | L | — |
| b | R | yes |
| — | R | yes |
| d | — | yes |
| e | None | no |
| f | R | — |

The profile finds five units, two extra records and one unknown key.
Four records are complete across all columns. The frequency table has
five eligible pairs and three unknown pairs. The two observed R outcomes
are both yes. The row fraction for (R, yes) is 2/2, the column fraction
is 2/3 and the total fraction is 2/5. A declared unused category has a
count of zero. Its conditional fraction has no denominator and is
reported as null. If no pair survives the explicit choice then every
fraction is undefined. Never substitute a measured zero for missing data.

One-way tables admit up to 10,000 categories. Cross-tabulations admit
100 groups and 100 outcomes. Choose short meaningful labels because
labels are repeated in the output. Declared levels include unobserved
values. Boolean labels are `true` and `false`.

## Inspect a long result

The saved result opens in groups of 20 entries. For longer tables, type a
page number and press Enter. Previous and Next work with the keyboard.
The status line gives positions within the displayed list. These
controls read the saved counts in this tab. They send no query, create
no analysis and leave the denominators unchanged.

* In the missingness profile, choose the column for the group table.
  A separate **No group label** table keeps unidentified groups visible
  even when you filter the known names. Under **Missing patterns**, ask
  for complete records or patterns missing a specific column. This
  searches only the retained patterns. Read the overflow warning when
  comparing them with column totals.
* In a frequency table, find a group or response by part of its label.
  To distinguish two labels differing only by a space, check **Match
  displayed text exactly** and copy the label including any quotes.
  A zero count can have a defined total fraction and an undefined row
  fraction. Look at **Row n** and **Column n** before interpreting it.
* For Pearson chi-square, inspect the observed and expected counts and
  both residuals on the same row. Read the sign before the magnitude.
  The residuals describe departures within this table. They do not
  establish separate significance tests for each cell.

One [synthetic example](../../tests/contract/count_examples.py) has
100 groups and 100 declared responses. Only six of nine records have
both labels. On page 500 the last cell contains three records, four in
its group, three with that response and six eligible. Its row, column
and total fractions are 3/4, 3/3 and 3/6. Filtering to one response
leaves all three fractions unchanged. The [keyboard checks](../../tests/contract/counts_browser.py)
also inspect 1,000 retained patterns across 200 measures in the laptop
profile, an empty search, a zero cell in a fixed-margin test and a
Wilson interval with a named event.

## When is inference available?

A Wilson interval needs a declared event in a binary response and
identified independent trials. A dictionary distinguishes zero observed
events from an unknown label. The 95% score interval has lower endpoint
zero after zero events and upper endpoint one after all successes.
Do not treat replicate measurements as separate trials.

A Pearson chi-square test needs nonempty margins and every expected
count at least five. The expected count is row total times column total
divided by the grand total. The statistic sums squared deviations
divided by those expectations. Inspect the standardized residuals and
Cramér's V, which scales the statistic by sample size and table shape.
For a two by two fixed-margin design, Fisher's probability-ordered test
uses a conditional odds ratio in the declared direction. A boundary
estimate stays zero or infinite. The software adds no pseudocount.

Run `python3 -B tests/contract/populations.py ./litecompute` after
unpacking. The [R reference](../../tests/science/oracle.R) uses
`complete.cases`, `table` and `prop.test` without continuity correction.
The [API checks](../../tests/contract/populations.py) independently
recompute denominators and exercise pattern and category limits.

## Present text and unknown identities

An empty or whitespace-only string can be present in the original text.
Unless declared a missing token during import, it stays present in
the column and missingness pattern. It identifies nobody. Profile
1.0.1 counts each such row as unidentified, like a null key. A mixed
unit column cannot serve as a key. Leave that choice empty to review
missingness alone. Text such as ` 2` and `2` remains distinct.

Consider two visits with all six measurements present.

| ID | Pre (s) | Post (s) | Can we pair these rows? |
| --- | ---: | ---: | --- |
| Empty on both records | 2 | 1 | No |
| 2 | 3 | 1 | Yes |
| 3 | 4 | 1 | Yes |

There are two named participants, two extra visits by named participants
and two unidentified records. At each visit there are two identified
units, no duplicates and one unidentified record. All six readings
still sum to 12 seconds. The earlier profile could report three
participants and no unknowns. Pairing the empty keys would produce
a mean difference of (1 + 2 + 3) / 3 = 2 seconds.

Review the unlinked records before making a selection. If the study
supports excluding them, explicitly select the known IDs. The two
identified differences are 2 and 3 seconds. Their mean is 2.5 seconds.
This describes a different population. Check whether the reasons for
absent identifiers could bias the estimate.

## A threshold between two stored values

Consider an instrument with the following three readings. The second
measurement, 2⁵³, and the third one, 2⁵³ + 2, are consecutive binary64
numbers. The integer between them is exact as a decimal.

| Record | Distance x, m | Time y, s |
| --- | ---: | ---: |
| 1 | 0 | 1 |
| 2 | 9007199254740992 | 2 |
| 3 | 9007199254740994 | 3 |

For **x less than 9007199254740993 m**, records 1 and 2 belong in
the study. The length of the selected y vector is √(1² + 2²) = √5 s.
An earlier analysis could round the threshold down by a metre,
drop the second record and give 1 s. The saved recipe still displayed
the entered threshold. Repeating this earlier calculation could report
an exact match.

The same issue affects much smaller numbers. A distance displayed
as `0.1` passed a preparation filter below `0.10000000000000001` and
failed the older analysis filter. Even when the analysis uses only y,
its population depends on how x was compared.

1. Inspect the measurements, the column representation and the records
   that passed the filter. Keep the original source and receipt.
2. If the written decimal is the scientific limit, start from the original
   measurements and use an exact decimal column of sufficient scale.
   Converting an already rounded measurement cannot recover missing digits.
3. If the measurement and the comparison both use binary64, select a
   representable limit justified by the study. For this example,
   `x < 9007199254740994` selects the same two records. That is a
   different recipe. Record why it is appropriate before running it.
4. In **Review filter**, inspect the entered and rounded values. Check both
   ends of each interval. Preview again and [inspect every selected
   record](../api.md#finding-every-contributing-record) before interpreting
   the new result. Review previous transfers with their recipients.

The check compares each decimal request to the shortest decimal
spelling that reads back as the same binary64 value. Equivalent spellings
such as `0.1` and `0.1000` are accepted. This convention preserves the
order used by preparation on stored numbers. It does not make decimal
fractions exactly representable in binary.

### Reproduce the discrepancy

At `aa13a37` the preparation and analysis counts were 2 and 1 for
the large-integer example and for the two decimal thresholds
`0.10000000000000001` and `1.00000000000000001`. The integer and
fixed-scale comparisons agreed. [Selection checks](../../tests/contract/selection_bounds.py)
cover the six single-value operators, both interval endpoints and a
filter outside the projection. A [keyboard check](../../tests/contract/selection_bounds_browser.py)
exercises both narrow and wide screens.

To inspect an earlier library safely, use two complete installations
and the [upgrade check](../../tests/contract/selection_bounds_upgrade.py).
Set `old` to the executable built at `ba396c7` and `new` to the one built
at `2223e1e`. Use the repository's [test environment](../maintenance/implementation.md).
The test creates a disposable library and reconstructs a queued request
while the service is stopped. A new calculation with the corrected limit
still uses the earlier table's parser. Its first replay must identify the
[changed reader](../evidence/exchange.md#quoted-text-across-a-reader-update)
and agree on the other 26 result digests. The reconstructed run must
replay exactly both before and after restart. The older check at
`a14a4dd` applies to an update that keeps the original reader.

```sh
python3 -B tests/contract/selection_bounds.py "$new"
python3 -B tests/contract/selection_bounds_browser.py "$new"
python3 -B tests/contract/selection_bounds_upgrade.py "$old" "$new"
```

## Which zero counts?

A floating-point measurement can store either sign of zero. Both
satisfy `x = 0`. Use `0.0` as their shared level when specifying an event
or a contrast. If the written tokens are identifiers whose spellings
matter, import them as text and inspect their frequencies first.

Consider four measurements in metres. The grouping variable `x` is a
dimensionless binary64 number.

| Observation | Original x | Measurement (m) |
| ---: | ---: | ---: |
| 1 | −0 | 2 |
| 2 | 0 | 4 |
| 3 | −0.0 | 3 |
| 4 | +0.0 | 6 |

The equality filter selects all four. Their sum is 15 m and their sum
of squares is 65 m². The mean is 3.75 m and the sample variance is
(65 − 15² / 4) / 3 = 35 / 12 m². A proportion counting zero has four
events out of four. There is no second group for a Welch comparison.

At `ba396c7` the same filter selected all four, yet grouping by printed
floating-point values split records 1 and 3 from 2 and 4. A contrast
between the two spellings returned −2.5 m. Its exact replay reproduced
the mistake. The corrected calculation at `4a6847f` uses numeric equality
for groups, visits and outcomes. It leaves the original bytes and typed
table intact. If records 5 and 6 instead supply a real second group
`x = 1`, measuring 6 and 8 m, the zero group minus the one group is
3.75 − 7 = −3.25 m.

When **Review numeric levels** appears, inspect the saved fields and
their types. The notice applies to older calculations with a floating
group or a floating categorical response. It is conservative because an
aggregate alone may not reveal the original signs. Check both margins
of contingency tables and review the event and direction. Start a new
run under **Review levels**. Compare the counts before interpreting any
effect. Keep earlier exports with a note about the discrepancy.

For the [four-row regression](../../tests/contract/numeric_levels.py),
use `old` and `new` executables from `ba396c7` and `4a6847f` in the
[test environment](../maintenance/implementation.md). The upgrade
uses a temporary library, tests an earlier transfer and reconstructs
two queued attempts while the service is stopped.

```sh
python3 -B tests/contract/numeric_levels.py "$new"
python3 -B tests/contract/numeric_levels_browser.py "$new"
python3 -B tests/contract/numeric_levels_upgrade.py "$old" "$new"
```
