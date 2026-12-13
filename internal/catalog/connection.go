// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"net/url"
)

func catalogueConnection(path string) (*sql.DB, error) {
	u := url.URL{Scheme: "file", Path: path}
	const options = "?_pragma=trusted_schema(OFF)&_pragma=foreign_keys(ON)&_pragma=busy_timeout(2000)&_pragma=synchronous(FULL)&_pragma=journal_mode(DELETE)&_pragma=secure_delete(ON)&_pragma=temp_store(MEMORY)&_txlock=immediate"
	db, e := sql.Open("sqlite", u.String()+options)
	if e != nil {
		return nil, ErrStorage
	}
	db.SetMaxOpenConns(1)
	if !connectionPolicy(db) {
		db.Close()
		return nil, ErrStorage
	}
	return db, nil
}

// SQLite can ignore an unrecognized pragma. Verify the effective settings
// before reading any saved row or creating the initial schema. Reconnects
// receive the same fixed options through the driver.
func connectionPolicy(db *sql.DB) bool {
	for _, setting := range []struct{ name, want string }{
		{"trusted_schema", "0"}, {"foreign_keys", "1"}, {"busy_timeout", "2000"},
		{"synchronous", "2"}, {"journal_mode", "delete"}, {"secure_delete", "1"}, {"temp_store", "2"},
	} {
		var value string
		if db.QueryRow("PRAGMA "+setting.name).Scan(&value) != nil || value != setting.want {
			return false
		}
	}
	return true
}
