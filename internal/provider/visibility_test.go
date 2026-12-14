// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func openExample() (Map, Map, Map) {
	file := Map{"key": "table.csv", "size": len(sample), "checksum": "sha256:" + Sum([]byte(sample))}
	metadata := Map{"title": "Synthetic", "access_right": "open", "license": Map{"id": "CC0-1.0"}}
	return Map{"id": 1, "submitted": true, "status": "published", "doi": ExampleDOI, "metadata": metadata, "files": []Map{file}}, metadata, file
}
func TestMixedVisibility(t *testing.T) {
	for _, where := range []string{"record", "metadata", "attachment"} {
		for key, value := range (Map{"restricted": true, "is_public": false, "hidden": true, "deleted": true, "access_right": "embargoed", "visibility": "private", "access_status": "unknown", "withdrawn": true, "access": Map{"record": "public", "files": "restricted"}}) {
			record, meta, file := openExample()
			at := map[string]Map{"record": record, "metadata": meta, "attachment": file}
			at[where][key] = value
			got, f := project(Canon(record), Action{Op: "lookup", Record: "1"})
			if f == nil || got != nil {
				t.Errorf("visible %s with %s", where, key)
			}
		}
	}
	record, _, file := openExample()
	hidden := Map{"key": "withheld.csv", "size": 12, "checksum": "sha256:" + Sum(nil), "access_right": "closed"}
	record["files"] = []Map{hidden, file}
	got, f := project(Canon(Map{"hits": Map{"hits": []Map{record}}}), Action{Op: "search", Size: 10, Page: 1})
	if f != nil || bytes.Contains(Canon(got), []byte("withheld")) || !bytes.Contains(Canon(got), []byte("table.csv")) {
		t.Fatal("mixed access projection")
	}
}

func TestWithdrawalAtMetadataGuard(t *testing.T) {
	p, now := setup(t)
	id := ID()
	d := catalog.Dataset{ID: id, Title: "Synthetic", Rights: catalog.Rights{Fetch: true, Version: ExampleDOI, Source: "Zenodo", Process: true, Retain: true, License: "CC0-1.0"}}
	if _, err := p.st.DB.Exec("INSERT INTO datasets(id,doc,created,expires) VALUES(?,?,?,?)", id, Canon(d), Now(), 0); err != nil {
		t.Fatal(err)
	}
	calls := 0
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		calls++
		if r.URL.Path != "/api/records/1" {
			t.Fatal("requested bytes after withdrawal")
		}
		record, _, file := openExample()
		if calls == 2 {
			file["access_right"] = "restricted"
		}
		data := Canon(record)
		return &http.Response{StatusCode: 200, ContentLength: int64(len(data)), Header: http.Header{}, Body: io.NopCloser(bytes.NewReader(data))}, nil
	})
	lookup := Action{Op: "lookup", Record: "1"}
	view, _ := p.Preview("owner", lookup)
	out, _, f := p.Do(context.Background(), "owner", view["confirmation"].(string), lookup)
	if f != nil {
		t.Fatal(f)
	}
	item := out["record"].(Record)
	file := Action{Op: "file", Record: "1", Dataset: id, File: &item.Files[0], Metadata: item.Digest, DOI: item.DOI}
	view, f = p.Preview("owner", file)
	if f != nil {
		t.Fatal(f)
	}
	*now = now.Add(2 * time.Second)
	hold, err := p.st.ReserveWorker(file.File.ReviewBytes(), file.File.Format())
	if err != nil {
		t.Fatal(err)
	}
	defer hold.Release()
	_, o, f := p.Dispatch(context.Background(), "owner", "", view["confirmation"].(string), file, hold)
	if f == nil || f.Code != "METADATA" || o != nil || calls != 2 {
		t.Fatal("missing visibility refusal", f)
	}
	u := p.Status("owner")["usage"].(usage)
	if u.Files != 0 || u.Metadata != 2 || u.Bytes != 0 || u.Pending != 0 {
		t.Fatal("wrong debit")
	}
}
func TestPrefixConfusion(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "data")
	for _, input := range []string{"[{\"a\":1,\"b\":2}]", "{\"a\":1,\"b\":2}\n", "PAR1,x\n", "PK\x03\x04,x\n"} {
		if os.WriteFile(path, []byte(input), 0600) != nil {
			t.Fatal("fixture")
		}
		if matches(path, "data.csv") {
			t.Errorf("misleading comma")
		}
	}
}

