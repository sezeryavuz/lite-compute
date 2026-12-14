// SPDX-License-Identifier: Apache-2.0
package runner

import (
	. "github.com/sezeryavuz/lite-compute/internal/model"
	"slices"
	"strings"
	"testing"
)

func TestBLASObservation(t *testing.T) {
	const a = "Core: Haswell\n"
	const b = "Core: SkylakeX\n"
	const unknown = "Core: PrivateTestValue\n"
	for _, tc := range []struct {
		data string
		want []string
	}{
		{a + a, []string{"Haswell", "Haswell"}},
		{a + "Core: NeoverseN1\n", nil},
		{b + a, []string{"SkylakeX", "Haswell"}},
		{"Core: neoversen1\nCore: NEOVERSEN1\n", []string{"NeoverseN1", "NeoverseN1"}},
		{"", nil}, {a, nil}, {a + b + a, nil}, {a + b + "detail", nil}, {a + unknown, nil}, {unknown + a, nil},
		{a + a + "\n", nil}, {"\n" + a + b, nil}, {"core: SkylakeX\n" + a, nil}, {"Core:  SkylakeX\n" + a, nil},
		{"Core: Katmai\n" + a, nil}, {a + "Core: Haswell\x00\n", nil}, {a + "Core: Haswell\r\n", nil},
		{a + strings.TrimSuffix(b, "\n"), nil}, {a + "Core: Haswell PrivateTestValue\n", nil},
		{strings.Repeat("x", 96) + b + a, nil},
	} {
		for i := 0; i <= len(tc.data); i++ {
			tr := blasTrace{arch: "amd64"}
			if strings.Contains(tc.data, "NEOVERSEN1") {
				tr.arch = "arm64"
			}
			for _, chunk := range []string{tc.data[:i], tc.data[i:]} {
				n, err := tr.Write([]byte(chunk))
				if n != len(chunk) || err != nil {
					t.Fatal("worker pipe must always drain")
				}
			}
			got := tr.observation()
			if got == nil || !slices.Equal(got, tc.want) {
				t.Fatalf("unexpected report at split %d", i)
			}
			if tr != (blasTrace{}) {
				t.Fatal("observation retained worker bytes")
			}
		}
	}
	// The status pipe is a distinct boundary from the calculation response.
	for _, key := range []string{"blasTargets", "BLASTargets", "openblas"} {
		var out Output
		if Decode(Canon(Map{key: []string{"Haswell", "Haswell"}}), &out) == nil {
			t.Fatal("worker JSON supplied target names")
		}
	}
}
func TestBLASBoundedInput(t *testing.T) {
	var tr blasTrace
	data := []byte(strings.Repeat("s", 16384))
	for range 500 {
		n, err := tr.Write(data)
		if err != nil || n != len(data) {
			t.Fatal("incomplete drain")
		}
	}
	if len(tr.observation()) != 0 || tr != (blasTrace{}) {
		t.Fatal("retained unexpected stderr")
	}
}
