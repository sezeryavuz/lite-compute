// SPDX-License-Identifier: Apache-2.0
package api

import (
	"os"
	"path/filepath"
	"strconv"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type ordinalSet struct {
	Rows   int    `json:"rows"`
	Count  int    `json:"count"`
	Offset int64  `json:"offset"`
	SHA    string `json:"sha256"`
}

func changesFor(op any) []string {
	switch op {
	case "filter":
		return []string{"excluded"}
	case "sort":
		return []string{"moved"}
	case "derive", "recode", "cast", "convert":
		return []string{"changed"}
	case "join":
		return []string{"unmatched", "rightUnmatched"}
	}
	return nil
}

// Validate writer-supplied offsets and digests before retaining a file.
// Read at most one step input map into the coordinator at any time.
func (p ordinalSet) read(f *os.File, size int64, maxRows int) ([]byte, error) {
	if p.Rows < 1 || p.Rows > maxRows || p.Count < 0 || p.Count > p.Rows || p.Offset < 0 || p.Offset > size-int64(maskSize(p.Rows)) {
		return nil, ErrStorage
	}
	b := make([]byte, maskSize(p.Rows))
	if _, e := f.ReadAt(b, p.Offset); e != nil || !canonicalMask(b, p.Rows) || population(b) != p.Count || Sum(b) != p.SHA {
		return nil, ErrStorage
	}
	return b, nil
}

func planeAt(entry Map, kind string) (ordinalSet, bool) {
	var p ordinalSet
	fields, ok := entry["maps"].(Map)
	if !ok || Decode(Canon(fields[kind]), &p) != nil || p.Rows < 1 {
		return p, false
	}
	return p, true
}

func verifyChanges(dir string, audit []any, steps []Map, lookup, limit int, maxBytes int64) (int64, error) {
	path := filepath.Join(dir, "membership")
	info, e := os.Lstat(path)
	if e != nil || !info.Mode().IsRegular() || info.Size() > maxBytes || len(audit) != len(steps) {
		return 0, ErrStorage
	}
	f, e := os.Open(path)
	if e != nil {
		return 0, e
	}
	defer f.Close()
	var pos int64
	for i, raw := range audit {
		step := steps[i]
		entry, ok := raw.(Map)
		expected := changesFor(step["op"])
		sets, found := entry["maps"].(Map)
		version := "1.2.0"
		if step["op"] == "wide" || step["op"] == "join" {
			version = "1.5.0"
			required := pivotRule
			if step["op"] == "join" {
				required = joinRule
			}
			if entry["keyRule"] != required || step["keyRule"] != required {
				return 0, ErrStorage
			}
		}
		usesOrder := hasOrderStatistics(step)
		_, sent := step["orderRule"]
		_, reported := entry["orderRule"]
		if sent != usesOrder || reported != usesOrder {
			return 0, ErrStorage
		}
		if usesOrder {
			version = "1.6.0"
			if entry["orderRule"] != orderRule || step["orderRule"] != orderRule {
				return 0, ErrStorage
			}
		}
		copyNotes := needsAnnotations(step)
		_, sentNotes := step["annotationRule"]
		_, reportedNotes := entry["annotationRule"]
		if sentNotes != copyNotes || reportedNotes != copyNotes {
			return 0, ErrStorage
		}
		if copyNotes {
			version = "1.7.0"
			if step["annotationRule"] != annotationRule || entry["annotationRule"] != annotationRule {
				return 0, ErrStorage
			}
		}
		if step["op"] == "convert" {
			version = "1.3.0"
			column, _ := step["unitColumn"].(string)
			var disposition any
			if column != "" {
				disposition = "target"
				if step["keepUnitLabels"] == true {
					disposition = "source"
				}
			}
			if entry["unitColumn"] != column || entry["unitLabels"] != disposition {
				return 0, ErrStorage
			}
		}
		if !ok || entry["version"] != version || len(expected) != len(sets) || found != (len(expected) > 0) {
			return 0, ErrStorage
		}
		for _, kind := range expected {
			p, ok := planeAt(entry, kind)
			n := entry["before"]
			if kind == "rightUnmatched" {
				n = float64(lookup)
			}
			if !ok || n != float64(p.Rows) || p.Offset != pos || entry[kind+"Count"] != float64(p.Count) {
				return 0, ErrStorage
			}
			b, e := p.read(f, info.Size(), limit)
			if e != nil || Digest(bitPage(b, 0, 64)) != Digest(entry[kind+"Sample"]) {
				return 0, ErrStorage
			}
			if kind == "changed" && (entry["after"] != n || Digest(entry["changed"]) != Digest(entry["changedSample"])) {
				return 0, ErrStorage
			}
			if kind == "excluded" || kind == "unmatched" && step["how"] == "inner" {
				if entry["after"] != float64(p.Rows-p.Count) || entry["excludedCount"] != float64(p.Count) || Digest(entry["excluded"]) != Digest(entry[kind+"Sample"]) {
					return 0, ErrStorage
				}
			}
			if (kind == "unmatched" || kind == "rightUnmatched") && entry[kind] != float64(p.Count) {
				return 0, ErrStorage
			}
			pos += int64(len(b))
		}
	}
	if pos != info.Size() {
		return 0, ErrStorage
	}
	return pos, nil
}

func (s *Service) changes(c *call) answer {
	var v Version
	if !s.get(c, c.id(), "version", &v) {
		return hidden()
	}
	q := c.r.URL.Query()
	idx, e := strconv.Atoi(q.Get("step"))
	kind := q.Get("kind")
	audit, _ := v.Table.Quality["history"].([]any)
	if e != nil || len(q["step"]) != 1 || len(q["kind"]) != 1 || idx < 1 || idx > len(audit) {
		return invalid()
	}
	if v.Membership.ID == "" {
		return fail(422, "UNAVAILABLE", "This version has no saved record lists for its preparation.")
	}
	entry, ok := audit[idx-1].(Map)
	if !ok {
		return storage()
	}
	p, ok := planeAt(entry, kind)
	if !ok {
		return invalid()
	}
	if !s.store.Valid(v.Membership) {
		return storage()
	}
	f, e := os.Open(s.store.Path(v.Membership))
	if e != nil {
		return storage()
	}
	defer f.Close()
	b, e := p.read(f, v.Membership.Bytes, Profiles[s.store.Limits.Profile].Rows)
	if e != nil {
		return storage()
	}
	return s.ordinalPage(c, v.ID, v.ID, kind, idx, p.Rows, b)
}
