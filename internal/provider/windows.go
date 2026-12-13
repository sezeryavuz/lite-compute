// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"database/sql"
	"fmt"
	"net/http"
	"strconv"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// Header feedback can only reduce capacity. Track it separately from the
// rolling installation windows. Never turn an unknown provider day into a
// claimed quota. Treat ambiguous feedback as shared by the whole origin.
type feedback struct {
	Known     bool  `json:"known"`
	Remaining int   `json:"remaining"`
	PerMinute int   `json:"perMinute"`
	Until     int64 `json:"untilMs"`
}

func observed(q query, provider string, now int64) (feedback, error) {
	var data []byte
	var f feedback
	e := q.QueryRow("SELECT value FROM settings WHERE key=?", "feedback:"+provider).Scan(&data)
	if e == sql.ErrNoRows {
		return f, nil
	}
	if e != nil || !DecodeOptions(data, &f, 4) || f.Remaining < 0 || f.PerMinute < 0 || f.Until <= 0 ||
		f.Remaining >= 1<<31 || f.PerMinute >= 1<<31 || !f.Known && (f.Remaining != 0 || f.PerMinute == 0) {
		return f, fmt.Errorf("invalid window")
	}
	if f.Until <= now {
		return feedback{}, nil
	}
	return f, nil
}
func storeFeedback(tx *sql.Tx, provider string, f feedback) error {
	_, e := tx.Exec("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", "feedback:"+provider, Canon(f))
	return e
}

// An intermediary can forward more than one copy of a rate header.
// Observe the lowest allowance and the latest known release. A malformed
// allowance is not permission to keep the previous positive balance.
func lowerHint(h http.Header, name string) (int, bool) {
	values := h.Values(name)
	if len(values) == 0 {
		return 0, false
	}
	low := (1 << 31) - 1
	for _, v := range values {
		n, err := strconv.ParseUint(v, 10, 31)
		if err != nil {
			return 0, true
		}
		low = min(low, int(n))
	}
	return low, true
}

// Preserve very long valid delays even if they cannot be represented by
// a native duration or by a JSON integer. Saturate at the last millisecond
// with a four-digit year and keep validating every byte of the field.
const lastReset int64 = 253402300799999

func headerTime(field string, base int64) (int64, bool) {
	if field == "" {
		return 0, false
	}
	var seconds int64
	for i := range len(field) {
		if field[i] < '0' || field[i] > '9' {
			return 0, false
		}
		seconds = min(lastReset/1000+1, seconds*10+int64(field[i]-'0'))
	}
	return min(lastReset, base+seconds*1000), true
}

func latestReset(h http.Header, now int64) (next int64, invalid bool) {
	for _, v := range h.Values("X-RateLimit-Reset") {
		if stamp, ok := headerTime(v, 0); ok && stamp > now {
			next = max(next, stamp)
		} else {
			invalid = true
		}
	}
	return next, invalid
}

func observe(tx *sql.Tx, provider string, h http.Header, now int64) error {
	remaining, hasBalance := lowerHint(h, "X-RateLimit-Remaining")
	limit, hasLimit := lowerHint(h, "X-RateLimit-Limit")
	reset, badReset := latestReset(h, now)
	if !hasBalance && !hasLimit && reset == 0 && !badReset {
		return nil
	}
	f, e := observed(tx, provider, now)
	if e != nil || !hasBalance && !hasLimit && f.Until == 0 {
		return e
	}
	if reset == 0 || badReset {
		reset = max(reset, now+hour+1000)
	}
	// Headers don't identify which overlapping bucket they describe. Even
	// a higher allowance or a reset alone can extend the binding window.
	f.Until = max(f.Until, reset)
	if hasBalance && (!f.Known || remaining < f.Remaining) {
		f.Remaining = remaining
		f.Known = true
	}
	if hasLimit && limit == 0 {
		f.Known = true
		f.Remaining = 0
	} else if hasLimit && (f.PerMinute == 0 || limit < f.PerMinute) {
		f.PerMinute = limit
	}
	return storeFeedback(tx, provider, f)
}

// The caller has a positive rate. Compute ceiling division without
// multiplying a possibly old start interval by an arbitrary header.
func (f feedback) spacing() int64 { return 1 + 59999/int64(f.PerMinute) }

