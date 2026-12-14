// SPDX-License-Identifier: Apache-2.0
package api

import (
	"context"
	"io"
	"math"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func summaryRun(text string) *Run {
	return &Run{
		Detail: Object{SHA: Sum([]byte(text)), Bytes: int64(len(text))},
		Result: Result{
			Counts:    Counts{Total: 4, Selected: 4, Used: 3},
			Estimates: Map{"rank": 2.0, "residualDf": 1.0, "coefficients": make([]any, 2), "influences": 1.0},
		},
		Recipe: Map{"method": "hc3@1.0.4"},
	}
}

const threeCases = `{"record":1,"influential":false,"residual":0,"leverage":0.5,"cook":null}
{"record":3,"influential":true,"residual":-7,"leverage":0.9,"cook":4}
{"record":4,"influential":false,"residual":7,"leverage":0.9,"cook":1}
`

func TestOverviewChecksEveryRecord(t *testing.T) {
	r := summaryRun(threeCases)
	read := func(text string, r *Run, mask byte) (*diagnosticSummary, bool) {
		return scanDiagnostics(t.Context(), strings.NewReader(text), r, []byte{mask}, false)
	}
	data, valid := read(threeCases, r, 13)
	if !valid || data.PeakResidual.Value != float64(-7) || data.PeakResidual.Position != 2 ||
		data.PeakResidual.Record != 3 || data.PeakResidual.Ties != 2 || data.PeakLeverage.Ties != 2 ||
		data.CookRows != 2 || data.PeakCook.Record != 3 || data.Blocks[1].FirstFlag.Record != 3 {
		t.Fatal("Failed to identify the first signed maximum or the missing distance")
	}
	bad := func(text string, r *Run, mask byte) {
		t.Helper()
		if result, ok := read(text, r, mask); ok || result != nil {
			t.Fatal("Returned a partial or inconsistent overview")
		}
	}
	for _, m := range []byte{0, 5, 7, 11, 15, 29, 129} {
		bad(threeCases, r, m)
	}
	// A valid final record with a different value must fail even if
	// order, byte count, ties and the flag count are otherwise unchanged.
	bad(strings.Replace(threeCases, `"cook":1`, `"cook":0`, 1), r, 13)
	bad(threeCases+" ", r, 13)
	modified := *r
	modified.Detail.Bytes++
	bad(threeCases, &modified, 13)
	for _, edit := range [][2]string{
		{`"record":3`, `"record":2`}, {`"record":3`, `"record":1`},
		{`"record":3`, `"record":3.5`}, {`"record":4`, `"record":5`},
		{`"record":4`, `"record":null`}, {`"record":4`, `"record":4,"record":4`},
		{`"residual":0`, `"residual":"0/1"`}, {`"residual":7`, `"residual":1e9999`},
		{`"residual":7`, `"residual":null`}, {`"cook":1`, `"cook":-1`},
		{`,"cook":1`, ""}, {`"leverage":0.9`, `"leverage":-1`},
		{`"influential":true`, `"influential":false`}, {`"influential":false`, `"influential":1`},
		{`"record":1`, strings.Repeat(" ", 4096) + `"record":1`},
	} {
		text := strings.Replace(threeCases, edit[0], edit[1], 1)
		if text == threeCases {
			t.Fatal("Missing test field")
		}
		bad(text, summaryRun(text), 13)
	}
	for _, text := range []string{"", threeCases + threeCases, threeCases[:strings.LastIndex(threeCases, "{")], threeCases + "{"} {
		bad(text, summaryRun(text), 13)
	}
	ctx, cancel := context.WithCancel(t.Context())
	input := io.MultiReader(strings.NewReader(threeCases[:77]), cancelRead{cancel, strings.NewReader(threeCases[77:])})
	if result, ok := scanDiagnostics(ctx, input, r, []byte{13}, false); ok || result != nil || ctx.Err() == nil {
		t.Fatal("Interrupted response escaped")
	}
}

type cancelRead struct {
	cancel context.CancelFunc
	rest   io.Reader
}

func (r cancelRead) Read(p []byte) (int, error) {
	r.cancel()
	return r.rest.Read(p)
}

func TestOverviewRationalOrder(t *testing.T) {
	// Second residual differs by less than half of a binary64 ulp.
	const text = `{"record":1,"influential":false,"residual":"1/1","leverage":"1/2"}
{"record":3,"influential":false,"residual":"9007199254740993/9007199254740992","leverage":"1/1"}
{"record":4,"influential":false,"residual":"-1/1","leverage":"1/2"}
`
	r := summaryRun(text)
	r.Recipe["method"] = "ols1@1.0.0"
	x, ok := scanDiagnostics(t.Context(), strings.NewReader(text), r, []byte{13}, true)
	if !ok || x.PeakResidual.Record != 3 || x.PeakResidual.Ties != 1 || x.PeakCook != nil {
		t.Fatal("Lost rational order")
	}
	for _, bad := range []any{nil, 1.0, "2/2", "-0/1", "01/2", "0/0", "1/-1", "1/0", "1e1/1", "1/1.0", "1.5", strings.Repeat("1", 161) + "/1"} {
		if _, ok := diagnosticValue(bad, true); ok {
			t.Fatal("Unexpected exact value")
		}
	}
	for _, bad := range []any{math.Inf(1), math.NaN(), true, "0/1", nil} {
		if _, ok := diagnosticValue(bad, false); ok {
			t.Fatal("Unexpected numerical value")
		}
	}
}
