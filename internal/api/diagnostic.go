// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bufio"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"io"
	"math"
	"math/big"
	"os"
	"regexp"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Read only saved, integrity-checked diagnostics of a regression. The
// original precision determines ordering. In particular, two rationals
// which round to the same binary64 number are not necessarily tied.
type diagnosticNumber struct {
	binary float64
	exact  *big.Rat
}

var diagnosticRatio = regexp.MustCompile(`^-?(0|[1-9][0-9]{0,159})/[1-9][0-9]{0,159}$`)

func diagnosticValue(value any, exact bool) (diagnosticNumber, bool) {
	if !exact {
		f, ok := value.(float64)
		return diagnosticNumber{binary: f}, ok && !math.IsNaN(f) && !math.IsInf(f, 0)
	}
	s, ok := value.(string)
	if !ok || !diagnosticRatio.MatchString(s) {
		return diagnosticNumber{}, false
	}
	r, ok := new(big.Rat).SetString(s)
	return diagnosticNumber{exact: r}, ok && r.String() == s
}

type diagnosticMark struct {
	Record   int `json:"record"`
	Position int `json:"position"`
	Value    any `json:"value"`
	Ties     int `json:"ties"`
	rank     diagnosticNumber
}

func (m *diagnosticMark) consider(at, id int, raw any, v diagnosticNumber, low bool) {
	if m.Position > 0 {
		var cmp int
		if v.exact != nil {
			cmp = v.exact.Cmp(m.rank.exact)
		} else if v.binary > m.rank.binary {
			cmp = 1
		} else if v.binary < m.rank.binary {
			cmp = -1
		}
		if cmp == 0 {
			m.Ties++
			return
		}
		if (cmp < 0) != low {
			return
		}
	}
	*m = diagnosticMark{Record: id, Position: at, Value: raw, Ties: 1, rank: v}
}

type diagnosticBlock struct {
	First     int            `json:"first"`
	Last      int            `json:"last"`
	Minimum   diagnosticMark `json:"minimum"`
	Maximum   diagnosticMark `json:"maximum"`
	Flagged   int            `json:"flagged"`
	FirstFlag *flagPosition  `json:"firstFlag"`
}
type flagPosition struct {
	Record   int `json:"record"`
	Position int `json:"position"`
}
type diagnosticSummary struct {
	Run          string            `json:"run"`
	Version      string            `json:"version"`
	Method       string            `json:"method"`
	SHA          string            `json:"sha256"`
	Count        int               `json:"count"`
	Flagged      int               `json:"flagged"`
	CookRows     int               `json:"cookRows"`
	PeakResidual diagnosticMark    `json:"peakResidual"`
	PeakLeverage diagnosticMark    `json:"peakLeverage"`
	PeakCook     *diagnosticMark   `json:"peakCook"`
	Blocks       []diagnosticBlock `json:"blocks"`
}

func (s *diagnosticSummary) add(pos, id int, row Map, exact bool) bool {
	flagged, ok := row["influential"].(bool)
	residual, rOK := diagnosticValue(row["residual"], exact)
	leverage, lOK := diagnosticValue(row["leverage"], exact)
	if !ok || !rOK || !lOK || leverage.binary < 0 || (exact && leverage.exact.Sign() < 0) {
		return false
	}
	// Exact lines have no Cook field. Numerical fits preserve a null
	// when the distance is undefined, for example at exact fit.
	c, present := row["cook"]
	if (exact && present) || (!exact && !present) {
		return false
	}
	if c != nil {
		cook, ok := diagnosticValue(c, false)
		if !ok || cook.binary < 0 {
			return false
		}
		if s.PeakCook == nil {
			s.PeakCook = new(diagnosticMark)
		}
		s.PeakCook.consider(pos, id, c, cook, false)
		s.CookRows++
	}
	k := len(s.Blocks)
	block := &s.Blocks[(pos*k-1)/s.Count]
	block.Minimum.consider(pos, id, row["residual"], residual, true)
	block.Maximum.consider(pos, id, row["residual"], residual, false)
	if flagged {
		s.Flagged++
		block.Flagged++
		if block.FirstFlag == nil {
			block.FirstFlag = &flagPosition{Record: id, Position: pos}
		}
	}
	// Select by magnitude but keep the signed residual in the response.
	absolute := diagnosticNumber{binary: math.Abs(residual.binary)}
	if exact {
		absolute.exact = new(big.Rat).Abs(residual.exact)
	}
	s.PeakResidual.consider(pos, id, row["residual"], absolute, false)
	s.PeakLeverage.consider(pos, id, row["leverage"], leverage, false)
	return true
}

