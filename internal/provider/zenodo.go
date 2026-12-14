// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"bytes"
	"crypto/md5" // Zenodo compatibility only. Every stored file also receives SHA-256.
	"crypto/sha256"
	"encoding/hex"
	"encoding/json/jsontext"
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

// ValidRecordID reports whether id is a canonical public record number.
// Search in a private library uses the same grammar as an online preview.
func ValidRecordID(id string) bool { return number.MatchString(id) }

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
		if !ValidRecordID(a.Record) {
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
	visibility
	Right     jsontext.Value `json:"access_right"`
	ID        int64          `json:"id"`
	DOI       string         `json:"doi"`
	Status    string         `json:"status"`
	Submitted bool           `json:"submitted"`
	Metadata  struct {
		visibility
		Access  string `json:"access_right"`
		Title   string `json:"title"`
		DOI     string `json:"doi"`
		License struct {
			ID string `json:"id"`
		} `json:"license"`
	} `json:"metadata"`
	Files []attachment `json:"files"`
}

func (w wireRecord) safe() (Record, bool) {
	m := w.Metadata
	if w.DOI == "" {
		w.DOI = m.DOI
	}
	if !w.visible() || !m.visible() || !publicWord(w.Right) || strings.TrimSpace(m.Title) == "" || w.ID <= 0 || !ValidRecordID(strconv.FormatInt(w.ID, 10)) || !w.Submitted || w.Status != "published" || m.Access != "open" || !doi.MatchString(w.DOI) ||
		m.DOI != "" && m.DOI != w.DOI || len(m.Title) > 512 || strings.Contains(m.Title, "@") ||
		strings.IndexFunc(m.Title, unicode.IsControl) >= 0 || !filename.MatchString(m.License.ID) {
		return Record{}, false
	}
	r := Record{ID: strconv.FormatInt(w.ID, 10), Title: m.Title, License: m.License.ID, DOI: w.DOI}
	seen := map[string]bool{}
	for _, f := range w.Files {
		if seen[f.Key] {
			return Record{}, false
		}
		seen[f.Key] = true
		if f.eligible() {
			r.Files = append(r.Files, f.File)
		}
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
	if json.Unmarshal(b, &page) != nil || page.Hits.Hits == nil || len(page.Hits.Hits) > a.Size {
		return nil, bad
	}
	// Check identity before filtering. A hidden duplicate can contradict
	// the public copy, and only one review can be bound to a record ID.
	rows := make([]Record, 0, len(page.Hits.Hits))
	seen := make(map[int64]bool, len(page.Hits.Hits))
	for _, hit := range page.Hits.Hits {
		if !ValidRecordID(strconv.FormatInt(hit.ID, 10)) || seen[hit.ID] {
			return nil, bad
		}
		seen[hit.ID] = true
		if r, ok := hit.safe(); ok {
			rows = append(rows, r)
		}
	}
	response := Map{"results": rows, "page": a.Page, "searchId": a.Search, "providerRemaining": "unknown", "cacheAgeSeconds": 0}
	if page.Links.Next != "" && a.Page < 100 {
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
	if len(b) == 4096 {
		// The prefix may end in the middle of a valid scalar. Drop only
		// that partial character and let the worker check the actual file.
		start := len(b) - 1
		for start > len(b)-4 && !utf8.RuneStart(b[start]) {
			start--
		}
		if !utf8.FullRune(b[start:]) {
			b = b[:start]
		}
	}
	b = bytes.TrimSpace(bytes.TrimPrefix(b, []byte{0xef, 0xbb, 0xbf}))
	for _, magic := range [][]byte{[]byte("PAR1"), []byte("PK\x03\x04"), []byte("BZh"), {0x1f, 0x8b}, {0xfd, 0x37, 0x7a}} {
		if bytes.HasPrefix(b, magic) {
			return false
		}
	}
	if len(b) == 0 || bytes.IndexByte(b, 0) >= 0 || !utf8.Valid(b) || b[0] == '<' {
		return false
	}
	switch filepath.Ext(key) {
	case ".json":
		return b[0] == '['
	case ".jsonl":
		return b[0] == '{'
	case ".csv", ".tsv":
		if b[0] == '{' || b[0] == '[' {
			return false
		}
		separator := byte(',')
		if filepath.Ext(key) == ".tsv" {
			separator = '\t'
		}
		return bytes.IndexByte(b, separator) >= 0
	}
	return false
}

// fixture is deliberately incapable of network I/O. It exercises the same
// request builder, response projection, integrity checks and ledger.
type fixture struct{}

const ExampleDOI = "10.0000/example.1"
const sample = "key,reading\n001,8\n002,9\n"

func (fixture) RoundTrip(r *http.Request) (*http.Response, error) {
	id, doi, body := 1, ExampleDOI, sample
	if r.URL.Path == "/api/records/2" || strings.HasPrefix(r.URL.Path, "/api/records/2/") {
		// A complete file whose advertised hash is correct, but whose
		// duplicate headers are ambiguous to the isolated CSV reader.
		id, doi, body = 2, "10.0000/example.2", "first,first\n1,2\n"
	}
	file := File{Key: "example.csv", Size: int64(len(body)), Checksum: "sha256:" + Sum([]byte(body))}
	rec := Map{"id": id, "doi": doi, "submitted": true, "status": "published", "metadata": Map{"title": "Synthetic measurements", "access_right": "open", "license": Map{"id": "CC0-1.0"}}, "files": []File{file}}
	b := Canon(rec)
	switch {
	case r.URL.Path == "/api/records":
		b = Canon(Map{"hits": Map{"hits": []Map{rec}}, "links": Map{"next": "ignored"}})
	case strings.HasSuffix(r.URL.Path, "/content"):
		b = []byte(body)
	}
	return &http.Response{StatusCode: 200, Header: http.Header{}, Body: io.NopCloser(bytes.NewReader(b)), ContentLength: int64(len(b))}, nil
}
