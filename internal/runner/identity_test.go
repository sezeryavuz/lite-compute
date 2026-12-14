// SPDX-License-Identifier: Apache-2.0
package runner

import (
	"bytes"
	"fmt"
	"os"
	"strings"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func statsPacket(value, core string) []byte {
	hash := Sum(nil)
	return fmt.Appendf(nil, `{"result":{"counts":{"selected":2,"total":2,"used":2},"estimates":%s,"hashes":{"core":%q,"selected":%q,"used":%q}}}`, value, core, hash, hash)
}

func TestWorkerIdentities(t *testing.T) {
	raw, err := os.ReadFile("../../testdata/worker-cores.json")
	var vectors []struct {
		Input string `json:"input"`
		Core  string `json:"core"`
	}
	if err != nil || Decode(raw, &vectors) != nil || len(vectors) != 8 {
		t.Fatal("missing digest vectors")
	}
	req := Request{Action: "stats", Limits: Profiles["small"]}
	check := func(frame []byte) bool {
		var o Output
		return decodeWorker(req, frame, &o)
	}
	for i, v := range vectors {
		for j, candidate := range vectors {
			if check(statsPacket(v.Input, candidate.Core)) != (i == j) {
				t.Fatalf("unexpected outcome for estimate %d, digest %d", i, j)
			}
		}
	}
	for i, entry := range []struct{ input, key string }{
		{`{"value":2.0}`, vectors[0].Core},
		{`{"value":2.0,"value":2.0}`, vectors[1].Core},
		{`{"value":2.0,"extra":0}`, vectors[1].Core},
		{`{"value":1e-100000}`, vectors[3].Core},
		{`{"value":1e100000}`, vectors[3].Core},
		{`{"value":9007199254740993}`, Sum([]byte(`{"value":9007199254740993}`))},
		{`{"value":-9007199254740993}`, Sum([]byte(`{"value":-9007199254740993}`))},
		{`{"value":-0}`, Sum([]byte(`{"value":-0}`))},
		{`{"z":1,"a":2}`, Sum([]byte(`{"z":1,"a":2}`))},
		{`{"value":{"f64":"4000000000000000"}}`, vectors[1].Core},
		{`{"value":` + strings.Repeat("[", 18) + "1" + strings.Repeat("]", 18) + "}", Sum(nil)},
		{`{"value":2}`, strings.Repeat("f", 64)},
	} {
		if check(statsPacket(entry.input, entry.key)) {
			t.Errorf("invalid worker message %d was accepted", i)
		}
	}
	good := statsPacket(vectors[0].Input, vectors[0].Core)
	for _, frame := range [][]byte{good[:len(good)-1], append(bytes.Clone(good), '0'), append(bytes.Clone(good), bytes.Repeat([]byte{' '}, 4*MiB)...)} {
		if check(frame) {
			t.Fatal("accepted truncated, trailing or excessive input")
		}
	}
	for _, test := range []string{
		`{"groups":{"f64":{"n":7}}}`,
		`{"groups":{"f64":4}}`,
		`{"groups":{"f64":"float"}}`,
		`{"groups":{"f64":"4000000000000000","other":2}}`,
		`{"text":"f64"}`,
	} {
		if !check(statsPacket(test, Sum([]byte(test)))) {
			t.Error("ordinary label was interpreted as a numeric tag")
		}
	}
	errFrame := []byte(`{"error":{"code":"INSUFFICIENT","message":"Too few observations"}}`)
	if !check(errFrame) {
		t.Error("an error must not require a result digest")
	}
}
