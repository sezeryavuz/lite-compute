// SPDX-License-Identifier: Apache-2.0
package exact

import (
	"fmt"
	"io"
	"strings"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

func numeral(n int64) any {
	if n == absent {
		return nil
	}
	sign := ""
	if n < 0 {
		sign = "-"
		n = -n
	}
	s := fmt.Sprintf("%s%d.%06d", sign, n/million, n%million)
	return strings.TrimSuffix(strings.TrimRight(s, "0"), ".")
}

func RecordsPage(q Request, r io.Reader) Output {
	d, _, f := parse(r, q.Schema)
	if f != nil {
		return Output{Error: f}
	}
	w := q.Window
	if w == nil || w.Total != len(d.rows) || w.Offset < 0 || w.Limit < 1 || w.Limit > 200 {
		return Output{Error: Fail("WINDOW", "Review record range.")}
	}
	page := &Records{}
	for i := w.Offset; i < len(d.rows) && i-w.Offset < w.Limit; i++ {
		row := Observation{Ordinal: i + 1, Span: []int{i + 2, i + 2}}
		for _, v := range d.rows[i] {
			row.Values = append(row.Values, numeral(v))
		}
		page.Items = append(page.Items, row)
	}
	return Output{Records: page}
}
