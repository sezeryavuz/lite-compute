// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"math/bits"
	"os"
	"path/filepath"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Bit 0 of byte 0 is ordinal one. The final high bits must be zero.
func maskSize(rows int) int { return (rows + 7) / 8 }
func population(b []byte) int {
	n := 0
	for _, x := range b {
		n += bits.OnesCount8(x)
	}
	return n
}
func canonicalMask(b []byte, n int) bool {
	return n > 0 && len(b) == maskSize(n) && (n%8 == 0 || b[len(b)-1]>>(n%8) == 0)
}

func bitPage(b []byte, offset, limit int) []int {
	out := make([]int, 0, limit)
	for i, x := range b {
		if n := bits.OnesCount8(x); n <= offset {
			offset -= n
			continue
		}
		for x != 0 {
			j := bits.TrailingZeros8(x)
			x &= x - 1
			if offset > 0 {
				offset--
				continue
			}
			out = append(out, i*8+j+1)
			if len(out) == limit {
				return out
			}
		}
	}
	return out
}

// Compare with the original digest contract. General analysis streams
// ordinals as big-endian uint64. The exact compatibility reader hashes
// a canonical JSON array instead.
func orderedHash(b []byte, exact bool) string {
	h := sha256.New()
	if exact {
		_, _ = h.Write(Canon(bitPage(b, 0, population(b))))
	} else {
		buf := make([]byte, 0, 8192)
		for i, x := range b {
			for x != 0 {
				j := bits.TrailingZeros8(x)
				buf = binary.BigEndian.AppendUint64(buf, uint64(8*i+j+1))
				x &= x - 1
				if len(buf) == cap(buf) {
					_, _ = h.Write(buf)
					buf = buf[:0]
				}
			}
		}
		_, _ = h.Write(buf)
	}
	return hex.EncodeToString(h.Sum(nil))
}

func validMembership(b []byte, r *Result, exact, paired bool) bool {
	n := r.Counts.Total
	m := maskSize(n)
	if n < 1 || len(b) != 2*m {
		return false
	}
	selected, used := b[:m], b[m:]
	if !canonicalMask(selected, n) || !canonicalMask(used, n) || population(selected) != r.Counts.Selected || population(used) != r.Counts.Used {
		return false
	}
	for i, x := range used {
		if x&^selected[i] != 0 {
			return false
		}
	}
	if orderedHash(selected, exact) != r.Hashes["selected"] {
		return false
	}
	// Pair order is part of the computation. Its separate set digest
	// binds the bit map without changing the contrast or the row order.
	target := r.Hashes["used"]
	if paired {
		target, _ = r.Exclusions["pairedSet"].(string)
	}
	return orderedHash(used, exact) == target
}

// Exact runs already retain complete exclusion lists. Preserve the
// original result and reconstruct both maps using those lists.
func exactBits(r *Result) []byte {
	n := r.Counts.Total
	if n < 1 || n > 50000 {
		return nil
	}
	m := maskSize(n)
	b := make([]byte, 2*m)
	for i := range n {
		b[i/8] |= 1 << (i % 8)
	}
	for _, key := range []string{"outside", "missing"} {
		if key == "missing" {
			copy(b[m:], b[:m])
		}
		ids, ok := r.Exclusions[key].([]any)
		if !ok && r.Exclusions[key] != nil {
			return nil
		}
		plane := b[:m]
		if key == "missing" {
			plane = b[m:]
		}
		for _, id := range ids {
			x, ok := id.(float64)
			if !ok || x < 1 || x > float64(n) || x != float64(int(x)) {
				return nil
			}
			i := int(x) - 1
			mask := byte(1 << (i % 8))
			if plane[i/8]&mask == 0 {
				return nil
			}
			plane[i/8] &^= mask
		}
	}
	return b
}

func regularBytes(name string, size int64) ([]byte, error) {
	info, e := os.Lstat(name)
	if e != nil || !info.Mode().IsRegular() || info.Size() != size {
		return nil, ErrStorage
	}
	data, e := os.ReadFile(name)
	if e != nil || int64(len(data)) != size {
		return nil, ErrStorage
	}
	return data, nil
}

func pairedOrder(method any) bool {
	id, _ := method.(string)
	return strings.HasPrefix(id, "paired@") || strings.HasPrefix(id, "signed_rank@")
}

func saveMembership(st *Reservation, dir string, r *Result, exact, paired bool) (Object, error) {
	if exact {
		if !validMembership(exactBits(r), r, true, false) {
			return Object{}, ErrStorage
		}
		return Object{}, nil
	}
	b, e := regularBytes(filepath.Join(dir, "membership"), int64(maskSize(r.Counts.Total))*2)
	if e != nil || !validMembership(b, r, false, paired) {
		return Object{}, ErrStorage
	}
	return st.Save(bytes.NewReader(b), int64(len(b)))
}

func (s *Service) ordinalPage(c *call, id, version, kind string, step, n int, b []byte) answer {
	off, limit, okPage := c.page()
	if !okPage {
		return invalid()
	}
	if !canonicalMask(b, n) {
		return storage()
	}
	count := population(b)
	items := bitPage(b, off, limit)
	if !s.auth.valid(c.p) || !s.allowed(c.p, id) {
		return hidden()
	}
	page := Map{"version": version, "kind": kind, "total": n, "count": count, "items": items, "offset": off}
	if step > 0 {
		page["step"] = step
	}
	if len(items) > 0 && off+len(items) < count {
		page["nextOffset"] = off + len(items)
	}
	return ok(page)
}

func (s *Service) members(c *call) answer {
	var r Run
	if !c.p.has("run:read") || !s.get(c, c.id(), "run", &r) {
		return hidden()
	}
	qry := c.r.URL.Query()
	if len(qry["kind"]) != 1 {
		return invalid()
	}
	kind := qry.Get("kind")
	switch kind {
	case "selected", "used", "outside", "missing":
	default:
		return invalid()
	}
	n := r.Result.Counts.Total
	if n < 1 || n > Profiles[s.store.Limits.Profile].Rows {
		return storage()
	}
	m := maskSize(n)
	var b []byte
	if r.Membership.ID == "" {
		var v Version
		if !s.get(c, r.Version, "version", &v) {
			return hidden()
		}
		if v.Table.Schema.Format != "csv@1.0.0" {
			return fail(422, "UNAVAILABLE", "Recompute this earlier result to save its complete selection.")
		}
		b = exactBits(&r.Result)
		if !validMembership(b, &r.Result, true, false) {
			return storage()
		}
	} else {
		if !s.store.Valid(r.Membership) {
			return storage()
		}
		var err error
		b, err = regularBytes(s.store.Path(r.Membership), int64(2*m))
		if err != nil || Sum(b) != r.Membership.SHA {
			return storage()
		}
	}
	selected, used := b[:m], b[m:]
	records := selected
	switch kind {
	case "used":
		records = used
	case "outside":
		for i := range selected {
			selected[i] = ^selected[i]
		}
		if n%8 != 0 {
			selected[m-1] &= (1 << (n % 8)) - 1
		}
	case "missing":
		for i := range selected {
			selected[i] &^= used[i]
		}
	}
	return s.ordinalPage(c, r.ID, r.Version, kind, 0, n, records)
}
