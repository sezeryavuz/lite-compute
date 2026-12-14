// SPDX-License-Identifier: Apache-2.0
package api

import (
	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/internal/runner"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
)

type descriptor struct{ key, section, title, parameters, design, work, assumptions string }

var catalogue = []descriptor{
	{"summary", "C0", "Exact summary", "y", "descriptive", "S", "Decimal millionths, additive measures only."},
	{"ols1", "C0", "Exact straight line", "x y", "descriptive", "S", "Three complete pairs, varying predictor and equal weights."},
	{"profile", "C1", "Missing patterns and duplicate units", "columns", "descriptive", "S", "Choose a stable unit key. Missing and blank keys count as unidentified."},
	{"frequency", "C1", "Frequencies and cross-tabulation", "response", "descriptive", "S/K", "Check eligible and unknown denominators."},
	{"wilson", "C1", "Wilson proportion interval", "response event", "independent", "S/K", "Binary event on independent trials."},
	{"moments", "C2", "Grouped moments", "response", "descriptive", "S", "Sample variance uses n minus one unless explicitly changed."},
	{"describe", "C2", "Quantiles, median and spread", "response", "descriptive", "V", "Linear quantiles, raw MAD and 1.5 IQR fences. No automatic deletion."},
	{"covariance", "C3", "Sample covariance", "columns", "descriptive", "V", "Common complete rows and divisor n minus one."},
	{"pearson", "C3", "Pearson correlation", "columns", "descriptive", "V", "Inspect linearity and outliers. Fisher intervals require independent bivariate normal pairs."},
	{"spearman", "C3", "Spearman rank correlation", "columns", "descriptive", "V", "Average ranks for ties. Monotone association, estimate only."},
	{"one", "C4", "One-sample t", "response null nullUnit", "independent", "V", "State the comparison value in the declared unit. Check normality."},
	{"welch", "C4", "Welch difference of means", "response group contrast", "independent", "V", "Two independent arms. Inspect skew and influence. Unequal variances allowed."},
	{"student", "C4", "Pooled Student t", "response group contrast commonVariance", "independent", "V", "Justify equal variances independently of the observed p-value."},
	{"paired", "C4", "Paired t", "response group contrast", "paired", "V", "Two specified visits per unit. Check normality of differences."},
	{"yuen", "C5", "Yuen trimmed means", "response group contrast", "independent", "V", "At least ten per arm. The effect compares 20% trimmed means."},
	{"mann_whitney", "C5", "Mann–Whitney U", "response group contrast", "independent", "V", "Distributional comparison. Small tied samples give estimates only."},
	{"signed_rank", "C5", "Wilcoxon signed rank", "response group contrast symmetry precision", "paired", "V", "Confirm symmetric differences and review rounding precision."},
	{"kruskal", "C5", "Kruskal–Wallis", "response group", "independent", "V/K", "At least three groups with five units each. Compare shapes and check for many tied ranks."},
	{"chi_square", "C6", "Pearson chi-square", "response group", "independent", "S/K", "Mutually exclusive cells. Expected counts must reach five."},
	{"fisher", "C6", "Fisher exact test", "response group event contrast fixedMargins", "independent", "S/K", "Fixed margins and 2 by 2 table. Conditional odds ratio, probability ordering."},
	{"welch_anova", "C7", "Welch one-way ANOVA", "response group", "independent", "V/K", "Check independence, within-group spread and residual normality."},
	{"anova", "C7", "Classical one-way ANOVA", "response group commonVariance", "independent", "V/K", "Requires justified common variance and independent normal errors."},
	{"tukey", "C7", "Tukey HSD and Kramer", "response group commonVariance", "independent", "V/K", "All pairs with equal variance."},
	{"games_howell", "C7", "Games–Howell", "response group", "independent", "V/K", "At least six per group for simultaneous comparisons."},
	{"linear", "C8", "Multiple linear regression", "response predictors", "independent", "X", "Intercept, full rank, independent normal errors, common variance and a suitable mean model."},
	{"hc3", "C9", "Linear regression with HC3", "response predictors", "independent", "X", "Asymptotic normal intervals. Check leverage. No protection against clustered errors."},
	{"holm", "C10", "Holm family-wise adjustment", "columns hypotheses family", "descriptive", "K", "Predeclare all ordinary hypotheses and supply one unadjusted p per row."},
	{"bh", "C10", "Benjamini–Hochberg FDR", "columns hypotheses family dependence", "descriptive", "K", "Confirm independence or positive dependence. No simultaneous procedures."},
	{"dot", "M0", "Dot product", "x y", "descriptive", "V", "Vectors must share the same ordered observations."},
	{"norm", "M0", "Euclidean norm", "x", "descriptive", "V", "A single vector in one declared unit."},
	{"distribution", "M1", "Distribution probabilities and cutoffs", "response distribution operation parameters", "descriptive", "V", "Normal, Student t, chi-square, F, binomial or Poisson. Review support and tails."},
}

