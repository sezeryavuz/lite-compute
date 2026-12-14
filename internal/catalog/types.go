// SPDX-License-Identifier: Apache-2.0
package catalog

import . "github.com/sezeryavuz/lite-compute/internal/model"

type Rights struct {
	Creator      string `json:"creator"`
	Citation     string `json:"citation"`
	Retrieved    string `json:"retrieved"`
	Version      string `json:"version"`
	PersistentID string `json:"persistentId"`
	Source       string `json:"source"`
	License      string `json:"license"`
	Basis        string `json:"basis"`
	Audience     string `json:"audience"`
	Expires      int64  `json:"expires"`
	Fetch        bool   `json:"fetch"`
	Process      bool   `json:"process"`
	Retain       bool   `json:"retain"`
	Metadata     bool   `json:"metadata"`
	Results      bool   `json:"results"`
	Rows         bool   `json:"rows"`
	Originals    bool   `json:"originals"`
	Confirmed    bool   `json:"confirmed"`
}
type Dataset struct {
	ID          string   `json:"id,omitempty"`
	Title       string   `json:"title"`
	Description string   `json:"description"`
	Tags        []string `json:"tags"`
	Rights      Rights   `json:"rights"`
	Created     int64    `json:"created,omitzero"`
}

// A validation belongs to one interpretation of one temporary draft.
// Replacing a completed review invalidates its approval and operation target.
type Validation struct {
	ID             string `json:"id"`
	State          string `json:"state"`
	Created        int64  `json:"created"`
	OwnerSubmitted bool   `json:"ownerSubmitted,omitzero"`
	Schema         Schema `json:"schema"`
	Progress       int    `json:"progress"`
	Error          *Fault `json:"error,omitempty"`
}

func (v *Validation) Active() bool {
	return v != nil && (v.State == "queued" || v.State == "running" || v.State == "cancelling")
}

type Draft struct {
	Reviewed   int64       `json:"reviewed,omitzero"`
	Parent     string      `json:"parent,omitempty"`
	Validation *Validation `json:"validation,omitempty"`
	ID         string      `json:"id"`
	Dataset    string      `json:"dataset"`
	Raw        Object      `json:"raw"`
	Material   Object      `json:"material"`
	Table      *Table      `json:"table,omitempty"`
	Origin     Map         `json:"origin,omitempty"`
}
type Version struct {
	Membership Object   `json:"membership,omitzero"`
	ID         string   `json:"id"`
	Dataset    string   `json:"dataset"`
	Parent     string   `json:"parent,omitempty"`
	Inputs     []string `json:"inputs"`
	Transform  Map      `json:"transform,omitempty"`
	Note       string   `json:"note"`
	Created    int64    `json:"created"`
	Raw        Object   `json:"raw"`
	Material   Object   `json:"material"`
	Table      Table    `json:"table"`
	Origin     Map      `json:"origin,omitempty"`
}

func (v Version) Input() Object {
	if v.Material.ID != "" {
		return v.Material
	}
	return v.Raw
}

type Job struct {
	NumericLevels   string     `json:"numericLevels,omitempty"`
	ReferenceRun    string     `json:"referenceRun,omitempty"`
	DiagnosticDraft string     `json:"diagnosticDraft,omitempty"`
	OwnerSubmitted  bool       `json:"ownerSubmitted,omitzero"`
	ID              string     `json:"id"`
	Dataset         string     `json:"dataset"`
	Version         string     `json:"version"`
	State           string     `json:"state"`
	Progress        int        `json:"progress"`
	Created         int64      `json:"created"`
	Recipe          Map        `json:"recipe"`
	Run             string     `json:"run,omitempty"`
	Error           *Fault     `json:"error,omitempty"`
	Reference       *Reference `json:"reference,omitempty"`
}
type Reference struct {
	Summary     bool              `json:"summary,omitzero"`
	Counts      Counts            `json:"counts"`
	Warnings    []string          `json:"warnings"`
	Hashes      map[string]string `json:"hashes"`
	Environment string            `json:"environment"`
	Estimates   Map               `json:"estimates"`
}
type Run struct {
	Membership   Object `json:"membership,omitzero"`
	ID           string `json:"id"`
	Job          string `json:"job"`
	Version      string `json:"version"`
	Dataset      string `json:"dataset"`
	Recipe       Map    `json:"recipe"`
	Created      int64  `json:"created"`
	Environment  Map    `json:"environment"`
	Result       Result `json:"result"`
	Detail       Object `json:"detail"`
	Verification Map    `json:"verification,omitempty"`
}

func Data(q Query, id string) (Dataset, error) {
	var b []byte
	var d Dataset
	if q.QueryRow("SELECT doc FROM datasets WHERE id=? AND revoked=0 AND (expires=0 OR expires>?)", id, Now()).Scan(&b) != nil || Decode(b, &d) != nil {
		return d, ErrInvisible
	}
	return d, nil
}

// All returns every upstream dataset. Review the current state even for
// previously issued export URLs and already queued attempts.
func All(q Query, record string) ([]Dataset, error) {
	var b string
	e := q.QueryRow(`WITH RECURSIVE lineage(id) AS (
 SELECT ? UNION SELECT parent FROM parents JOIN lineage ON child=lineage.id)
 SELECT json_group_array(DISTINCT dataset) FROM records JOIN lineage USING(id)`, record).Scan(&b)
	var ids []string
	if e != nil || Decode([]byte(b), &ids) != nil || len(ids) == 0 {
		return nil, ErrInvisible
	}
	var list []Dataset
	for _, id := range ids {
		d, e := Data(q, id)
		if e != nil {
			return nil, e
		}
		list = append(list, d)
	}
	return list, nil
}

// CheckLimits guards a new publication or computation. Retained records,
// receipts and authorized exports remain readable after a narrower policy.
func (v *Version) CheckLimits(l Limits) *Fault {
	if v.Raw.Bytes > l.Source {
		return Fail("SOURCE_SIZE", "Use a smaller source or review the recorded source allowance.")
	}
	if v.Table.Rows > l.Rows {
		return Fail("ROWS", "This table exceeds the current row limit. Review the recorded policy before processing it again.")
	}
	if len(v.Table.Schema.Columns) > l.Columns {
		return Fail("WIDTH", "This table exceeds the current column limit. Check the installation policy.")
	}
	if expanded, ok := v.Table.Quality["decoded"].(float64); ok && expanded > float64(l.Expanded) {
		return Fail("EXPANSION", "This table exceeds the current expanded byte limit. Check the installation policy.")
	}
	return nil
}
