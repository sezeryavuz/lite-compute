// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"os"
	"testing"
)

func TestStagedPages(t *testing.T) {
	file, err := os.CreateTemp(t.TempDir(), "staged-")
	require(t, err)
	defer file.Close()
	require(t, file.Truncate(3*stageWindow+17))
	var pages stagedPages
	for _, step := range []struct {
		n, through int64
	}{
		{stageWindow - 1, 0},
		{1, stageWindow},
		{17, stageWindow},
		{2 * stageWindow, 3 * stageWindow},
	} {
		require(t, pages.written(file, int(step.n)))
		if pages.through != step.through {
			t.Fatalf("synced %d, expected %d", pages.through, step.through)
		}
	}
	require(t, file.Close())
	if pages.written(file, int(stageWindow)) != ErrStorage || pages.through != 3*stageWindow {
		t.Fatal("write-back failure did not stop staging")
	}
}
