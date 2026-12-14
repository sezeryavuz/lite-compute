// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"bytes"
	"io"
	"math/big"
	"os"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func motion(t *testing.T) (Request, string, Map) {
	t.Helper()
	read := func(f string) []byte {
		b, e := os.ReadFile("../../" + f)
		if e != nil {
			t.Fatal(e)
		}
		return b
	}
	q := Request{Action: "run", Schema: Schema{Format: "csv@1.0.0", Columns: []Column{
		{ID: "c1", Name: "time", Type: "decimal", Unit: "s"}, {ID: "c2", Name: "distance", Type: "decimal", Unit: "m"},
	}}}
	var m Map
	if Decode(read("testdata/motion.json"), &q.Recipe) != nil || Decode(read("testdata/vectors.json"), &m) != nil {
		t.Fatal("fixtures")
	}
	return q, string(read("web/examples/motion.csv")), m
}
func TestExact(t *testing.T) {
	q, raw, m := motion(t)
	for i := 0; i <= 1; i++ {
		if i == 1 {
			raw = strings.Replace(raw, "4,8", "4,9", 1)
		}
		out := Execute(q, strings.NewReader(raw), io.Discard)
		if out.Error != nil {
			t.Fatal(out.Error)
		}
		r := out.Result
		if r.Counts != (Counts{Total: 7, Selected: 6, Used: 5}) {
			t.Fatal(r.Counts)
		}
		r.Hashes["raw"] = Sum([]byte(raw))
		for k, v := range r.Hashes {
			want := m[k]
			if vs, ok := want.([]any); ok {
				want = vs[i]
			}
			if want != v {
				t.Errorf("%s: %s", k, v)
			}
		}
		for j, row := range r.Diagnostics {
			if got := row["residual"]; got != m["residuals"].([]any)[i].([]any)[j] {
				t.Error(got)
			}
		}
		for k, vals := range map[string][]string{"sum": {"20/1", "21/1"}, "mean": {"4/1", "21/5"}, "sxx": {"10/1", "10/1"}, "sxy": {"20/1", "22/1"}, "syy": {"40/1", "244/5"}} {
			if r.Estimates[k] != vals[i] {
				t.Error(k, r.Estimates[k])
			}
		}
	}
}
func TestControls(t *testing.T) {
	q, raw, _ := motion(t)
	eval := func(s string) Output { return Execute(q, strings.NewReader(s), io.Discard) }
	check := func(s, code string) {
		t.Helper()
		o := eval(s)
		if o.Error == nil || o.Error.Code != code || o.Result != nil {
			t.Fatalf("want %s, got %+v", code, o)
		}
	}
	check(strings.Replace(raw, "4,8", "4,9.0000001", 1), "INVALID_DECIMAL")
	check("time,distance\n1,2\n1,3\n1,4", "CONSTANT_X")
	c := eval("time,distance\n1,7\n2,7\n3,7").Result.Estimates
	if c["r2"] != nil || c["slope"].(Map)["value"] != "0/1" || c["intercept"].(Map)["value"] != "7/1" {
		t.Fatal(c)
	}
	delete(q.Recipe, "missing")
	check(raw, "MISSING_REQUIRED")
	q.Recipe["where"].([]any)[0].(Map)["unit"] = "ms"
	check(raw, "FILTER_UNIT")
	q.Action = "validate"
	for _, s := range []string{"12.0000001", "1e6", "1,5", "1000000000", " 1", "-.1", "NaN"} {
		if eval("time,distance\n1,"+s).Error == nil {
			t.Error(s)
		}
	}
	for _, s := range []string{raw + "\n", "\ufeff" + raw, raw + "3,\"ab\ncd\"\n", raw + "1,2,3", raw + "\xff"} {
		if eval(s).Error == nil {
			t.Error("malformed input accepted")
		}
	}
	base := raw + strings.Repeat("12,12\n", 10000)
	if eval(base).Table.Typed == eval(base+"12,13").Table.Typed {
		t.Error("short hash")
	}
	for _, a := range []struct {
		n    int64
		want string
	}{{1, "0.000000"}, {-3, "-0.000002"}, {5, "0.000002"}} {
		if got := value(big.NewRat(a.n, 2000000), "m", &Result{})["display"]; got != a.want {
			t.Error(got)
		}
	}
}
func FuzzParser(f *testing.F) {
	f.Add([]byte("t\n1.0\n"))
	f.Fuzz(func(t *testing.T, b []byte) {
		if len(b) > 10000 {
			return
		}
		parse(bytes.NewReader(b), Schema{Format: "csv@1.0.0", Columns: []Column{{ID: "c1", Name: "t", Type: "decimal", Unit: "s"}}})
	})
}

