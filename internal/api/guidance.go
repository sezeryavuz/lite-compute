// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Each entry describes the estimand, its dimensions, a method-specific
// eligibility check and a reproducible reference in the source distribution.
// A test path is evidence to inspect. It never confers a release decision.
type guidance struct{ question, units, eligibility, reference string }

var methodGuide = map[string]guidance{
	"summary":      {"What is the exact average?", "Sum, mean and extrema use the measurement unit.", "One or more additive measurements in the fixed six-place representation. Use general summaries for absolute temperature.", "contract/motion.py science/legacy.py"},
	"ols1":         {"How much does the response change per unit of the predictor?", "Slope is response change per predictor change. SSE has squared response difference units.", "At least three complete pairs and a nonconstant predictor. Descriptive only.", "contract/motion.py science/legacy.py"},
	"profile":      {"Which units, duplicates and missing patterns are present?", "Counts of records, distinct keys and missing entries.", "Keeps missing records. The first 1,000 patterns are itemized and overflow is counted.", "contract/populations.py"},
	"frequency":    {"How common is each outcome within groups?", "Row, column and overall proportions are dimensionless.", "Inspect unknown labels and denominators. Empty margins give undefined proportions.", "contract/populations.py"},
	"wilson":       {"What range is compatible with this event proportion?", "The sample fraction and the 95% interval are dimensionless.", "Declare the event and at most two outcomes. Supply the full dictionary to count an unobserved event.", "contract/populations.py"},
	"moments":      {"Where are the group averages and how variable are the readings?", "Variance uses squared difference units. The sum is omitted for absolute temperature.", "At least two observations for sample variance. Choose population variance explicitly.", "contract/reductions.py science/accumulator.py"},
	"describe":     {"How skewed is the distribution and which points are beyond the fences?", "Location uses the original unit. IQR, MAD and SD use difference units.", "Choose up to 100 probabilities from zero to one, inclusive. Inspect the ordered values.", "contract/reductions.py contract/domain.py contract/order_statistics.py"},
	"covariance":   {"How much variation is shared on the original scales?", "Product of the two difference units.", "At least two common complete rows. A constant series can have zero covariance.", "contract/domain.py"},
	"pearson":      {"How strong is a linear association?", "The correlation and Fisher z interval are dimensionless.", "Positive variation in both series. An interval requires one prespecified pair, at least four units and nonperfect association.", "contract/domain.py contract/design_rules.py contract/nearly_affine.py contract/affine_limits.py science/reference_affine_limits.py"},
	"spearman":     {"How closely do the ranks move together?", "Dimensionless correlation of average ranks.", "Numeric or ordered levels with variation. Check rank differences even if the magnitude rounds to one. No permutation probability is available.", "contract/ordinal.py contract/domain.py contract/rank_order.py"},
	"one":          {"How far is the sample mean from a stated reference?", "Mean minus the reference in difference units.", "At least two measurements with a finite nonzero standard error.", "contract/math_checks.py"},
	"welch":        {"How different are the two group averages?", "First mean minus second mean in difference units.", "Two or more independent units in each arm. The combined standard error must be positive.", "contract/comparisons.py"},
	"student":      {"How do the means differ under a common variance?", "First minus second in difference units. Pooled d is dimensionless.", "Two or more per arm and a nonzero pooled SD. Explain the common variance assumption.", "contract/comparisons.py"},
	"paired":       {"How much did a measurement change between two visits?", "First visit minus second in difference units. Standardized dz is dimensionless.", "One observation per subject and visit, at least two complete subjects and nonconstant differences.", "contract/comparisons.py"},
	"yuen":         {"How sensitive is a difference to the outer tails?", "Difference of 20% trimmed means in difference units.", "Independent groups with at least ten observations each. Inspect winsorized spread.", "contract/secondary.py contract/math_checks.py"},
	"mann_whitney": {"How often does a first-group value exceed a second-group value?", "Dimensionless probability with half credit for ties.", "Exact through 24 observations without ties. Otherwise the large-sample test requires 20 per arm. Smaller cases report the estimate alone.", "contract/ordinal.py contract/comparisons.py"},
	"signed_rank":  {"Are paired differences distributed symmetrically around zero?", "Dimensionless rank-biserial effect. Round differences in the recorded unit.", "Exact through 20 pairs without ties or zeros. Otherwise at least 20 nonzero pairs for the approximation. Zero differences are counted and omitted.", "contract/ordinal.py contract/comparisons.py"},
	"kruskal":      {"Do three or more groups have the same distribution?", "Dimensionless rank statistic and tie correction.", "Five or more units per group with some variation in the combined ranks. Extensive ties can make the chi-square approximation unreliable.", "contract/ordinal.py contract/comparisons.py contract/rank_balance.py"},
	"chi_square":   {"Are two categorical attributes associated?", "Cell counts with dimensionless departures and Cramér’s V.", "Independent integer counts in mutually exclusive cells. All expected counts at least five and no empty margins.", "contract/secondary.py contract/populations.py"},
	"fisher":       {"How do the event odds differ with margins fixed?", "Conditional event odds ratio for the first group relative to the second.", "Two groups and two levels with positive margins. A boundary odds ratio can be zero or infinite.", "contract/secondary.py science/conditional.py"},
	"welch_anova":  {"Do independent group means differ with unequal variances?", "Group means use the response unit. F is dimensionless.", "At least two groups with two or more observations and positive variance in each.", "contract/comparisons.py"},
	"anova":        {"Do groups share a mean assuming a common variance?", "Group means use the response unit. F and eta squared are dimensionless.", "At least two observations in each of two or more groups. Inspect residual spread.", "contract/comparisons.py contract/models.py"},
	"tukey":        {"Which pairs differ under a common variance?", "Simultaneous differences in response difference units.", "Withheld during independent review of the studentized range probabilities.", "science/posthoc.py science/range_check.py"},
	"games_howell": {"Which pairs differ with unequal variances?", "Simultaneous differences in response difference units.", "Withheld during independent review of the studentized range probabilities.", "science/posthoc.py science/range_check.py"},
	"linear":       {"How does the expected response vary with the chosen predictors?", "Each slope is response change per term unit. RMSE and residual SD use response difference units.", "More independent cases than design columns, including the intercept. A full-rank design and a stable scaled solve are required.", "contract/models.py contract/secondary.py contract/thresholds.py contract/regression_scale.py"},
	"hc3":          {"How sensitive are coefficient intervals to unequal variance?", "Same slopes as ordinary least squares. Standard errors use coefficient units.", "Independent cases, full rank, positive residual degrees of freedom and every leverage gap above 1e-12.", "contract/secondary.py contract/thresholds.py contract/regression_scale.py science/check_hc3.py"},
	"holm":         {"How can a family of tests control any false rejection?", "Adjusted probabilities are dimensionless. Intervals remain marginal.", "One resolved ordinary raw probability for every hypothesis in a declared family. No subsets or simultaneous inputs.", "contract/math_checks.py contract/design_rules.py contract/families.py contract/family_probabilities.py"},
	"bh":           {"How can a family control its false discovery rate?", "Adjusted probabilities are dimensionless. Intervals remain marginal.", "Include every raw probability. Explicitly justify independent or suitable positive dependence.", "contract/math_checks.py contract/design_rules.py contract/families.py contract/family_probabilities.py"},
	"dot":          {"What is the sum of aligned products?", "Product of the two vector units.", "Use two columns from the same ordered table. Absolute temperatures require an explicit transformation.", "contract/domain.py contract/quantities.py"},
	"norm":         {"How long is this vector?", "Euclidean length has the vector unit.", "At least one finite value. Absolute temperatures require an explicit transformation.", "contract/domain.py contract/quantities.py"},
	"distribution": {"What is the probability, density, mass or quantile?", "Normal quantiles use the stated unit. Densities use reciprocal units. Other probabilities are dimensionless.", "Use interior probabilities for quantiles and integer counts for discrete distributions. Inspect log values for extreme tails.", "contract/math_checks.py contract/tails.py contract/quantiles.py contract/inversion.py contract/wide_t.py contract/scaled_inputs.py contract/tiny_f.py contract/small_shapes.py contract/normal_offsets.py"},
}

