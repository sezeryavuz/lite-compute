// SPDX-License-Identifier: Apache-2.0
package api

import (
	"math"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Recompute the stream digest after each edit. A consistent digest and even
// the right total flag count cannot establish that the right rows are marked.
func checkReviewFlags(t *testing.T, rows []Map, exact bool, estimates Map, want bool) {
	t.Helper()
	var stream strings.Builder
	for i, row := range rows {
		row["record"] = i + 1
		stream.Write(Canon(row))
		stream.WriteByte('\n')
	}
	text := stream.String()
	r := summaryRun(text)
	n := len(rows)
	r.Result.Counts = Counts{Total: n, Selected: n, Used: n}
	r.Result.Estimates = estimates
	if exact {
		r.Recipe["method"] = "ols1@1.0.0"
	}
	s, ok := scanDiagnostics(t.Context(), strings.NewReader(text), r, []byte{byte(1<<n - 1)}, exact)
	if ok != want || (s != nil) != want {
		t.Errorf("Accepted = %v, want %v", ok, want)
	}
}

func TestExactReviewFlags(t *testing.T) {
	// Predictor values 0,0,0,1,2,3 have mean 1 and Sxx 8.
	// The final leverage is exactly 4/n. Only values above it merit a flag.
	for _, tc := range []struct {
		hat           string
		flagged, want bool
	}{
		{"2/3", false, true}, {"2/3", true, false},
		{"666666666666666667/1000000000000000000", true, true},
		{"666666666666666667/1000000000000000000", false, false},
		{"1/7", false, false}, {"7/6", true, false},
	} {
		t.Run(tc.hat, func(t *testing.T) {
			var rows []Map
			for _, h := range []string{"7/24", "7/24", "7/24", "1/6", "7/24", tc.hat} {
				rows = append(rows, Map{"influential": false, "residual": "0/1", "leverage": h})
			}
			rows[5]["influential"] = tc.flagged
			checkReviewFlags(t, rows, true, nil, tc.want)
		})
	}
}

func TestNumericalReviewFlags(t *testing.T) {
	// Eight observations, three terms including the intercept. Independently
	// test each strict inequality and a missing Cook's distance.
	rows := make([]Map, 8)
	for i := range rows {
		rows[i] = Map{"residual": 0, "leverage": 0.25, "cook": 0.5, "influential": false}
	}
	rows[0]["leverage"] = 0.75
	rows[1]["leverage"] = math.Nextafter(0.75, 1)
	rows[1]["cook"] = nil
	rows[1]["influential"] = true
	rows[2]["cook"] = math.Nextafter(0.5, 1)
	rows[2]["influential"] = true
	estimates := Map{"rank": 3.0, "residualDf": 5.0, "influences": 2.0, "coefficients": make([]any, 3)}
	checkReviewFlags(t, rows, false, estimates, true)
	for _, pos := range []int{1, 2} {
		rows[pos]["influential"], rows[0]["influential"] = false, true
		checkReviewFlags(t, rows, false, estimates, false)
		rows[pos]["influential"], rows[0]["influential"] = true, false
	}
	rows[2]["leverage"] = 0.8
	checkReviewFlags(t, rows, false, estimates, true)
	estimates["residualDf"] = 4.0
	checkReviewFlags(t, rows, false, estimates, false)
	estimates["residualDf"] = 5.0
	estimates["coefficients"] = make([]any, 2)
	checkReviewFlags(t, rows, false, estimates, false)
	estimates["coefficients"] = make([]any, 3)
	for _, rank := range []any{nil, "3", 1.0, 2.25, 4.0, 8.0} {
		estimates["rank"] = rank
		checkReviewFlags(t, rows, false, estimates, false)
	}
}