// Keep at most 24 blocks in memory. Each interval starts immediately
// after floor(i*n/k) and includes the row at floor((i+1)*n/k).
func scanDiagnostics(ctx context.Context, in io.Reader, r *Run, used []byte, exact bool) (*diagnosticSummary, bool) {
	counts := r.Result.Counts
	n := counts.Used
	if n < 3 || n > counts.Total || !canonicalMask(used, counts.Total) || population(used) != n {
		return nil, false
	}
	method, _ := r.Recipe["method"].(string)
	s := &diagnosticSummary{Run: r.ID, Version: r.Version, Method: method, SHA: r.Detail.SHA, Count: n}
	k := min(24, n)
	s.Blocks = make([]diagnosticBlock, k)
	for i := range k {
		s.Blocks[i] = diagnosticBlock{First: i*n/k + 1, Last: (i + 1) * n / k}
	}
	hash := sha256.New()
	reader := io.LimitedReader{R: in, N: r.Detail.Bytes + 1}
	scanner := bufio.NewScanner(io.TeeReader(&reader, hash))
	scanner.Buffer(nil, 4096)
	pos, previous := 0, 0
	for scanner.Scan() {
		pos++
		if ctx.Err() != nil || pos > n {
			return nil, false
		}
		var row Map
		if Decode(scanner.Bytes(), &row) != nil {
			return nil, false
		}
		rec, ok := row["record"].(float64)
		if !ok || rec <= float64(previous) || rec > float64(counts.Total) || rec != math.Trunc(rec) {
			return nil, false
		}
		id := int(rec)
		if used[(id-1)/8]&(1<<((id-1)%8)) == 0 || !s.add(pos, id, row, exact) {
			return nil, false
		}
		previous = id
	}
	if pos != n || ctx.Err() != nil || scanner.Err() != nil || reader.N != 1 || hex.EncodeToString(hash.Sum(nil)) != s.SHA {
		return nil, false
	}
	if !exact && r.Result.Estimates["influences"] != float64(s.Flagged) {
		return nil, false
	}
	return s, true
}

func (s *Service) diagnosticOverview(c *call) answer {
	var r Run
	if !c.p.has("run:read") || !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	if c.r.URL.RawQuery != "" {
		return invalid()
	}
	method, _ := r.Recipe["method"].(string)
	kind, _, _ := strings.Cut(method, "@")
	exact := kind == "ols1"
	if !exact && kind != "linear" && kind != "hc3" {
		return fail(422, "UNAVAILABLE", "A diagnostic overview requires a saved regression.")
	}
	ctx, done := s.watch(c, r.ID)
	defer done()
	if ctx.Err() != nil {
		return hidden()
	}
	n := r.Result.Counts.Total
	limit := Profiles[s.store.Limits.Profile]
	if n < 1 || n > limit.Rows || exact && n > 50000 || !exact && r.Result.Counts.Used > limit.X ||
		r.Detail.Bytes < 1 || r.Detail.Bytes > 256*MiB || r.Result.Hashes["diagnostics"] != r.Detail.SHA {
		return storage()
	}
	m := maskSize(n)
	var masks []byte
	if exact {
		masks = exactBits(&r.Result)
	} else {
		if r.Membership.ID == "" {
			return fail(422, "UNAVAILABLE", "This earlier result lacks a complete row selection.")
		}
		if !s.store.Valid(r.Membership) {
			return storage()
		}
		var err error
		masks, err = regularBytes(s.store.Path(r.Membership), int64(2*m))
		if err != nil || Sum(masks) != r.Membership.SHA {
			return storage()
		}
	}
	if !validMembership(masks, &r.Result, exact, false) || !s.store.Valid(r.Detail) {
		return storage()
	}
	file, err := os.Open(s.store.Path(r.Detail))
	if err != nil {
		return storage()
	}
	defer file.Close()
	result, okScan := scanDiagnostics(ctx, file, &r, masks[m:], exact)
	if ctx.Err() != nil || !s.auth.valid(c.p) || !s.allowed(c.p, r.ID) {
		return hidden()
	}
	if !okScan {
		return storage()
	}
	return ok(result)
}
