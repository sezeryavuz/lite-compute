// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Migration input is embedded at build time. Service requests and operator
// configuration cannot supply SQL. The caller owns the transaction.
func migration(tx *sql.Tx, from int, sqlText string) error {
	var v int
	if tx.QueryRow("PRAGMA user_version").Scan(&v) != nil || v != from {
		return ErrStorage
	}
	if _, e := tx.Exec(sqlText); e != nil {
		return e
	}
	if tx.QueryRow("PRAGMA user_version").Scan(&v) != nil || v != from+1 {
		return ErrStorage
	}
	return nil
}

// Policy is a stopped-service operation. Inspecting a proposal does not run
// startup expiry, change timestamps or create a preview record.
func Policy(root string, patch []byte, confirmation, backup string) (Map, error) {
	s, e := open(root, "", false, false, true, "")
	if e != nil {
		return nil, e
	}
	defer s.Close()
	if s.schema != currentVersion {
		return nil, ErrMigration
	}
	if !s.Drained() {
		return nil, ErrConflict
	}
	old := s.Limits
	next := old
	// A previously recorded, less restrictive policy may be retained or
	// reduced. It does not authorize raising any other limit.
	base := Profiles[old.Profile]
	if !DecodeOptions(patch, &next, 0) || !validPolicy(next) ||
		next.Profile != old.Profile || next.Saved > max(base.Saved, old.Saved) ||
		next.DraftHours > max(base.DraftHours, old.DraftHours) ||
		next.LogHours > max(base.LogHours, old.LogHours) {
		return nil, errors.New("unsupported policy")
	}
	id, e := s.identity()
	if e != nil {
		return nil, e
	}
	x := s.Space()
	// Recompute time-based eligibility against the old inactivity time.
	now := Now()
	change := int64(next.DraftHours-old.DraftHours) * 3600
	var affected, excessV, excessN int
	if s.DB.QueryRow("SELECT count(*) FROM records WHERE kind IN ('draft','export') AND expires+?<=?", min(0, change), now).Scan(&affected) != nil {
		return nil, ErrStorage
	}
	// A cap on new work must never hide earlier data. Show both kinds of
	// affected evidence before the owner accepts a narrower policy.
	var oversizedVersions, oversizedReviews int
	if e := s.DB.QueryRow(`SELECT count(*) FILTER(WHERE kind='version'),
        count(*) FILTER(WHERE kind='draft') FROM records
        WHERE kind IN ('version','draft') AND (expires=0 OR expires>?)
        AND (json_extract(CAST(doc AS TEXT),'$.raw.bytes')>?
          OR json_extract(CAST(doc AS TEXT),'$.table.rows')>?
          OR json_array_length(CAST(doc AS TEXT),'$.table.schema.columns')>?
          OR json_extract(CAST(doc AS TEXT),'$.table.quality.decoded')>?)`,
		now, next.Source, next.Rows, next.Columns, next.Expanded).Scan(&oversizedVersions, &oversizedReviews); e != nil {
		return nil, ErrStorage
	}
	excessV = max(0, x.Versions-next.Versions)
	excessN = max(0, x.Attempts-next.Attempts)
	s.Limits = next
	w := sweep{}
	purge := Cleanup{Classes: map[string]Class{}}
	if s.cacheCandidates(&w, &purge, now, "cache", 6, int64(next.CacheMiB)*MiB) != nil ||
		s.cacheCandidates(&w, &purge, now, "diagnostics", next.LogHours, 10*MiB) != nil {
		return nil, ErrStorage
	}
	revision := Digest([]any{id, old, next, x.Saved, x.Drafts, x.Versions, x.Attempts, affected, oversizedVersions, oversizedReviews, w.Files})
	review := Map{"previous": old, "proposed": next, "revision": revision, "savedExcess": max(0, x.Saved-next.Saved), "versionExcess": excessV,
		"attemptExcess": excessN, "oversizedVersions": oversizedVersions, "oversizedReviews": oversizedReviews, "eligibleArtifacts": affected, "reclaimable": purge.Classes, "usage": x, "savedRemoval": false,
		"draftCutoff": now - int64(next.DraftHours)*3600, "diagnosticCutoff": now - int64(next.LogHours)*3600, "applied": false}
	if confirmation == "" {
		return review, nil
	}
	if confirmation != revision || len(backup) != 64 || strings.Trim(backup, "0123456789abcdef") != "" {
		return nil, ErrConflict
	}
	if x.Free < max(old.Reserve, next.Reserve)+x.Catalogue+8*MiB {
		return nil, ErrStorage
	}
	e = s.Tx(func(tx *sql.Tx) error {
		var t int64
		if tx.QueryRow("SELECT time FROM events WHERE kind='backup' AND target=? ORDER BY rowid DESC LIMIT 1", backup).Scan(&t) != nil || t < now-86400 || t > now {
			return ErrConflict
		}
		if _, e := tx.Exec("UPDATE settings SET value=? WHERE key='limits'", Canon(next)); e != nil {
			return e
		}
		if change < 0 {
			if _, e := tx.Exec("UPDATE records SET expires=expires+? WHERE kind IN ('draft','export') AND expires>0", change); e != nil {
				return e
			}
		}
		_, e := tx.Exec("INSERT INTO events VALUES(?,?,?,?)", ID(), "policy", now, string(Canon(Map{"rollback": backup, "previous": old, "applied": next})))
		return e
	})
	if e != nil {
		return nil, e
	}
	review["applied"] = true
	return review, nil
}
