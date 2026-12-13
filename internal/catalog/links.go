// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"encoding/json/v2"
	"slices"

	"github.com/sezeryavuz/lite-compute/internal/model"
)

// Check redundant references before reclaiming any unreferenced file. A
// foreign key alone cannot detect a missing link or a swapped object.
// Keep one record and its direct edges in memory at a time.
const linkRows = `
 SELECT r.id, r.kind, r.dataset, r.doc, r.rowid,
   (SELECT json_group_object(p.role,json_object('id',o.id,'sha256',o.sha,'bytes',o.bytes))
    FROM parts p JOIN objects o ON o.id=p.object WHERE p.record=r.id),
   (SELECT json_group_object(p.id,json_object('kind',p.kind,'dataset',p.dataset,'ordinal',p.rowid))
    FROM parents e JOIN records p ON p.id=e.parent WHERE e.child=r.id)
 FROM records r ORDER BY r.rowid`

type backLink struct {
	Kind    string `json:"kind"`
	Dataset string `json:"dataset"`
	Ordinal int64  `json:"ordinal"`
}

type tableLink struct {
	Typed  string `json:"typed"`
	Rows   int    `json:"rows"`
	Schema struct {
		Format string `json:"format"`
	} `json:"schema"`
}

type recordLinks struct {
	Membership Object      `json:"membership"`
	Validation *Validation `json:"validation"`
	Table      *tableLink  `json:"table"`
	ID         string      `json:"id"`
	Dataset    string      `json:"dataset"`
	Inputs     []string    `json:"inputs"`
	Version    string      `json:"version"`
	State      string      `json:"state"`
	Run        string      `json:"run"`
	Job        string      `json:"job"`
	Raw        Object      `json:"raw"`
	Material   Object      `json:"material"`
	Detail     Object      `json:"detail"`
}

func (v recordLinks) checks(id, kind, dataset string, ordinal int64, parts map[string]Object, parents map[string]backLink) bool {
	if id != v.ID || !validID(id) || !validID(dataset) || kind != "export" && v.Dataset != dataset {
		return false
	}
	for name, o := range map[string]Object{"raw": v.Raw, "material": v.Material, "detail": v.Detail, "membership": v.Membership} {
		if o == (Object{}) {
			continue
		}
		if !validID(o.ID) || o != parts[name] {
			return false
		}
		delete(parts, name)
	}
	if len(parts) > 0 {
		return false
	}
	parent := func(key, want string, same bool) bool {
		p, ok := parents[key]
		if !ok || p.Kind != want || p.Ordinal >= ordinal || same && p.Dataset != dataset {
			return false
		}
		delete(parents, key)
		return true
	}
	if v.Table != nil {
		if len(v.Table.Typed) != 64 || v.Table.Rows < 1 || v.Table.Schema.Format == "" || (v.Table.Schema.Format == "csv@1.0.0") != (v.Material.ID == "") {
			return false
		}
	} else if v.Material.ID != "" || kind == "version" {
		return false
	}
	if kind != "draft" && kind != "version" && (v.Table != nil || v.Raw.ID != "") || kind != "run" && v.Detail.ID != "" {
		return false
	}
	if v.Membership.ID != "" && kind != "run" && (kind != "version" || len(v.Inputs) == 0) {
		return false
	}
	if v.Validation != nil && kind != "draft" {
		return false
	}
	switch kind {
	case "draft":
		if r := v.Validation; r != nil {
			if !validID(r.ID) || !model.KnownReader(r.Schema.Format) || len(r.Schema.Columns) == 0 || r.Created < 1 ||
				(r.State == "succeeded") != (v.Table != nil) || (r.State == "failed") != (r.Error != nil) {
				return false
			}
			switch r.State {
			case "queued":
				if r.Progress != 0 {
					return false
				}
			case "running", "cancelling":
				if r.Progress < 1 || r.Progress >= 100 {
					return false
				}
			case "succeeded", "cancelled", "failed":
				if r.Progress != 100 || v.Table != nil && r.Schema.Format != v.Table.Schema.Format {
					return false
				}
			default:
				return false
			}
		}
		if v.Raw.ID == "" {
			return false
		}
	case "version":
		if len(v.Inputs) > 2 {
			return false
		}
		if len(v.Inputs) == 0 {
			if v.Raw.ID == "" {
				return false
			}
		} else if v.Raw.ID != "" || v.Material.ID == "" {
			return false
		}
		for i, key := range v.Inputs {
			if !parent(key, "version", i == 0) {
				return false
			}
		}
	case "job":
		if !parent(v.Version, "version", true) || !slices.Contains([]string{"queued", "running", "cancelling", "cancelled", "failed", "succeeded"}, v.State) ||
			(v.State == "succeeded") != (v.Run != "") {
			return false
		}
	case "run":
		if v.Detail.ID == "" || !parent(v.Job, "job", true) {
			return false
		}
	case "export":
		if !parent(v.Run, "run", true) {
			return false
		}
	default:
		return false
	}
	return len(parents) == 0
}