func methodPatch(key string) int {
	switch key {
	case "distribution":
		return 5
	case "pearson", "linear", "hc3":
		return 4
	case "anova", "welch_anova", "one":
		return 3
	case "describe", "covariance", "paired", "welch", "student", "yuen":
		return 2
	case "bh", "profile", "dot", "mann_whitney", "signed_rank", "kruskal", "spearman", "fisher":
		return 1
	default:
		return 0
	}
}

func implementation(key string) string {
	return key + "@1.0." + strconv.Itoa(methodPatch(key))
}

func withheld(key string) bool {
	return key == "tukey" || key == "games_howell"
}

// Eligible checks the operator's startup selection independently of whether
// an analysis is appropriate for any particular dataset.
func Eligible(e runner.Engine, id string) bool {
	for _, d := range catalogue {
		if implementation(d.key) == id {
			return !withheld(d.key) && (d.section == "C0" || e.Statistics())
		}
	}
	return false
}

func (s *Service) available(key string) string {
	if withheld(key) {
		return "Independent numerical comparison unresolved"
	}
	if slices.Contains(s.disabled, implementation(key)) {
		return "Disabled by operator"
	}
	if key != "ols1" && key != "summary" {
		if !s.engine.Statistics() {
			return "Statistics disabled by operator"
		}
		for _, path := range []string{"python/bin/python3", "workers/main.py", "runtime.lock.json"} {
			if _, e := os.Stat(filepath.Join(s.engine.Runtime, path)); e != nil {
				return "Bundled runtime unavailable"
			}
		}
	}
	return ""
}
func (s *Service) methods(c *call) answer {
	methods := make([]Map, 0, len(catalogue))
	query := c.r.URL.Query()
	if len(query["q"]) > 1 || len(query["version"]) > 1 || len(query.Get("q")) > 512 {
		return invalid()
	}
	q := strings.ToLower(strings.TrimSpace(query.Get("q")))
	var v Version
	vid := query.Get("version")
	if vid != "" && (!c.p.has("data:read") || !s.get(c, vid, "version", &v)) {
		return hidden()
	}
	var policy *Fault
	if vid != "" {
		policy = v.CheckLimits(s.store.Limits)
	}
	for _, d := range catalogue {
		id := implementation(d.key)
		exact := d.section == "C0"
		reason := s.available(d.key)
		if reason == "" && policy != nil {
			reason = policy.Message
		}
		if reason == "" && vid != "" {
			reason = compatibility(d, v.Table.Schema)
		}
		params := strings.Fields(d.parameters)
		if d.design != "descriptive" {
			params = append(params, "design")
		}
		precision := "binary64"
		if exact {
			precision = "millionths and rational"
		} else if d.key == "profile" || d.key == "frequency" {
			precision = "counts"
		}
		m := Map{"id": id, "schema": "/api/v1/openapi.json#/components/schemas/Recipe_" + d.key, "name": d.title, "category": d.section, "required": params, "design": d.design,
			"cost": d.work, "precision": precision, "assumptions": d.assumptions, "blocked": reason, "available": reason == "",
			"missingDefault": "stop", "status": "development", "version": vid}
		retired := make([]string, methodPatch(d.key))
		for patch := range retired {
			retired[patch] = d.key + "@1.0." + strconv.Itoa(patch)
		}
		m["retired"] = retired
		m["resultSchema"] = "/api/v1/openapi.json#/components/schemas/Result"
		for field, value := range d.guidance(s.store.Limits) {
			m[field] = value
		}
		if withheld(d.key) {
			m["status"] = "withheld"
		}
		if exact {
			m["implementation"] = id
		} else if versions, ok := s.env["implementations"].(Map); ok {
			m["implementation"] = versions["analysis"]
		}
		if c.id() == id {
			return ok(m)
		}
		g := methodGuide[d.key]
		index := strings.Join([]string{d.title, id, d.section, d.design, d.assumptions, g.question, g.units, g.eligibility}, " ")
		if q == "" || strings.Contains(strings.ToLower(index), q) {
			methods = append(methods, m)
		}
	}
	if c.id() != "" {
		return hidden()
	}
	off, limit, yes := c.page()
	if !yes {
		return invalid()
	}
	off = min(len(methods), off)
	return ok(Map{"items": methods[off:min(len(methods), off+limit)]})
}
func (s *Service) installed(recipe Map, format string) bool {
	if s.engine.CheckReader(format) != nil {
		return false
	}
	for _, d := range catalogue {
		if recipe["method"] == implementation(d.key) {
			return (d.section == "C0") == (format == "csv@1.0.0") && s.available(d.key) == ""
		}
	}
	return false
}

// MethodInventory identifies every implemented method version, including
// versions withheld from selection pending reference review.
func MethodInventory() []string {
	var ids []string
	for _, d := range catalogue {
		ids = append(ids, implementation(d.key))
	}
	return ids
}
