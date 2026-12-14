// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"strings"
	"testing"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
)

func TestReceiptDeclarations(t *testing.T) {
	sha := strings.Repeat("1", 64)
	rights := catalog.Rights{Fetch: true, Source: "Zenodo", Version: "10.0000/example.1"}
	file := FileOrigin{Record: "123", Version: rights.Version, Key: "Sample 1.csv", Checksum: "sha256:" + sha, Metadata: strings.Repeat("2", 64)}
	const limit = 128 << 20
	for _, ext := range []string{"csv", "tsv", "json", "jsonl", "parquet"} {
		for _, sum := range []string{"sha256:" + sha, "md5:" + strings.Repeat("e", 32)} {
			item := file
			item.Key = "Public version 2." + ext
			item.Checksum = sum
			if !item.Consistent(rights, sha, limit) {
				t.Fatal("permitted declaration withheld", ext)
			}
		}
	}
	for _, edit := range []func(*FileOrigin){
		func(f *FileOrigin) { f.Record = "01" },
		func(f *FileOrigin) { f.Version += "0" },
		func(f *FileOrigin) { f.Key = "x/1.csv" },
		func(f *FileOrigin) { f.Key = "x..1.csv" },
		func(f *FileOrigin) { f.Key = "table.csv.gz" },
		func(f *FileOrigin) { f.Metadata = "" },
		func(f *FileOrigin) { f.Checksum = "sha256:" + strings.Repeat("a", 64) },
		func(f *FileOrigin) { f.Checksum = "md5:" + sha },
	} {
		bad := file
		edit(&bad)
		if bad.Consistent(rights, sha, 1) {
			t.Error("inconsistent declaration accepted")
		}
	}
	if file.Consistent(rights, sha, 0) || file.Consistent(rights, sha, limit+1) || file.Consistent(rights, "", 1) {
		t.Error("unbounded or unidentified data")
	}
	for _, edit := range []func(*catalog.Rights){
		func(r *catalog.Rights) { r.Fetch = false },
		func(r *catalog.Rights) { r.Source = "Local" },
		func(r *catalog.Rights) { r.Version = "" },
	} {
		changed := rights
		edit(&changed)
		if file.Consistent(changed, sha, 1) {
			t.Error("acquisition rights missing")
		}
	}
}