func (u usage) observedLimit(now int64) bool {
	f := u.Feedback
	if f.Until <= now {
		return false
	}
	if f.Known && f.Remaining == 0 {
		return true
	}
	return f.PerMinute > 0 && (u.Minute >= f.PerMinute || u.GlobalStart > 0 && now-u.GlobalStart < f.spacing())
}

func (p *Manager) unreserve(ev event, now int64) error {
	return p.st.Tx(func(tx *sql.Tx) error {
		r, e := tx.Exec("DELETE FROM ledger WHERE id=? AND state='pending'", ev.ID)
		if e != nil {
			return e
		}
		if n, e := r.RowsAffected(); e != nil || n != 1 {
			return fmt.Errorf("missing request")
		}
		v, e := observed(tx, ev.Provider, now)
		if e != nil {
			return e
		}
		if v.Known {
			v.Remaining++
			return storeFeedback(tx, ev.Provider, v)
		}
		return nil
	})
}

func (u usage) eligibleTime(l Allowance, op string, now int64) int64 {
	next := max(u.Cooldown, u.Latest+l.Pace, u.GlobalStart+1250)
	if u.Minute >= 48 {
		next = max(next, u.MinuteNext)
	}
	if u.Hour >= 1600 {
		next = max(next, u.HourNext)
	}
	if u.Feedback.Known && u.Feedback.Remaining == 0 {
		next = max(next, u.Feedback.Until)
	}
	if u.Feedback.PerMinute > 0 {
		next = max(next, min(u.Feedback.Until, u.GlobalStart+u.Feedback.spacing()))
		if u.Minute >= u.Feedback.PerMinute {
			next = max(next, min(u.Feedback.Until, u.MinuteNext))
		}
	}
	if op == "search" {
		next = max(next, u.SearchStart+2500)
		if u.Searches >= 24 {
			next = max(next, u.SearchNext)
		}
	}
	// A file always needs a fresh metadata read before its own debit.
	if u.Metadata >= l.Metadata {
		next = max(next, u.MetaNext)
	}
	if op == "file" {
		if u.Files >= l.Transfers {
			next = max(next, u.FileNext)
		}
		if u.Bytes >= l.Bytes {
			next = max(next, u.ByteNext)
		}
	}
	if next <= now {
		return 0
	}
	return next
}
func dimensions(l, request, ceiling Allowance, u usage) Map {
	out := Map{}
	add := func(key string, want, cap, effective, used, reserved, releases int64, binding string) {
		if binding == "" {
			binding = "requested"
			if cap < want {
				binding = "operator"
			}
		}
		out[key] = Map{"requested": want, "operator": cap, "effective": effective, "used": max(0, used-reserved), "reserved": reserved,
			"remaining": max(0, effective-used), "nextReleaseMs": releases, "binding": binding}
	}
	add("metadata", int64(request.Metadata), int64(ceiling.Metadata), int64(l.Metadata), int64(u.Metadata), int64(u.Pending-u.PendingFiles), u.MetaNext, "")
	add("transfers", int64(request.Transfers), int64(ceiling.Transfers), int64(l.Transfers), int64(u.Files), int64(u.PendingFiles), u.FileNext, "")
	add("bytes", request.Bytes, ceiling.Bytes, l.Bytes, u.Bytes, u.Reserved, u.ByteNext, "")
	add("concurrency", int64(request.Concurrent), int64(ceiling.Concurrent), int64(l.Concurrent), int64(u.Pending), int64(u.Pending), 0, "")
	add("pageSize", int64(request.Page), int64(ceiling.Page), int64(l.Page), 0, 0, 0, "")
	add("searchAttempts", int64(request.Attempts), int64(ceiling.Attempts), int64(l.Attempts), int64(u.Attempts), 0, 0, "per search")
	add("cacheMiB", int64(request.Cache), int64(ceiling.Cache), 0, 0, 0, 0, "cache disabled")
	add("cacheHours", int64(request.CacheHours), int64(ceiling.CacheHours), 0, 0, 0, 0, "cache disabled")
	reason := "requested"
	if l.Pace > request.Pace {
		reason = "operator"
		if l.Pace > ceiling.Pace {
			reason = "provider"
		}
	}
	out["paceMs"] = Map{"requested": request.Pace, "operator": ceiling.Pace, "effective": l.Pace, "binding": reason}
	return out
}
