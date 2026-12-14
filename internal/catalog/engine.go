// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"
	"errors"
	"runtime"
	"runtime/debug"
	"strings"

	"github.com/sezeryavuz/lite-compute/packaging"
)

const sqliteDriver = "modernc.org/sqlite"
const sqliteModule = "v1.64.0"
const sqliteChecksum = "h1:xCoLcRc2g33gLkmaRrcsJLitr4TRMQGGb3H4HYs3mbM="

type SQLiteBuild struct {
	Source  string
	Version string
	Driver  string
	Options []string
}

// Text matches the independently captured, ordered platform inventory.
func (b SQLiteBuild) Text() string {
	return b.Source + " " + b.Version + "\n" + strings.Join(b.Options, "\n") + "\n"
}

func matchesDriver(deps []*debug.Module) bool {
	for _, d := range deps {
		if d.Path == sqliteDriver {
			return d.Version == sqliteModule && d.Sum == sqliteChecksum && d.Replace == nil
		}
	}
	return false
}

var errSQLiteBuild = errors.New("unrecognized SQLite configuration")

// Check the linked implementation on a fresh memory connection, before
// inspecting or modifying any library, snapshot or control file.
func VerifySQLite() (SQLiteBuild, error) {
	info, ok := debug.ReadBuildInfo()
	if !ok || !matchesDriver(info.Deps) {
		return SQLiteBuild{}, errSQLiteBuild
	}
	var pinned string
	switch runtime.GOOS + "-" + runtime.GOARCH {
	case "darwin-arm64":
		pinned = packaging.SQLiteDarwin
	case "linux-amd64", "linux-arm64":
		pinned = packaging.SQLiteLinux
	default:
		return SQLiteBuild{}, errSQLiteBuild
	}
	return checkSQLite(pinned)
}

func checkSQLite(pinned string) (SQLiteBuild, error) {
	var b SQLiteBuild
	db, e := sql.Open("sqlite", ":memory:")
	if e != nil {
		return b, errSQLiteBuild
	}
	defer db.Close()
	db.SetMaxOpenConns(1)
	b.Driver = sqliteDriver + " " + sqliteModule
	if db.QueryRow("SELECT sqlite_source_id(),sqlite_version()").Scan(&b.Source, &b.Version) != nil {
		return SQLiteBuild{}, errSQLiteBuild
	}
	rows, e := db.Query("PRAGMA compile_options")
	if e != nil {
		return SQLiteBuild{}, errSQLiteBuild
	}
	defer rows.Close()
	for rows.Next() {
		var s string
		if rows.Scan(&s) != nil {
			return SQLiteBuild{}, errSQLiteBuild
		}
		b.Options = append(b.Options, s)
	}
	if rows.Err() != nil || rows.Close() != nil || len(b.Options) == 0 || b.Text() != pinned {
		return SQLiteBuild{}, errSQLiteBuild
	}
	return b, nil
}
