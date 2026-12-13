// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"fmt"
	"io"
	"math/big"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type filter struct {
	Column string   `json:"column"`
	Op     string   `json:"op"`
	Bounds []string `json:"bounds"`
	Unit   string   `json:"unit"`
}
type spec struct {
	Method  string   `json:"method"`
	X       string   `json:"x"`
	Y       string   `json:"y"`
	Where   []filter `json:"where"`
	Missing string   `json:"missing"`
}

func Execute(q Request, r io.Reader, detail io.Writer) Output {
	for _, c := range q.Schema.Columns {
		if !exactUnit(c.Unit) {
			return Output{Error: at("EXACT_SCHEMA", "Use a single declared unit. For mixed readings, convert in a general table. In products and powers, use deltaK for temperature changes.", c.ID, 0)}
		}
	}
	d, t, e := parseBounded(r, q.Schema, q.Limits)
	if e != nil {
		return Output{Error: e}
	}
	if q.Action == "validate" {
		return Output{Table: t}
	}
	var s spec
	if Decode(Canon(q.Recipe), &s) != nil || len(s.Where) > 4 {
		return Output{Error: Fail("RECIPE", "Check exact recipe and filter count.")}
	}
	out, f := d.fit(s, q, detail)
	return Output{Result: out, Error: f}
}