func (s *Store) verifyLinks() error {
	var corrupt bool
	for _, q := range []string{
		`SELECT EXISTS(SELECT 1 FROM datasets WHERE id IS NOT json_extract(CAST(doc AS TEXT),'$.id') OR expires IS NOT json_extract(CAST(doc AS TEXT),'$.rights.expires'))`,
		`SELECT EXISTS(SELECT 1 FROM events e JOIN datasets d ON d.id=e.target WHERE e.kind='deleted' OR e.kind='revoked' AND d.revoked!=1)`,
		`SELECT EXISTS(SELECT 1 FROM records r
     LEFT JOIN records p ON p.id=json_extract(CAST(r.doc AS TEXT),'$.parent')
     WHERE r.kind IN ('draft','version') AND json_extract(CAST(r.doc AS TEXT),'$.parent') IS NOT NULL
     AND (p.kind IS NOT 'version' OR p.dataset IS NOT r.dataset OR p.rowid >= r.rowid))`,
		`SELECT EXISTS(SELECT 1 FROM records r
     LEFT JOIN records j ON j.id=json_extract(CAST(r.doc AS TEXT),'$.job')
     WHERE r.kind='run' AND (j.kind IS NOT 'job'
       OR json_extract(CAST(j.doc AS TEXT),'$.run') IS NOT r.id
       OR json_extract(CAST(j.doc AS TEXT),'$.version') IS NOT json_extract(CAST(r.doc AS TEXT),'$.version')
       OR json_extract(CAST(r.doc AS TEXT),'$.detail.sha256') IS NOT json_extract(CAST(r.doc AS TEXT),'$.result.hashes.diagnostics')))`,
		`SELECT EXISTS(SELECT 1 FROM records j LEFT JOIN records r ON r.id=json_extract(CAST(j.doc AS TEXT),'$.run')
     WHERE j.kind='job' AND json_extract(CAST(j.doc AS TEXT),'$.state')='succeeded'
       AND (r.kind IS NOT 'run' OR json_extract(CAST(r.doc AS TEXT),'$.job') IS NOT j.id))`,
	} {
		if s.DB.QueryRow(q).Scan(&corrupt) != nil || corrupt {
			return ErrStorage
		}
	}
	rows, e := s.DB.Query(linkRows)
	if e != nil {
		return e
	}
	defer rows.Close()
	for rows.Next() {
		var id, kind, dataset string
		var ordinal int64
		var raw, objects, edges []byte
		var row recordLinks
		var parts map[string]Object
		var parents map[string]backLink
		if rows.Scan(&id, &kind, &dataset, &raw, &ordinal, &objects, &edges) != nil ||
			json.Unmarshal(raw, &row) != nil || json.Unmarshal(objects, &parts) != nil ||
			json.Unmarshal(edges, &parents) != nil || !row.checks(id, kind, dataset, ordinal, parts, parents) {
			return ErrStorage
		}
	}
	return rows.Err()
}
