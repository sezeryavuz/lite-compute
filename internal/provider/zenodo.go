// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"crypto/md5" // Zenodo compatibility only. Every stored file also receives SHA-256.
	"crypto/sha256"
	"encoding/hex"
	json "encoding/json/v2"
	"hash"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"

	"github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Optional contact goes into a single User-Agent comment. Accept only
// a bounded mailbox with a public-style DNS name and no header syntax.
var mailbox = regexp.MustCompile("^[a-zA-Z0-9]([a-zA-Z0-9_.+-]{0,62}[a-zA-Z0-9])?@([a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?[.])+[a-zA-Z]{2,63}$")
var number = regexp.MustCompile("^[1-9][0-9]{0,17}$")
var filename = regexp.MustCompile("^[A-Za-z0-9_][A-Za-z0-9 ._-]{0,199}$")
var checksum = regexp.MustCompile("^(md5:[a-f0-9]{32}|sha256:[a-f0-9]{64})$")
var doi = regexp.MustCompile("^10[.][0-9]{4,9}/[a-zA-Z0-9_.-]{1,128}$")
var keywords = regexp.MustCompile(`^[\p{L}\p{N} ]{1,160}$`)

type File struct {
	Key      string `json:"key"`
	Size     int64  `json:"size"`
	Checksum string `json:"checksum"`
}

func (f File) valid() bool {
	return f.Size > 0 && f.Size <= 128*MiB && filename.MatchString(f.Key) && !strings.Contains(f.Key, "..") && checksum.MatchString(f.Checksum) &&
		slices.Contains([]string{".csv", ".tsv", ".json", ".jsonl", ".parquet"}, filepath.Ext(f.Key))
}

type Record struct {
	ID      string `json:"recordId"`
	Title   string `json:"title"`
	DOI     string `json:"versionDoi"`
	License string `json:"license"`
	Files   []File `json:"files"`
	Digest  string `json:"metadataDigest"`
}

func endpoint(a Action, l Allowance) (*url.URL, *Fault) {
	u := &url.URL{Scheme: "https", Host: "zenodo.org", Path: "/api/records"}
	bad := Fail("ROUTE", "Check operation, plain search words and version identifiers.")
	if a.Identify != (a.Contact != "") || a.Identify && (a.Op != "search" || len(a.Contact) > 254 || !mailbox.MatchString(a.Contact) || strings.Contains(a.Contact, "..")) {
		return nil, Fail("CONTACT", "Choose a single public contact for this search or leave both contact fields empty.")
	}
	if a.Op != "file" && (a.File != nil || a.Metadata != "" || a.Dataset != "" || a.DOI != "") {
		return nil, bad
	}
	if a.Op != "search" && (a.Page != 0 || a.Size != 0 || a.Term != "") {
		return nil, bad
	}
	switch a.Op {
	case "test":
		if a.Record != "" || a.Search != "" {
			return nil, bad
		}
		u.Path += "/1319069"
	case "search":
		if !keywords.MatchString(a.Term) || strings.TrimSpace(a.Term) == "" || a.Size < 1 || a.Size > l.Page || a.Page < 1 || a.Page > 100 || a.Record != "" {
			return nil, bad
		}
		words := strings.Fields(a.Term)
		for i, w := range words {
			words[i] = strconv.Quote(w)
		}
		u.RawQuery = url.Values{"q": {strings.Join(words, " ")}, "page": {strconv.Itoa(a.Page)}, "size": {strconv.Itoa(a.Size)}, "access_right": {"open"}}.Encode()
	case "lookup", "file":
		if !number.MatchString(a.Record) {
			return nil, bad
		}
		u.Path += "/" + a.Record
		if a.Op == "file" {
			if a.File == nil || !a.File.valid() || !doi.MatchString(a.DOI) || len(a.Metadata) != 64 || len(a.Dataset) != 26 {
				return nil, bad
			}
			u.Path += "/files/" + a.File.Key + "/content"
		}
	default:
		return nil, bad
	}
	return u, nil
}

type wireRecord struct {
	ID        int64  `json:"id"`
	DOI       string `json:"doi"`
	Status    string `json:"status"`
	Submitted bool   `json:"submitted"`
	Metadata  struct {
		Access  string `json:"access_right"`
		Title   string `json:"title"`
		DOI     string `json:"doi"`
		License struct {
			ID string `json:"id"`
		} `json:"license"`
	} `json:"metadata"`
	Files []File `json:"files"`
}

