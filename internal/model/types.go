// SPDX-License-Identifier: Apache-2.0
package model

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json/jsontext"
	json "encoding/json/v2"
	"errors"
	"fmt"
	"io"
	"time"
)

const MiB = 1 << 20

// Integers in the catalogue and configuration must round-trip through
// both canonical JSON and browser number fields.
const MaxJSONInteger = 1<<53 - 1

type Map = map[string]any

func ID() string          { return rand.Text() }
func Sum(b []byte) string { return fmt.Sprintf("%x", sha256.Sum256(b)) }
func Hash(r io.Reader) (string, int64, error) {
	h := sha256.New()
	n, e := io.Copy(h, r)
	return hex.EncodeToString(h.Sum(nil)), n, e
}
func Canon(v any) []byte {
	b, e := json.Marshal(v)
	if e != nil {
		panic(e)
	}
	c := jsontext.Value(b)
	if e = c.Canonicalize(); e != nil {
		panic(e)
	}
	return c
}
func Digest(v any) string { return Sum(Canon(v)) }
func Decode(b []byte, v any, options ...json.Options) error {
	d := jsontext.NewDecoder(bytes.NewReader(b))
	for {
		_, e := d.ReadToken()
		if e == io.EOF {
			break
		}
		if e != nil || d.StackDepth() > 16 {
			return errors.New("invalid JSON")
		}
	}
	return json.Unmarshal(b, v, append(options, json.RejectUnknownMembers(true))...)
}

// DecodeOptions rejects nulls before a scalar decoder can turn one into
// an explicit zero. The typed pass checks field names, kinds and ranges.
func DecodeOptions(b []byte, dst any, minimum int) bool {
	var entries Map
	if Decode(b, &entries) != nil || entries == nil || len(entries) < minimum {
		return false
	}
	for _, v := range entries {
		if v == nil {
			return false
		}
	}
	return Decode(b, dst) == nil
}

func Now() int64 { return time.Now().Unix() }

type Fault struct {
	Code      string `json:"code"`
	Message   string `json:"message"`
	Column    string `json:"column,omitempty"`
	Records   []int  `json:"records,omitempty"`
	Retryable bool   `json:"retryable"`
}

func (f *Fault) Error() string     { return f.Code }
func Fail(code, msg string) *Fault { return &Fault{Code: code, Message: msg} }

type Column struct {
	ID          string            `json:"id"`
	Name        string            `json:"name"`
	Type        string            `json:"type"`
	Unit        string            `json:"unit,omitempty"`
	NullReasons map[string]string `json:"nullReasons,omitempty"`
	Nulls       []string          `json:"nulls,omitempty"`
	Levels      []string          `json:"levels,omitempty"`
	Reference   string            `json:"reference,omitempty"`
	Format      string            `json:"format,omitempty"`
	Scale       int               `json:"scale,omitzero"`
}

func KnownReader(format string) bool {
	switch format {
	case "csv@1.0.0", "csv", "tsv", "json", "jsonl", "parquet":
		return true
	}
	return false
}

type Schema struct {
	Format      string   `json:"format"`
	Columns     []Column `json:"columns"`
	MissingKeys bool     `json:"missingKeys,omitzero"`
	FloatReview bool     `json:"floatReview,omitzero"`
}
type Table struct {
	Schema  Schema  `json:"schema"`
	Rows    int     `json:"rows"`
	Sample  [][]any `json:"sample"`
	Typed   string  `json:"typed"`
	Quality Map     `json:"quality"`
}
type Request struct {
	Window *Window `json:"window,omitempty"`
	Action string  `json:"action"`
	Schema Schema  `json:"schema"`
	Right  *Schema `json:"right,omitempty"`
	Recipe Map     `json:"recipe"`
	Limits Limits  `json:"limits"`
}
type Counts struct {
	Total    int `json:"total"`
	Selected int `json:"selected"`
	Used     int `json:"used"`
}
type Result struct {
	Counts      Counts            `json:"counts"`
	Hashes      map[string]string `json:"hashes"`
	Exclusions  Map               `json:"exclusions"`
	Estimates   Map               `json:"estimates"`
	Warnings    []string          `json:"warnings"`
	Diagnostics []Map             `json:"diagnostics"`
}
type Inspection struct {
	Proposal Schema  `json:"proposal"`
	Sample   [][]any `json:"sample"`
	Quality  Map     `json:"quality"`
}
type Output struct {
	BLASTargets []string    `json:"-"` // Coordinator observation, never part of worker JSON.
	Records     *Records    `json:"records,omitempty"`
	Inspection  *Inspection `json:"inspection,omitempty"`
	Comparison  Map         `json:"comparison,omitempty"`
	Error       *Fault      `json:"error,omitempty"`
	Table       *Table      `json:"table,omitempty"`
	Result      *Result     `json:"result,omitempty"`
}
type Limits struct {
	Profile    string `json:"profile"`
	Source     int64  `json:"source"`
	Expanded   int64  `json:"expanded"`
	Rows       int    `json:"rows"`
	Columns    int    `json:"columns"`
	Saved      int64  `json:"saved"`
	Reserve    int64  `json:"reserve"`
	Scratch    int64  `json:"scratch"`
	Buffer     int    `json:"buffer"`
	Slots      int    `json:"slots"`
	Queue      int    `json:"queue"`
	Deadline   int    `json:"deadline"`
	Versions   int    `json:"versions"`
	Attempts   int    `json:"attempts"`
	V          int    `json:"v"`
	X          int    `json:"x"`
	Cells      int    `json:"cells"`
	DraftHours int    `json:"draftHours"`
	LogHours   int    `json:"logHours"`
	CacheMiB   int    `json:"cacheMiB"`
}

var Profiles = map[string]Limits{
	"laptop": {"laptop", 512 * MiB, 2048 * MiB, 2000000, 256, 10240 * MiB, 1024 * MiB, 1024 * MiB, 192, 2, 8, 120, 1000, 10000, 250000, 200000, 2000000, 24, 336, 0},
	"small":  {"small", 128 * MiB, 512 * MiB, 500000, 128, 1024 * MiB, 512 * MiB, 512 * MiB, 192, 1, 4, 90, 250, 2500, 150000, 125000, 1000000, 6, 72, 16},
	"large":  {"large", 8192 * MiB, 32768 * MiB, 20000000, 1024, 204800 * MiB, 10240 * MiB, 8192 * MiB, 768, 4, 32, 600, 20000, 200000, 1000000, 500000, 8000000, 24, 336, 0},
}
