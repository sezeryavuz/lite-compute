// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json/jsontext"
	json "encoding/json/v2"
	"io"
	"math"
	"strconv"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Do the shape, size and depth checks first. Go maps decode all untyped
// numbers as float64. Keep the original frame until the scientific digest
// has been checked, including the distinction between 2 and 2.0.
func decodeWorker(q Request, frame []byte, out *Output) bool {
	if len(frame) > maxWorkerOutput || Decode(frame, out) != nil || !validOutput(q, *out) {
		return false
	}
	if q.Action != "stats" || out.Error != nil {
		return true
	}
	var raw struct {
		Result struct {
			Estimates jsontext.Value `json:"estimates"`
		} `json:"result"`
	}
	if json.Unmarshal(frame, &raw) != nil || raw.Result.Estimates.Kind() != '{' {
		return false
	}
	h := sha256.New()
	buf := bufio.NewWriter(h)
	d := jsontext.NewDecoder(bytes.NewReader(raw.Result.Estimates))
	if !estimateValue(d, buf) || buf.Flush() != nil {
		return false
	}
	_, err := d.ReadToken()
	return err == io.EOF && hex.EncodeToString(h.Sum(nil)) == out.Result.Hashes["core"]
}

func writeQuoted(w *bufio.Writer, s string) bool {
	b, err := jsontext.AppendQuote(nil, s)
	if err != nil {
		return false
	}
	_, err = w.Write(b)
	return err == nil
}

// The worker uses sorted Unicode scalar keys, compact JSON and a tagged
// big-endian IEEE 754 representation of each float. Walk the checked
// message directly to bound extra memory even for large estimate arrays.
func estimateValue(d *jsontext.Decoder, w *bufio.Writer) bool {
	token, err := d.ReadToken()
	if err != nil || d.StackDepth() > 16 {
		return false
	}
	switch token.Kind() {
	case '{', '[':
		open := token.Kind()
		close := jsontext.Kind(']')
		if open == '{' {
			close = '}'
		}
		w.WriteByte(byte(open))
		var prev string
		for i := 0; d.PeekKind() != close; i++ {
			if i > 0 {
				w.WriteByte(',')
			}
			if open == '{' {
				key, err := d.ReadToken()
				if err != nil || key.Kind() != '"' {
					return false
				}
				name := key.String()
				if i > 0 && name <= prev || !writeQuoted(w, name) {
					return false
				}
				prev = name
				w.WriteByte(':')
				// Only our encoder may introduce a numeric tag. A literal
				// object of that shape would have the same preimage as a
				// number. Keep ordinary groups and labels named f64 valid.
				if i == 0 && name == "f64" && d.PeekKind() == '"' {
					text, err := d.ReadToken()
					if err != nil {
						return false
					}
					s := text.String()
					if len(s) == 16 && strings.Trim(s, "0123456789abcdef") == "" && d.PeekKind() == '}' {
						return false
					}
					if !writeQuoted(w, s) {
						return false
					}
					continue
				}
			}
			if !estimateValue(d, w) {
				return false
			}
		}
		_, err = d.ReadToken()
		return err == nil && w.WriteByte(byte(close)) == nil
	case '"':
		return writeQuoted(w, token.String())
	case '0':
		raw := token.String()
		if !strings.ContainsAny(raw, ".eE") {
			// Integer quantiles may reach 2^53; the next integer isn't exact.
			n, err := strconv.ParseInt(raw, 10, 64)
			if err != nil || raw == "-0" || n < -(1<<53) || n > 1<<53 {
				return false
			}
			_, err = w.WriteString(raw)
			return err == nil
		}
		value, err := strconv.ParseFloat(raw, 64)
		if err != nil || math.IsInf(value, 0) || math.IsNaN(value) || value == 0 && raw != "0.0" && raw != "-0.0" {
			return false
		}
		var bits [8]byte
		binary.BigEndian.PutUint64(bits[:], math.Float64bits(value))
		var encoded [16]byte
		hex.Encode(encoded[:], bits[:])
		w.WriteString(`{"f64":"`)
		w.Write(encoded[:])
		_, err = w.WriteString(`"}`)
		return err == nil
	case 't', 'f', 'n':
		_, err = w.WriteString(token.String())
		return err == nil
	}
	return false
}