func TestHeaderFaultLocation(t *testing.T) {
	q, _, _ := motion(t)
	for _, header := range []string{"", "wrong,distance", "time", "time,distance,extra", "\"time,distance"} {
		_, _, failure := parse(strings.NewReader(header+"\n0,0\n"), q.Schema)
		if failure == nil || len(failure.Records) != 0 {
			t.Error("header is not a data record", header)
		}
	}
	for i, raw := range []string{"time,distance\nbad,2\n", "time,distance\n0,0\n2,broken\n"} {
		_, _, failure := parse(strings.NewReader(raw), q.Schema)
		if failure == nil || len(failure.Records) != 1 || failure.Records[0] != i+1 {
			t.Error("data location")
		}
	}
}

func TestExactQuantityLabels(t *testing.T) {
	for _, tc := range []struct{ x, y, want string }{
		{"m/s", "kg", "kg/(m/s)"},
		{"kg*m", "mg/L", "mg/L/(kg*m)"},
		{"m", "m", "1"},
		{"s", "K", "deltaK/s"},
		{"K", "m", "m/deltaK"},
		{"K", "K", "1"},
		{"1", "mg/L", "mg/L"},
		{"m", "1", "1/m"},
		{"s^2", "m", "m/s^2"},
	} {
		t.Run(tc.want, func(t *testing.T) {
			q, raw, _ := motion(t)
			q.Schema.Columns[0].Unit, q.Schema.Columns[1].Unit = tc.x, tc.y
			q.Recipe["where"].([]any)[0].(Map)["unit"] = tc.x
			out := Execute(q, strings.NewReader(raw), io.Discard)
			if out.Error != nil {
				t.Fatal(out.Error)
			}
			est := out.Result.Estimates
			slope := est["slope"].(Map)
			if slope["unit"] != tc.want || slope["value"] != "2/1" || est["intercept"].(Map)["unit"] != tc.y {
				t.Errorf("units %s by %s: got %v", tc.y, tc.x, slope)
			}
			if tc.y == "K" && est["sum"] != nil {
				t.Error("sum of absolute values")
			}
		})
	}
}
func TestExactQuantityRefusals(t *testing.T) {
	for _, symbol := range []string{"mixed", "mixed/s", "K^2", "1/K", "s//m", "m*", "m^", "m^0", "m^-0", "m^123", "s^^3"} {
		q, raw, _ := motion(t)
		q.Schema.Columns[1].Unit = symbol
		if out := Execute(q, strings.NewReader(raw), io.Discard); out.Error == nil {
			t.Errorf("%q accepted", symbol)
		}
		if _, _, fault := parse(strings.NewReader(raw), q.Schema); fault != nil {
			t.Errorf("prior label %q must remain readable: %v", symbol, fault)
		}
	}
	q, raw, _ := motion(t)
	q.Schema.Columns[1].Unit = "K"
	q.Recipe = Map{"method": "summary@1.0.0", "y": "c2", "missing": "available_cases"}
	if out := Execute(q, strings.NewReader(raw), io.Discard); out.Error == nil || out.Error.Code != "ABSOLUTE_TEMPERATURE" {
		t.Error("absolute temperature sum accepted")
	}
}
