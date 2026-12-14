// SPDX-License-Identifier: Apache-2.0
package api

import (
	"slices"
	"testing"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func TestMembershipByteOrder(t *testing.T) {
	// 3, 7 and 9 fall outside. Rows 2 and 10 are incomplete.
	selected := []int{1, 2, 4, 5, 6, 8, 10}
	used := []int{1, 4, 5, 6, 8}
	r := Result{Counts: Counts{Total: 10, Selected: 7, Used: 5},
		Hashes:     map[string]string{"selected": Digest(selected), "used": Digest(used)},
		Exclusions: Map{"outside": []any{3., 7., 9.}, "missing": []any{2., 10.}}}
	b := exactBits(&r)
	if !slices.Equal(b, []byte{0xbb, 2, 0xb9, 0}) || !validMembership(b, &r, true, false) {
		t.Fatal(b)
	}
	for _, bad := range [][]byte{nil, b[:3], {0xbb, 2, 0xb9, 128}, {0xbb, 2, 0xbd, 0}, {0xb9, 2, 0xb9, 0}, {0xbb, 2, 0xba, 0}} {
		if validMembership(bad, &r, true, false) {
			t.Fatalf("bad map accepted %x", bad)
		}
	}
	if !slices.Equal(bitPage(b[:2], 0, 7), selected) || !slices.Equal(bitPage(b[:2], 4, 2), []int{6, 8}) || len(bitPage(b[:2], 7, 1)) != 0 {
		t.Error("invalid offset")
	}
	r.Exclusions["missing"] = []any{3., 10.}
	if exactBits(&r) != nil {
		t.Error("overlap")
	}
}

func TestOrdinalDigests(t *testing.T) {
	// SHA-256 of the big endian uint64 values 1, 3.
	if got := orderedHash([]byte{5}, false); got != "3ed2b0611e97da9cfe87c83e7ed97c2dc38b94c45787cc566c9679487512b565" {
		t.Errorf("%s", got)
	}
	if got := orderedHash([]byte{5}, true); got != Digest([]int{1, 3}) {
		t.Error("exact array digest")
	}
}
