# Choose the unit of analysis

A table of 12 rows could describe 12 specimens, two visits for six
participants or 12 measurements from one instrument. The row count
alone cannot decide which model applies. Start with the [population
profile](population.md) and write down what was sampled or assigned.

| Structure | What to enter | What to inspect |
| --- | --- | --- |
| Independent specimens | One unique key per specimen, an explanation of the sampling unit and the group assignment process | Unexpected duplicates, missing keys, selection, differences in follow-up and plausible confounders |
| Two visits per participant | A subject key, visit label and ordered contrast such as follow-up minus baseline | Duplicate visits, unpaired subjects, symmetry or normality of differences as appropriate |
| Technical replicates, survey weights, time dependence or clusters | Record the design and flag each source of dependence | Row summaries only for ordinary methods. A cluster of readings may contain little independent information |
| Censored measurements | Preserve censoring tokens and flags | Count records and levels. An ordinary fit to a substituted value can distort the estimate |

The unit key has to be separate from the response, predictors and group.
Identifier uniqueness is a consistency check. It cannot prove that the
subjects were sampled independently. The browser asks for confirmation
again after changes to the design. The API checks the same declaration,
the selected key values and any reported conflicts. A duplicate or missing
key stops ordinary inference even when a response is missing in that row.

**Example.** For Assay, select the specimen rows, specify B followed by A
and identify each specimen by `sample`. Confirm independence across
specimens. Review the missing measurements and choose common complete
cases. The effect is the mean for B minus the mean for A. If the IDs were
technical replicates from two shared batches, report the observed row
distributions. To change the question to batch means, create an explicit
aggregated version, document why each batch deserves equal weight and
check how many independent batches remain. Two batches cannot support
two separate within-group variance estimates.

## Decide before running

* Record whether groups were observed or assigned. The sampling frame,
  target population, possible confounders and limits to extrapolation
  belong in the design notes. These details alone cannot support a causal
  claim.
* Specify the effect, ordered groups, units and covariates. Use pooled
  variance only for a justified common-variance model. A preliminary
  normality or variance test cannot make this decision for you.
* For related ordinary tests, name the family and freeze its membership.
  Review both raw and adjusted probabilities. A marginal 95% interval
  refers to one effect. It does not provide simultaneous coverage.
* Mark an analysis chosen after seeing results as exploratory. Keep prior
  runs and explain the change. Check missingness, skew, influential values,
  residual structure and the possible effect of selection on the result.

## Reproducible refusals

Run `python3 tests/contract/design_rules.py ./litecompute` after installation.
It uses an ephemeral library and synthetic data. It checks incompatible
options, dependency flags, repeated IDs, units, ambiguous design terms,
invalid support, probability endpoints and unresolved families. Use
[the API guide](../api.md) for authentication and bounded requests.
