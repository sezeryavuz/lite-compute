<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/assets/hero-narrow-dark.svg">
  <source media="(max-width: 600px)" srcset="docs/assets/hero-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
  <img width="100%" src="docs/assets/hero.svg" alt="LiteCompute fits a line through five time and distance pairs. The slope is two metres per second and a fresh replay matches the result.">
</picture>

**LiteCompute** keeps local dataset versions and shows which measurements, decisions and methods produced a result you can replay offline.

For AI-assisted research, an optional local MCP adapter lets a scoped client inspect a study and verify a replay. [Human quickstart](#run-your-first-study) · [Connect an AI assistant](docs/connect.md) · [Developer API](docs/api.md)

**Single-owner development build** for macOS on Apple silicon and Linux on arm64 or amd64. Check the [tested platforms and open reviews](docs/status.md). Scientific, security and distribution reviews remain open. [Review earlier results](#review-an-earlier-result) before reusing them.

* **Laptop defaults** allow a source up to 512 MiB, two million rows and 256 columns. Methods have lower limits. Review binary64 conversion before numerical analysis.
* **Exact CSV** accepts up to 8 MiB, 50,000 rows and 16 columns. Enter up to six decimal places. The fitted line and summaries retain rational values.

## Run your first study

1. **Build a clean checkout.** Start with Git, Python 3.12 or 3.13, make, a C toolchain, curl and tar. Review the [pinned build inputs](packaging). Initial acquisition needs network access. For an existing archive, [verify and unpack it offline](docs/operations/local.md#assemble-and-unpack-a-local-archive). There is no official signed release.

   ```sh
   python3 -B packaging/install.py
   ./litecompute probe
   ```

   The installer checks a [synthetic Welch calculation](docs/operations/local.md#verify-a-numerical-installation) offline after acquiring the build inputs. Look for **B minus A = 2 mg/L and df = 5**. On a fresh copy this includes the first numerical library load.

2. **Create a private library.** Run the command below, open the printed loopback address and enter the one-time owner code. On later starts omit `--init`. Stop with Control-C.

   ```sh
   ./litecompute serve --init --data data
   ```

3. **Fit and verify.** Choose **Open Motion sample**, confirm the sample rights and freeze the version. Choose **Preview selection**. At the missing-distance stop, choose **Use complete pairs** and preview again. Check the rows, then **Run analysis → Replay here → Confirm local replay**. Look for **Fresh replay · exact match**. No provider setup is needed.

If a connection drops, [check the submitted job](docs/api.md#recover-a-submitted-calculation) in **Study history → Inspect jobs** before running it again.

For a terminal check, run `python3 -B tests/contract/motion.py ./litecompute`. It uses two fresh libraries and checks both versions, including negative cases. See [offline package verification](docs/operations/local.md#check-a-transferred-candidate-before-extraction), [starting and reopening](docs/operations/local.md#start-and-reopen), [removal](docs/operations/local.md#remove-the-application) or the [disconnected container exercise](docs/operations/hosting.md#measure-before-considering-a-host).

### Save the example files

Open **Motion**, **Assay** or **Factorial**. Before importing, choose
**Download sample CSV** and expand **Verify** to compare the file size
and SHA-256. The browser checks the complete example first. No dataset
is created by downloading. The corrected Motion file is available from
**Correct record 5** after the first fit.

```sh
shasum -a 256 motion.csv
```

The original Motion file contains 42 bytes and its SHA-256 starts with
`37dd978a2081`. See [both source digests](testdata/vectors.json) and
the [other sample checks](tests/contract/samples_browser.py). A source
digest identifies the file. The result digest below identifies the fit.

## Why five pairs?

**How fast did the object move?** Seven readings → six in the selected window → five complete pairs → **2 m/s**. The [standalone REST, CLI and MCP examples](docs/connect.md#reproduce-without-a-model) verify that slope and the replayed result without a model account.

The [seven source records](web/examples/motion.csv) contain the following observations. Time is in seconds and distance in metres.

```csv
time,distance
0,0
1,2
2,4
3,6
4,8
5,
6,30
```

**7 present → 6 selected → 5 used.** The inclusive range 0–5 s excludes record 7. Record 6 has no distance. It leaves the fit only after the explicit complete-pair choice. Inspect the recipe and the source ordinals before calculating.

![Motion selection showing the complete pairs decision, record 6 missing and record 7 outside the range](docs/assets/exclusions.png)

The fitted line is **distance = 2 × time**, with an intercept of **0 m**. The core result SHA-256 begins `f337ff1d9f71`. Check the [complete vectors](testdata/vectors.json) and [independent rational calculation](tests/science/independent.py). Five perfectly aligned pairs alone cannot establish predictive accuracy.

### Change one measurement

Choose **Correct record 5**. Confirm the new source and repeat the same selection. The 4 s reading changes from 8 to 9 m. The slope rises to **2.2 m/s**, the intercept becomes **−0.2 m** and the row positions used stay the same. **Study history** keeps both runs. Try **Compare runs** to check the slope and intercept separately. If two distinct estimates round to the same value, the comparison shows the [underlying values](docs/api.md#account-for-a-changed-measurement).

Move the **Predictor position** slider in **Compare the fitted lines**. At 4 s the recorded distance rose by 1 m. The fitted distance rose by **0.6 m**, from 8 to 8.6 m. At 1 s the two fits agree. At 0 s the current fit is 0.2 m lower. Use the arrow keys to inspect their [shared range](docs/api.md#account-for-a-changed-measurement).

Click a point or open **Inspect a plotted record** and use the arrow keys. Select **Record 5**. The observation is **9 m** and the new fit is **8.6 m**, so the residual is **+0.4 m**. Choose **Inspect record 5** to check line 6 of the corrected file. The list separates overlapping points. It covers the first 40 used rows. For later records, open **Inspect diagnostic rows**.

![At 4 s the reference line predicts 8 m and the corrected line predicts 8.6 m. The selected fifth observation lies 0.4 m above the corrected line.](docs/assets/correction.png)

For an [exact summary of the same distances](docs/api.md#compare-two-exact-summaries), keep the five available readings in the 0–5 s window. Correcting the last pair raises the mean from 4 to 4.2 m. The sum rises from 20 to 21 m.

[Find an edit beyond the preview](docs/api.md#find-changes-beyond-the-preview). With four fair coin flips, the chance of more than three heads is 1/16. For more than four heads it is zero. **Find changed evaluations** locates that one change among 10,000 inputs.

### Compare two independent groups

In **Assay**, review the category correction and the conversion from µg/L to mg/L. Freeze the prepared table. Confirm the synthetic sampling design and select common complete cases. One control leaves nine specimens. Two missing values leave three in A and four in B. The Welch difference **B − A = 2 mg/L** has a 95% interval of approximately **−0.347 to 4.347 mg/L**, with 5 degrees of freedom and a two-sided p-value near 0.0800. The interval includes zero.

![Group means of 11 and 13 mg/L with their difference, interval, standard error and excluded records](docs/assets/assay.png)

Try an exploratory exclusion. Choose **Change choices** and **Add filter**. Keep the specimen rule and add **sample** → **Different from** → `008`. Mark the choice as exploratory, review the design, then preview and run. The selection drops to eight and the analysis to six. **What changed?** shows group B losing one observation and the difference falling to **1.333333 mg/L**. Compare both intervals before interpreting the shift.

For categorical data, [inspect the full table](docs/methods/population.md#inspect-a-long-result) or [follow a corrected response](docs/api.md#one-corrected-response). One correction can change percentages in groups whose counts stayed the same.

[Trace a corrected visit](docs/api.md#follow-a-visit-after-reordering). Two rows swap places. Only one measurement changes. The comparison shows the reading from reference row 7 at its new position in row 1.

[Check which pairs contribute to a test](docs/api.md#when-an-exact-test-becomes-unavailable). A zero difference can leave the rank-biserial correlation unchanged while making an exact test unavailable.

[Compare correlations across versions](docs/api.md#compare-associations-after-one-correction). Correcting one temperature changes 15 pairs in a 16-column study. Find the variable and see why one tie moves two ranks.

For a descriptive study, [compare the groups side by side](docs/api.md#one-changed-temperature). Changing one reading can raise the mean and leave the median unchanged. With a family of tests, [inspect each adjusted probability](docs/api.md#one-changed-test). One changed input can affect other hypotheses.

### Check a model at full size

**Factorial** fits all **120,000 observations**. The intercept and two coefficients are **10, 2 and −3**. R² is **13/14**. Choose **Inspect one interval → x** to see the narrow 95% interval around 2 mV. Switch to **z** to find the interval around −3 mV. The [individual view](docs/methods/regression-units.md#read-one-coefficient) expands each interval to the full plot width. Expand **Inspect diagnostic rows** and select **Scan all fitted rows** to [locate unusual observations](docs/api.md#locate-unusual-fitted-rows) across the whole fit. Choose a block with the arrow keys, go to a diagnostic row and select **Inspect input record** to trace it back to the measurements.

![The x coefficient is 2 mV. Its 95% interval spans approximately 1.99434 to 2.00566 mV. All 120,000 observations are present, selected and used](docs/assets/factorial.png)

To check a different variance assumption, choose **Change choices** followed by **Review Linear regression with HC3**. Check the predictors, independence and numeric conversion again, then [compare the intervals](docs/api.md#compare-two-variance-choices). Mark the analysis exploratory if you chose it after seeing the results.

## Reproduce or share

**Replay here** checks the original bytes, rebuilds derived inputs and recomputes without a result cache. For another library, review the recipient, the contributing sources and their current permissions before exporting.

![A receipt travels as a summary. A recipe requires matching inputs. A full package includes instructions and all original rows](docs/assets/sharing.svg)

* **Receipt** provides an approved summary. Open it in **Replay** for reading only.
* **Recipe** includes the steps, digests, environment and reference summaries. In **Replay**, supply independently authorized matching files. All original digests must match before a new import begins.
* **Full** includes originals, even excluded rows, and available diagnostic records. Review the [file list](docs/assets/export.png). In a fresh library choose **Replay**, inspect the bundle, check its origin and confirm permission before importing.

Check [the replay in a fresh library](docs/assets/replay.png) or [its narrow dark layout](docs/assets/narrow.png). Exchange the manifest SHA-256 through a trusted channel, then enter it before inspection. [REST clients](docs/api.md) can stream the same file or retrieve individual parts. Even an aggregate or a difference across runs can disclose sensitive information.

## What runs locally

![A browser or scoped client calls the Go service. It manages private SQLite records, immutable objects, and isolated short-lived workers](docs/assets/architecture.svg)

One Go coordinator serves the embedded UI and [`/api/v1`](docs/api.md), validates grants, manages the private catalogue and bounds work. It starts isolated workers for parsing and computation. If the isolation check fails, the job stops. Research inputs cannot supply executable code, SQL or a network destination.

* Import CSV, TSV, flat JSON, JSONL and flat Parquet. Review source rights, stable IDs, [types, missing tokens and units](docs/methods/interpretation.md). [Compare labels that look alike](docs/methods/interpretation.md#when-two-labels-look-the-same) before filtering. [Resume an unfinished check](docs/api.md#resume-or-cancel-an-import) in the library.
* Prepare a derived table with typed expressions, grouping, joins or reshaping. Use [Explore records and sources](docs/api.md#trace-observations) to follow a transformed value through both tables in a join.
* Search the [method catalogue](internal/api/methods.go) for summaries, association, group tests, linear models, family adjustments and distribution calculations. Check [withdrawn versions](docs/methods/compatibility.md#comparison-notes) before reusing older calculations. [Identify the sampling unit](docs/methods/design.md) and any pairing. Unsupported dependence, clustering or weighting blocks inference. Descriptive work remains available. **Tukey/Kramer and Games–Howell are unavailable** during [numerical review](docs/methods/discrepancies.md).
* [Provider settings](docs/operations/providers.md) open offline. Optional public discovery requires separate configuration and confirmation. The numerical runtimes are pinned build inputs. The reference suite and maintainer tools are separate downloads.
* [Choose local, Docker or managed Linux hosting](docs/operations/managed.md). A paired Mac or Linux client can reach a private library on Railway over mutual TLS. Jobs execute on the selected service and continue after the client disconnects.
* Review the [scientific checks](docs/methods/verification.md), [first browser results](docs/evidence/performance.md#from-launch-to-the-first-saved-result), [resource measurements](docs/evidence/performance.md#find-a-measurement), [disconnected container rehearsal](docs/evidence/disconnected.md), [hosting requirements and costs](docs/operations/hosting.md), [operator recovery procedure](docs/maintenance/release.md) and [standalone receipt client](examples/receipt_client.py). Simulation does not certify hosted operation.

## Review an earlier result

Keep the earlier export. Open the saved run and review the suggested method version before starting a new calculation. The [compatibility notes](docs/methods/compatibility.md#comparison-notes) list the affected versions.

| If the study used… | Check before reuse |
| --- | --- |
| Benjamini–Hochberg 1.0.0 | [Check tiny adjusted probabilities by hypothesis](docs/methods/design.md#log-adjustments-by-hypothesis). A tie near zero can leave a result between two representable values. |
| Descriptive analysis through 1.0.1 or grouped quartiles | [Recheck spread and the records at the fences](docs/methods/translation.md#quartiles-with-distant-observations). Two quartiles can display the same value even when their difference is measurable. |
| Spearman 1.0.0 | [Count differing ranks](docs/methods/ranks.md#when-one-rank-changes). A large sample can conceal a one-record change behind a displayed correlation of 1 or −1. |
| Kruskal–Wallis 1.0.0 | [Check nearly equal rank sums and extensive ties](docs/methods/ranks.md#nearly-equal-rank-sums). A small difference could disappear, or ties could distort H and its probability. |
| A copied field or a timestamp conversion | [Check missing reasons and written offsets](docs/methods/interpretation.md#copying-a-field-with-its-source-notes). Earlier copies could show four generic nulls where the source distinguished four reasons. |
| A floating group, visit or outcome | [Count both signs of zero together](docs/methods/population.md#which-zero-counts). Earlier calculations could split one group into two, even on an exact replay. |
| A binary64 selection filter | [Compare the entered and rounded limits](docs/methods/population.md#a-threshold-between-two-stored-values). A rounded threshold can change which rows contribute even when a replay matched. |
| A join, pivot or sampling key | [Check which records could match](docs/api.md#matching-records-across-files-and-visits). A blank ID can look like a participant. Two distinct integers can have the same floating-point representation. |
| Multiple measurements sharing one column of per-row units | [Keep source labels when converting each measurement](docs/methods/units.md#two-measurements-share-one-unit-column). Check affected calculations against the original records. |
| Means, covariance, correlations or ANOVA | [Cancellation, large changes of scale and nearly straight lines](docs/methods/centering.md) |
| Two Fisher results | [Check the event and other outcome](docs/api.md#when-the-other-outcome-changes). Earlier comparisons could report equal estimates when the reference labels differed. |
| Fisher 1.0.0 or rank tests | [Very small probabilities and missing tails](docs/methods/small-probabilities.md) |
| Regression or HC3 through 1.0.3 | [Residual spread, rank and intervals under extreme measurement scales](docs/methods/regression-units.md) |
| Regression, Pearson or ANOVA | [Logarithms of very small test probabilities](docs/methods/log-tests.md) |
| A distribution replay marked **within tolerance** | [Recheck any flagged transfer with its original reference](docs/methods/precision.md#review-a-distribution-transfer) |
| Distribution through 1.0.4 | [Very small degrees of freedom and the sign of normal cutoffs](docs/methods/precision.md) |
| Distribution through 1.0.3 | [Extreme F, chi-square and normal inputs](docs/methods/distributions.md#extreme-f-chi-square-and-normal-values) |
| Distribution through 1.0.2 | [Extreme Student t results](docs/methods/distributions.md#extreme-student-cutoffs) |
| Distribution through 1.0.1 | [Binomial and Poisson cutoffs](docs/methods/distributions.md#integer-cutoffs) |

## Stewardship

Read [Contributing](CONTRIBUTING.md), [security reporting](SECURITY.md), the [maintainer guides](docs/maintenance/README.md) and [changelog](CHANGELOG.md). Cite the software using [CITATION.cff](CITATION.cff) and cite each source dataset separately.

Original software is [Apache-2.0](LICENSE). Original documentation and [artwork](docs/assets/README.md) are CC BY 4.0. Designated synthetic examples are CC0. See the [boundaries](NOTICE) and [third-party notices](THIRD_PARTY.md).
