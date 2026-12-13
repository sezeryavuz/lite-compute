# Which observations count?

Start with **Missing patterns and duplicate units**. Choose the columns
that must be jointly observed, then optionally choose a group and a
sampling key. Profile keeps missing rows. A row is complete when all
chosen columns are present. Include the key in that list if an
unidentified row should count as incomplete.

An ID is a label. Keep leading zeros. Each observed ID contributes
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