func (w wireRecord) safe() (Record, bool) {
	m := w.Metadata
	if w.DOI == "" {
		w.DOI = m.DOI
	}
	if w.ID <= 0 || !w.Submitted || w.Status != "published" || m.Access != "open" || !doi.MatchString(w.DOI) ||
		m.DOI != "" && m.DOI != w.DOI || len(m.Title) > 512 || strings.Contains(m.Title, "@") ||
		strings.IndexFunc(m.Title, unicode.IsControl) >= 0 || !filename.MatchString(m.License.ID) {
		return Record{}, false
	}
	r := Record{ID: strconv.FormatInt(w.ID, 10), Title: m.Title, License: m.License.ID, DOI: w.DOI}
	seen := map[string]bool{}
	for _, f := range w.Files {
		if !f.valid() {
			continue
		}
		if seen[f.Key] {
			return Record{}, false
		}
		seen[f.Key] = true
		r.Files = append(r.Files, f)
	}
	if len(r.Files) == 0 || len(r.Files) > 100 {
		return Record{}, false
	}
	r.Digest = Digest(r)
	return r, true
}
func project(b []byte, a Action) (Map, *Fault) {
	bad := Fail("METADATA", "Only published, open records with eligible files are available.")
	if a.Op == "lookup" {
		var w wireRecord
		if json.Unmarshal(b, &w) != nil {
			return nil, bad
		}
		r, ok := w.safe()
		if !ok || r.ID != a.Record {
			return nil, bad
		}
		return Map{"record": r}, nil
	}
	var page struct {
		Hits struct {
			Hits []wireRecord `json:"hits"`
		} `json:"hits"`
		Links struct {
			Next string `json:"next"`
		} `json:"links"`
	}
	if json.Unmarshal(b, &page) != nil || len(page.Hits.Hits) > a.Size {
		return nil, bad
	}
	var rows []Record
	for _, hit := range page.Hits.Hits {
		if r, ok := hit.safe(); ok {
			rows = append(rows, r)
		}
	}
	response := Map{"results": rows, "page": a.Page, "searchId": a.Search, "providerRemaining": "unknown", "cacheAgeSeconds": 0}
	if page.Links.Next != "" {
		response["nextPage"] = a.Page + 1
	}
	return response, nil
}

func receive(st *catalog.Store, hold *catalog.Reservation, r io.Reader, f File) (catalog.Object, int64, *Fault) {
	var h hash.Hash = sha256.New()
	if strings.HasPrefix(f.Checksum, "md5:") {
		h = md5.New()
	}
	lr := &io.LimitedReader{R: r, N: f.Size}
	o, e := hold.Save(io.TeeReader(lr, h), f.Size)
	n := f.Size - lr.N
	if e != nil {
		return catalog.Object{}, n, Fail("TRANSFER", "Transfer interrupted.")
	}
	if n != f.Size || !strings.HasSuffix(f.Checksum, hex.EncodeToString(h.Sum(nil))) || !matches(st.Path(o), f.Key) {
		os.Remove(st.Path(o))
		return catalog.Object{}, n, Fail("INTEGRITY", "Verify the advertised file type, size and checksum.")
	}
	return o, n, nil
}
func matches(path, key string) bool {
	f, e := os.Open(path)
	if e != nil {
		return false
	}
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, 4096))
	if e != nil {
		return false
	}
	if strings.HasSuffix(key, ".parquet") {
		return bytes.HasPrefix(b, []byte("PAR1"))
	}
	b = bytes.TrimSpace(bytes.TrimPrefix(b, []byte{0xef, 0xbb, 0xbf}))
	if len(b) == 0 || bytes.IndexByte(b, 0) >= 0 || !utf8.Valid(b) || b[0] == '<' {
		return false
	}
	switch filepath.Ext(key) {
	case ".json":
		return b[0] == '['
	case ".jsonl":
		return b[0] == '{'
	case ".csv":
		return bytes.Contains(b, []byte(","))
	case ".tsv":
		return bytes.Contains(b, []byte("\t"))
	}
	return false
}

// fixture is deliberately incapable of network I/O. It exercises the same
// request builder, response projection, integrity checks and ledger.
type fixture struct{}

const ExampleDOI = "10.0000/example.1"
const sample = "key,reading\n001,8\n002,9\n"

func (fixture) RoundTrip(r *http.Request) (*http.Response, error) {
	file := File{Key: "example.csv", Size: int64(len(sample)), Checksum: "sha256:" + Sum([]byte(sample))}
	rec := Map{"id": 1, "doi": ExampleDOI, "submitted": true, "status": "published", "metadata": Map{"title": "Synthetic measurements", "access_right": "open", "license": Map{"id": "CC0-1.0"}}, "files": []File{file}}
	b := Canon(rec)
	switch {
	case r.URL.Path == "/api/records":
		b = Canon(Map{"hits": Map{"hits": []Map{rec}}, "links": Map{"next": "ignored"}})
	case strings.HasSuffix(r.URL.Path, "/content"):
		b = []byte(sample)
	}
	return &http.Response{StatusCode: 200, Header: http.Header{}, Body: io.NopCloser(bytes.NewReader(b)), ContentLength: int64(len(b))}, nil
}
