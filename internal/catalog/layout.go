// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"maps"

	"github.com/sezeryavuz/lite-compute/migrations"
)

type definition struct {
	kind      string
	table     string
	statement string
}

// Both supported layouts have at most 24 entries including automatic
// indexes. Never prepare or execute a statement read from this table.
func definitions(db *sql.DB) (map[string]definition, error) {
	rows, err := db.Query("SELECT type,name,tbl_name,coalesce(sql,'') FROM sqlite_schema LIMIT 25")
	if err != nil {
		return nil, ErrStorage
	}
	defer rows.Close()
	out := make(map[string]definition)
	for rows.Next() {
		var name string
		var d definition
		if rows.Scan(&d.kind, &name, &d.table, &d.statement) != nil || name == "" || len(out) >= 24 {
			return nil, ErrStorage
		}
		if _, present := out[name]; present {
			return nil, ErrStorage
		}
		out[name] = d
	}
	if rows.Err() != nil || rows.Close() != nil {
		return nil, ErrStorage
	}
	return out, nil
}

// A matching version number and migration history do not establish what
// objects are present. Derive the expected layout from the embedded SQL
// on a separate connection, without consulting any saved application row.
func verifiedLayout(db *sql.DB, version int) bool {
	if !checkedInputs() || (version != 1 && version != 2) {
		return false
	}
	memory, e := sql.Open("sqlite", ":memory:")
	if e != nil {
		return false
	}
	defer memory.Close()
	memory.SetMaxOpenConns(1)
	if _, e = memory.Exec(migrations.Initial); e != nil {
		return false
	}
	if version == 2 {
		if _, e = memory.Exec(migrations.Membership); e != nil {
			return false
		}
	}
	expected, e := definitions(memory)
	if e != nil || len(expected) == 0 {
		return false
	}
	actual, e := definitions(db)
	return e == nil && maps.Equal(expected, actual)
}