func TestDeclaredMedia(t *testing.T) {
	for key, media := range map[string]string{"": "application/json", "table.csv": "text/csv; charset=UTF-8", "a.tsv": "text/tab-separated-values", "a.parquet": "application/vnd.apache.parquet", "a.jsonl": "application/x-ndjson", "a.json": "application/json"} {
		h := http.Header{}
		var file *File
		if key != "" {
			file = &File{Key: key}
		}
		h.Set("Content-Type", media)
		if !compatibleMedia(h, file) {
			t.Error(key)
		}
		h.Add("Content-Type", media)
		if compatibleMedia(h, file) {
			t.Fatal("ambiguous media")
		}
		for _, typ := range []string{"application/zip", "text/html", "text/csv; charset=utf-16", "application/xml"} {
			h.Set("Content-Type", typ)
			if compatibleMedia(h, file) {
				t.Error("media mismatch")
			}
		}
		h.Set("Content-Type", media)
		h.Set("Content-Range", "bytes 1-4/17")
		if compatibleMedia(h, file) {
			t.Fatal("partial response")
		}
	}
	p, _ := setup(t)
	p.wire = wireFunc(func(r *http.Request) (*http.Response, error) {
		h := http.Header{}
		h.Set("Content-Type", "application/json")
		return &http.Response{StatusCode: 200, ContentLength: int64(len(sample)), Header: h, Body: io.NopCloser(bytes.NewReader([]byte(sample)))}, nil
	})
	hold, e := p.st.ReserveUpload(MiB)
	if e != nil {
		t.Fatal(e)
	}
	defer hold.Release()
	a := Action{Op: "file", File: &File{Key: "file.csv", Checksum: "sha256:" + Sum([]byte(sample)), Size: int64(len(sample))}, Dataset: ID(), Record: "1", Metadata: Sum(nil), DOI: ExampleDOI}
	_, obj, f := p.send(context.Background(), p.current.generation, a, hold)
	if f == nil || f.Code != "RESPONSE" || obj != nil {
		t.Fatal("wrong file media")
	}
	u := p.Status("owner")["usage"].(usage)
	if u.Files != 1 || u.Bytes != 0 || u.Pending != 0 {
		t.Fatal("wrong attempt charge")
	}
}

func TestReviewRequiresExplicitVisibility(t *testing.T) {
	for _, key := range []string{"access_right", "access", "visibility", "hidden", "withdrawn", "is_public", "public", "status"} {
		record, _, file := openExample()
		file[key] = nil
		if _, f := project(Canon(record), Action{Op: "lookup", Record: "1"}); f == nil {
			t.Errorf("accepted explicit null for %s", key)
		}
	}
	record, _, file := openExample()
	record["files"] = []Map{file, {"key": file["key"], "hidden": true}}
	if _, f := project(Canon(record), Action{Op: "lookup", Record: "1"}); f == nil {
		t.Error("duplicate key")
	}
	var absent *File
	if absent.Format() != "" || (&File{Key: "data.csv"}).Format() != "" {
		t.Error("invalid file")
	}
}

func TestTransferAccessThroughPublication(t *testing.T) {
	p, now := setup(t)
	ctx := context.Background()
	epoch := p.current.generation
	if p.BeginTransfer(ctx, "guest", "") != nil || p.BeginTransfer(ctx, "guest", ID()) != nil {
		t.Fatal("missing or stale delegation")
	}
	owner := p.BeginTransfer(ctx, "owner", "")
	transfer := p.BeginTransfer(ctx, "guest", epoch)
	if owner == nil || transfer == nil {
		t.Fatal("missing transfer")
	}
	defer transfer.Close()
	defer owner.Close()
	count := 0
	save := func() bool { count++; return true }
	if !owner.Publish(save) || count != 1 {
		t.Fatal("owner publication")
	}
	p.Disconnect("owner")
	select {
	case <-transfer.Context().Done():
	case <-time.After(time.Second):
		t.Fatal("orphaned reader")
	}
	if _, f := p.Connect("owner", now.Unix()+2, "", nil); f != nil {
		t.Fatal(f)
	}
	if transfer.Publish(save) || count != 1 {
		t.Fatal("reconnection revived transfer")
	}
	transfer.Reject()
	if p.Status("owner")["lastCode"] != "" {
		t.Fatal("new connection inherited a stale failure")
	}
	current := p.BeginTransfer(ctx, "owner", "")
	defer current.Close()
	*now = now.Add(3 * time.Second)
	if current.Publish(save) || count != 1 {
		t.Fatal("expired during inspection")
	}
}

func TestTransferStopsOnCancellationAndRotation(t *testing.T) {
	p, now := setup(t)
	ctx, cancel := context.WithCancel(context.Background())
	transfer := p.BeginTransfer(ctx, "owner", "")
	defer transfer.Close()
	cancel()
	save := func() bool { t.Fatal("publication after cancellation"); return true }
	if p.BeginTransfer(ctx, "owner", "") != nil || transfer.Publish(save) {
		t.Fatal("cancelled parent")
	}
	ctx = context.Background()
	transfer = p.BeginTransfer(ctx, "owner", "")
	defer transfer.Close()
	if _, f := p.Connect("owner", now.Unix()+100, "", []byte(ID())); f != nil {
		t.Fatal(f)
	}
	if transfer.Publish(save) || p.BeginTransfer(ctx, "owner", "") != nil {
		t.Fatal("credential-bound file")
	}
}