func (d *data) fit(s spec, q Request, detail io.Writer) (*Result, *Fault) {
	x, y := d.index(s.X), d.index(s.Y)
	line := s.Method == "ols1@1.0.0"
	choice := "available_cases"
	if line {
		choice = "complete_pairs"
	}
	if y < 0 || line && x < 0 || !line && (s.Method != "summary@1.0.0" || s.X != "") || s.Missing != "" && s.Missing != "stop" && s.Missing != choice {
		return nil, Fail("RECIPE", "Check column IDs, method and missing-data choice.")
	}
	if line && x == y {
		return nil, Fail("RECIPE", "Choose separate predictor and response columns.")
	}
	if !line {
		if d.cols[y].Unit == "K" {
			return nil, Fail("ABSOLUTE_TEMPERATURE", "An exact summary includes a sum. Use the general table summary for absolute temperature.")
		}
		x = y
	}
	var rules [][3]int64
	for _, w := range s.Where {
		i := d.index(w.Column)
		if i < 0 || d.cols[i].Unit != w.Unit {
			return nil, Fail("FILTER_UNIT", "Use the declared column unit.")
		}
		if w.Op != "between" || len(w.Bounds) != 2 {
			return nil, Fail("FILTER", "Specify an inclusive range.")
		}
		a, ok := decimal(w.Bounds[0])
		b, ok2 := decimal(w.Bounds[1])
		if !ok || !ok2 || a > b {
			return nil, Fail("FILTER", "Check ordered decimal bounds.")
		}
		rules = append(rules, [3]int64{int64(i), a, b})
	}
	var selected, used, outside, missing []int
	var sx, sy, sxx, sxy, syy big.Int
	var xmin, xmax, ymin, ymax int64
rows:
	for i, row := range d.rows {
		for _, w := range rules {
			v := row[w[0]]
			if v == absent || v < w[1] || v > w[2] {
				outside = append(outside, i+1)
				continue rows
			}
		}
		selected = append(selected, i+1)
		a, b := row[x], row[y]
		if a == absent || b == absent {
			missing = append(missing, i+1)
			continue
		}
		if len(used) == 0 {
			xmin = a
			xmax = a
			ymin = b
			ymax = b
		}
		xmin = min(xmin, a)
		xmax = max(xmax, a)
		ymin = min(ymin, b)
		ymax = max(ymax, b)
		used = append(used, i+1)
		u, v := big.NewInt(a), big.NewInt(b)
		var w big.Int
		sx.Add(&sx, u)
		sy.Add(&sy, v)
		sxx.Add(&sxx, w.Mul(u, u))
		sxy.Add(&sxy, w.Mul(u, v))
		syy.Add(&syy, w.Mul(v, v))
	}
	if len(missing) > 0 && s.Missing != choice {
		return nil, &Fault{Code: "MISSING_REQUIRED", Records: missing[:min(64, len(missing))], Message: "Review missing observations and explicitly select " + choice + " to continue."}
	}
	n := int64(len(used))
	if n == 0 || line && n < 3 {
		return nil, Fail("INSUFFICIENT", "Need at least three complete pairs for a line or one value for a summary.")
	}
	res := &Result{Counts: Counts{Total: len(d.rows), Selected: len(selected), Used: len(used)}, Hashes: map[string]string{"typed": d.typed, "selected": Digest(selected), "used": Digest(used), "recipe": Digest(q.Recipe)}, Exclusions: Map{"outside": outside, "missing": missing}}
	if len(missing) > 0 {
		if line {
			res.Warnings = append(res.Warnings, "MISSING_PAIR")
		} else {
			res.Warnings = append(res.Warnings, "MISSING_VALUE")
		}
	}
	if n < 10 {
		res.Warnings = append(res.Warnings, "SMALL_N")
	}
	if q.Action == "preview" {
		if line && xmin == xmax {
			return nil, Fail("CONSTANT_X", "The predictor must vary.")
		}
		return res, nil
	}
	uy := d.cols[y].Unit
	mx, my := ratio(&sx, n*million), ratio(&sy, n*million)
	est := Map{"n": n, "missing": len(missing), "unit": uy, "min": frac(scaled(ymin)), "max": frac(scaled(ymax)), "sum": frac(ratio(&sy, million)), "mean": frac(my)}
	res.Estimates = est
	if !line {
		res.Hashes["core"] = Digest(est)
		return res, nil
	}
	if xmin == xmax {
		return nil, Fail("CONSTANT_X", "The predictor must vary.")
	}
	center := func(a, b, c *big.Int) *big.Rat {
		return sub(ratio(c, million*million), ratio(new(big.Int).Mul(a, b), n*million*million))
	}
	xx, xy, yy := center(&sx, &sx, &sxx), center(&sx, &sy, &sxy), center(&sy, &sy, &syy)
	slope := div(xy, xx)
	intercept := sub(my, mul(slope, mx))
	sse := sub(yy, mul(slope, xy))
	var r2 any
	if yy.Sign() != 0 {
		r2 = frac(sub(big.NewRat(1, 1), div(sse, yy)))
	} else {
		res.Warnings = append(res.Warnings, "CONSTANT_RESPONSE_R2_UNDEFINED")
	}
	if sse.Sign() == 0 {
		res.Warnings = append(res.Warnings, "PERFECT_FIT")
	}
	if xmin > 0 || xmax < 0 {
		res.Warnings = append(res.Warnings, "INTERCEPT_EXTRAPOLATION")
	}
	if xmax-xmin <= 10 {
		res.Warnings = append(res.Warnings, "NARROW_RANGE")
	}
	ux := d.cols[x].Unit
	if uy == "K" {
		delete(est, "sum")
	}
	est["slope"] = value(slope, slopeUnit(uy, ux), res)
	est["intercept"] = value(intercept, uy, res)
	est["sse"] = frac(sse)
	est["r2"] = r2
	est["xUnit"] = ux
	est["xRange"] = []string{frac(scaled(xmin)), frac(scaled(xmax))}
	est["meanX"] = frac(mx)
	est["sxx"] = frac(xx)
	est["sxy"] = frac(xy)
	est["syy"] = frac(yy)
	res.Hashes["core"] = Digest(Map{"n": n, "intercept": frac(intercept), "slope": frac(slope), "sse": frac(sse), "r2": r2})
	for _, i := range used {
		a, b := scaled(d.rows[i-1][x]), scaled(d.rows[i-1][y])
		dx := sub(a, mx)
		leverage := new(big.Rat).Add(big.NewRat(1, n), div(mul(dx, dx), xx))
		fitted := new(big.Rat).Add(intercept, mul(slope, a))
		point := Map{"record": i, "x": frac(a), "y": frac(b), "residual": frac(sub(b, fitted)), "fitted": frac(fitted), "leverage": frac(leverage), "influential": leverage.Cmp(big.NewRat(4, n)) > 0}
		if len(res.Diagnostics) < 40 {
			res.Diagnostics = append(res.Diagnostics, point)
		}
		if _, e := detail.Write(append(Canon(point), '\n')); e != nil {
			return nil, Fail("DETAIL_WRITE", "Diagnostics could not be saved.")
		}
	}
	return res, nil
}
func ratio(x *big.Int, n int64) *big.Rat { return new(big.Rat).SetFrac(x, big.NewInt(n)) }
func scaled(x int64) *big.Rat            { return big.NewRat(x, million) }
func sub(a, b *big.Rat) *big.Rat         { return new(big.Rat).Sub(a, b) }
func mul(a, b *big.Rat) *big.Rat         { return new(big.Rat).Mul(a, b) }
func div(a, b *big.Rat) *big.Rat         { return new(big.Rat).Quo(a, b) }
func frac(a *big.Rat) string             { return a.Num().String() + "/" + a.Denom().String() }
func slopeUnit(y, x string) string {
	if y == "K" {
		y = "deltaK"
	}
	if x == "K" {
		x = "deltaK"
	}
	if y == x {
		return "1"
	}
	if x == "1" {
		return y
	}
	if strings.ContainsAny(x, "*/") {
		x = "(" + x + ")"
	}
	return y + "/" + x
}
func value(a *big.Rat, u string, res *Result) Map {
	// Compare twice the remainder with the denominator. Ties go to the even integer.
	var wr, rem big.Int
	wr.Mul(a.Num(), big.NewInt(million))
	wr.Abs(&wr)
	wr.QuoRem(&wr, a.Denom(), &rem)
	c := rem.Lsh(&rem, 1).Cmp(a.Denom())
	if c > 0 || c == 0 && wr.Bit(0) == 1 {
		wr.Add(&wr, big.NewInt(1))
	}
	ds := fmt.Sprintf("%07d", &wr)
	ds = ds[:len(ds)-6] + "." + ds[len(ds)-6:]
	if wr.Sign() == 0 && a.Sign() != 0 {
		res.Warnings = append(res.Warnings, "ROUNDED_TO_ZERO")
	}
	if a.Sign() < 0 && wr.Sign() > 0 {
		ds = "-" + ds
	}
	return Map{"value": frac(a), "unit": u, "display": ds}
}