func (d descriptor) guidance(l Limits) Map {
	g := methodGuide[d.key]
	refs := strings.Fields(g.reference)
	for i := range refs {
		refs[i] = "tests/" + refs[i]
	}
	designs := []string{d.design}
	sampling := "Describe the observed rows only."
	missing := "complete_cases"
	if d.design == "independent" {
		sampling = "One unique sampling or assignment key per independent observation."
	} else if d.design == "paired" {
		sampling = "Two visits keyed to each independently sampled subject."
		missing = "complete_pairs"
	} else if d.key == "pearson" {
		designs = append(designs, "independent")
		sampling = "An interval requires independent units and bivariate normal sampling."
	}
	switch d.key {
	case "profile":
		missing = "include_missing"
	case "summary", "moments", "describe", "frequency", "wilson":
		missing = "available_cases"
	case "ols1":
		missing = "complete_pairs"
	case "holm", "bh":
		missing = "stop"
		sampling = "One row per ordinary hypothesis in the complete family."
	}
	limits := Map{"vectorRows": l.V, "designRows": l.X, "cells": l.Cells, "deadlineSeconds": l.Deadline, "rows": l.Rows}
	switch d.section {
	case "C0":
		limits["rows"] = min(l.Rows, 50000)
	case "C2", "C4", "C5", "C7":
		limits["groups"] = 20
	case "C3":
		limits["variables"] = 16
	case "C8", "C9":
		limits["designColumns"] = 32
	case "C10":
		limits["hypotheses"] = 1000
	case "M1":
		limits["evaluations"] = distributionLimit
	}
	switch d.key {
	case "profile":
		limits["groups"] = 10000
		limits["patterns"] = 1000
	case "chi_square", "frequency":
		limits["tableRows"] = 100
		limits["tableColumns"] = 100
	case "fisher":
		limits["rowsUsed"] = 100000
		limits["tableRows"] = 2
		limits["tableColumns"] = 2
	case "tukey", "games_howell":
		limits["groups"] = 10
	case "one", "wilson":
		limits["groups"] = 1
	case "welch", "student", "paired", "signed_rank", "mann_whitney", "yuen":
		limits["groups"] = 2
	}
	if d.key == "frequency" {
		limits["categories"] = 10000
	}
	if d.key == "describe" {
		limits["quantiles"] = 100
	}
	warnings := strings.Fields("SMALL_N BINARY64 EXPLORATORY MISSING_VALUES OBSERVED_ROWS_ONLY")
	switch d.section {
	case "C0":
		warnings = []string{"SMALL_N", "ROUNDED_TO_ZERO", "MISSING_VALUE"}
		if d.key == "ols1" {
			warnings = strings.Fields("SMALL_N MISSING_PAIR ROUNDED_TO_ZERO CONSTANT_RESPONSE_R2_UNDEFINED PERFECT_FIT INTERCEPT_EXTRAPOLATION NARROW_RANGE")
		}
	case "C3":
		if d.key == "pearson" || d.key == "spearman" {
			warnings = append(warnings, "ROUNDED_CORRELATION")
		}
		if d.key == "spearman" {
			warnings = append(warnings, "CHECK_MONOTONICITY_AND_TIES")
		} else {
			warnings = append(warnings, "CHECK_LINEARITY_AND_OUTLIERS")
		}
	case "C4", "C5", "C7":
		if slices.Contains([]string{"kruskal", "signed_rank", "mann_whitney"}, d.key) {
			warnings = append(warnings, "DISTRIBUTION_COMPARISON")
			if d.key == "kruskal" {
				warnings = append(warnings, "TIED_RANK_APPROXIMATION")
			}
		} else {
			warnings = append(warnings, "CHECK_INDEPENDENCE_NORMALITY_INFLUENCE", "REVIEW_UNIT_AND_SCALE")
		}
	case "C8", "C9":
		warnings = append(warnings, "SCALED_CONDITION", "RAW_SCALING", "BINARY_RESCALE", "ZERO_OR_UNRESOLVED_RESIDUAL_VARIANCE", "CONSTANT_RESPONSE_R2_UNDEFINED", "CHECK_RESIDUALS_ORDER_AND_INFLUENCE")
		if d.key == "hc3" {
			warnings = append(warnings, "HC3_ASYMPTOTIC_NOT_CLUSTER_ROBUST")
		}
	}
	if d.section == "C10" {
		warnings = append(warnings, "MARGINAL_ONLY")
		if d.key == "bh" {
			warnings = append(warnings, "LOG_ADJUSTED")
		}
	}
	if slices.Contains([]string{"describe", "covariance", "pearson", "one", "welch", "student", "yuen", "anova", "welch_anova", "linear", "hc3", "paired"}, d.key) {
		warnings = append(warnings, "WORKING_ORIGIN")
	}
	return Map{"question": g.question, "units": g.units, "eligibility": g.eligibility, "references": refs,
		"warnings": warnings, "designs": designs, "samplingUnit": sampling, "missingChoice": missing, "limits": limits}
}
