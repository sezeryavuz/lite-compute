// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
	"github.com/sezeryavuz/lite-compute/migrations"
)

const (
	previousSchema = "9d715254ff623a4befb31e628ee124a22280df5287c909506cd28363ca4167b4"
	membershipSQL  = "da1a121d7381a56482ab33bab17116e1a72f7f22020214e93a58a138878cc380"
	currentVersion = 2
)

var ErrMigration = errors.New("previous library format. Drain with the prior binary, then use migrate with a fresh backup destination")

func schemaHash(v int) string {
	switch v {
	case 1:
		return previousSchema
	case 2:
		return Digest([]string{previousSchema, membershipSQL})
	}
	return ""
}
func checkedInputs() bool {
	return Sum([]byte(migrations.Initial)) == previousSchema && Sum([]byte(migrations.Membership)) == membershipSQL
}

func (s *Store) checkSchema() error {
	var sum []byte
	var v int
	if !checkedInputs() || s.DB.QueryRow("PRAGMA user_version").Scan(&v) != nil || v < 1 || v > currentVersion ||
		s.DB.QueryRow("SELECT value FROM settings WHERE key='schema'").Scan(&sum) != nil || string(sum) != schemaHash(v) {
		return ErrStorage
	}
	if v >= 2 {
		rows, e := s.DB.Query("SELECT version,sha256,snapshot,recorded FROM migration_history ORDER BY version")
		if e != nil {
			return ErrStorage
		}
		defer rows.Close()
		for i, digest := range []string{previousSchema, membershipSQL} {
			var n int
			var at int64
			var sha, index string
			if !rows.Next() || rows.Scan(&n, &sha, &index, &at) != nil || n != i+1 || digest != sha || at < 1 ||
				index != "" && (n != 2 || len(index) != 64 || strings.Trim(index, "0123456789abcdef") != "") {
				return ErrStorage
			}
		}
		if rows.Next() || rows.Err() != nil {
			return ErrStorage
		}
	}
	s.schema = v
	return nil
}

// Both the version marker and the checksums become visible in the
// same transaction as the additive change. Never rewrite older records.
func applyMembership(tx *sql.Tx, snapshot string) error {
	if !checkedInputs() {
		return ErrStorage
	}
	var previous []byte
	if tx.QueryRow("SELECT value FROM settings WHERE key='schema'").Scan(&previous) != nil || string(previous) != previousSchema {
		return ErrStorage
	}
	if err := migration(tx, 1, migrations.Membership); err != nil {
		return err
	}
	if _, err := tx.Exec("INSERT INTO migration_history VALUES(1,?,'',?),(2,?,?,?)", previousSchema, Now(), membershipSQL, snapshot, Now()); err != nil {
		return err
	}
	if _, err := tx.Exec("UPDATE settings SET value=? WHERE key='schema'", []byte(schemaHash(currentVersion))); err != nil {
		return err
	}
	return nil
}

// Migrate is only available to the stopped-service CLI. It retains the
// exclusive lock from the initial check through snapshot and readback.
func Migrate(root, dst, build string, methods []string) (Map, error) {
	s, e := open(root, "", false, false, true, "")
	if e != nil {
		return nil, e
	}
	defer s.Close()
	if !s.Drained() {
		return nil, ErrConflict
	}
	result := Map{"previous": s.schema, "schema": currentVersion, "applied": false}
	if s.schema == currentVersion {
		return result, nil
	}
	if s.schema != 1 || dst == "" {
		return nil, ErrStorage
	}
	digest, e := s.Backup(dst, build, methods)
	if e != nil {
		return nil, e
	}
	size, e := VerifySnapshot(dst, digest)
	if e != nil {
		return nil, ErrStorage
	}
	x := s.Space()
	if x.Admission < 2*x.Catalogue+8*MiB || x.Available < 64*1024 || s.SpaceUnsafe() {
		return nil, ErrStorage
	}
	if e = s.Tx(func(tx *sql.Tx) error { return applyMembership(tx, digest) }); e != nil {
		return nil, e
	}
	if syncDir(s.Root) != nil || s.checkSchema() != nil || s.schema != currentVersion || s.Verify() != nil {
		return nil, ErrStorage
	}
	result["snapshot"] = digest
	result["verifiedBytes"] = size
	result["applied"] = true
	return result, nil
}
