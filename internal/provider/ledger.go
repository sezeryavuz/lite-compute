// SPDX-License-Identifier: Apache-2.0
// Package provider is the sole owner of outbound requests and their accounting.
package provider

import (
	"database/sql"
	"errors"
	"fmt"
	"net/http"
	"strconv"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

const hour int64 = 3600000
const day = 24 * hour

type Allowance struct {
	Pace       int64 `json:"paceMs"`
	Concurrent int   `json:"concurrent"`
	Page       int   `json:"pageSize"`
	Attempts   int   `json:"searchAttempts"`
	Metadata   int   `json:"metadataAttempts24h"`
	Transfers  int   `json:"transfers24h"`
	Bytes      int64 `json:"bytes24h"`
	Cache      int   `json:"cacheMiB"`
	CacheHours int   `json:"cacheHours"`
}

var Defaults = Allowance{1000, 1, 10, 4, 40, 2, 128 * MiB, 0, 6}

func (l Allowance) valid() bool {
	for _, n := range []int{l.Concurrent, l.Page, l.Attempts, l.Metadata, l.Transfers, l.Cache, l.CacheHours} {
		if n < 0 || int64(n) > MaxJSONInteger {
			return false
		}
	}
	return l.Pace >= 0 && l.Pace <= day && l.Bytes >= 0 && l.Bytes <= MaxJSONInteger
}
func (l Allowance) min(b Allowance) Allowance {
	return Allowance{max(l.Pace, b.Pace), min(l.Concurrent, b.Concurrent), min(l.Page, b.Page), min(l.Attempts, b.Attempts),
		min(l.Metadata, b.Metadata), min(l.Transfers, b.Transfers), min(l.Bytes, b.Bytes), min(l.Cache, b.Cache), min(l.CacheHours, b.CacheHours)}
}

type usage struct {
	Feedback     feedback `json:"observed"`
	PendingFiles int      `json:"pendingFiles"`
	MetaNext     int64    `json:"metadataReleaseMs"`
	FileNext     int64    `json:"transferReleaseMs"`
	ByteNext     int64    `json:"byteReleaseMs"`
	MinuteNext   int64    `json:"minuteReleaseMs"`
	HourNext     int64    `json:"hourReleaseMs"`
	SearchNext   int64    `json:"searchReleaseMs"`
	Metadata     int      `json:"metadata"`
	Files        int      `json:"transfers"`
	Bytes        int64    `json:"bytes"`
	Pending      int      `json:"pending"`
	Reserved     int64    `json:"reservedBytes"`
	Minute       int      `json:"minute"`
	Hour         int      `json:"hour"`
	Searches     int      `json:"searchMinute"`
	Attempts     int      `json:"searchAttempts"`
	Latest       int64    `json:"latestMs"`
	First        int64    `json:"firstMs"`
	GlobalStart  int64    `json:"globalStartMs"`
	SearchStart  int64    `json:"searchStartMs"`
	Next         int64    `json:"nextCapacityMs"`
	Cooldown     int64    `json:"cooldownMs"`
}
type event struct {
	ID, Provider, Op, Search string
	Started                  int64
	Bytes                    int64
	PreflightBytes           int64 // eligibility check only, never a ledger debit
}
type query interface{ QueryRow(string, ...any) *sql.Row }

func count(q query, provider, search string, now int64) (usage, error) {
	var u usage
	e := q.QueryRow(`SELECT count(*) FILTER(WHERE op!='file' AND time>?),
 count(*) FILTER(WHERE op='file' AND time>?),
 coalesce(sum(bytes) FILTER(WHERE time>?),0),
 count(*) FILTER(WHERE state='pending'),
 coalesce(sum(bytes) FILTER(WHERE state='pending'),0),
 count(*) FILTER(WHERE provider=? AND time>?),
 count(*) FILTER(WHERE provider=? AND time>?),
 count(*) FILTER(WHERE provider=? AND op='search' AND time>?),
 count(*) FILTER(WHERE search=? AND search!='' AND op!='file'),
 coalesce(max(time),0),coalesce(min(time) FILTER(WHERE time>?),0),
 coalesce(max(time) FILTER(WHERE provider=?),0),coalesce(max(time) FILTER(WHERE provider=? AND op='search'),0)
 FROM ledger`, now-day, now-day, now-day, provider, now-60000, provider, now-hour, provider, now-60000, search, now-day, provider, provider).
		Scan(&u.Metadata, &u.Files, &u.Bytes, &u.Pending, &u.Reserved, &u.Minute, &u.Hour, &u.Searches, &u.Attempts, &u.Latest, &u.First, &u.GlobalStart, &u.SearchStart)
	if e != nil {
		return u, e
	}
	e = q.QueryRow("SELECT coalesce(max(until_ms),0) FROM cooldown WHERE bucket IN (?, '*')", provider).Scan(&u.Cooldown)
	if e != nil {
		return u, e
	}
	if u.Cooldown < 0 {
		return u, fmt.Errorf("invalid cooldown")
	}
	u.Cooldown = min(u.Cooldown, LastProviderTime)
	u.Feedback, e = observed(q, provider, now)
	if e != nil {
		return u, e
	}
	e = q.QueryRow(`SELECT count(*) FILTER (WHERE op='file' AND state='pending'),
 coalesce(min(time+86400000) FILTER(WHERE op!='file' AND time>?),0),
 coalesce(min(time+86400000) FILTER(WHERE op='file' AND time>?),0),
 coalesce(min(time+86400000) FILTER(WHERE op='file' AND bytes>0 AND time>?),0),
 coalesce(min(time+60000) FILTER(WHERE provider=? AND time>?),0),
 coalesce(min(time+3600000) FILTER(WHERE provider=? AND time>?),0),
 coalesce(min(time+60000) FILTER(WHERE provider=? AND op='search' AND time>?),0)
 FROM ledger`, now-day, now-day, now-day, provider, now-60000, provider, now-hour, provider, now-60000).
		Scan(&u.PendingFiles, &u.MetaNext, &u.FileNext, &u.ByteNext, &u.MinuteNext, &u.HourNext, &u.SearchNext)
	if u.First > 0 {
		u.Next = u.First + day
	}
	return u, e
}
func budget(l Allowance, u usage, ev event, now int64) *Fault {
	if now < u.Latest {
		return Fail("CLOCK", "Reconcile the ledger clock before sending.")
	}
	if u.Pending >= l.Concurrent {
		return Fail("IN_FLIGHT", "Wait for the current provider request.")
	}
	if u.Cooldown > now {
		return Fail("COOLDOWN", "Wait for the provider cooldown.")
	}
	if u.observedLimit(now) {
		return Fail("UPSTREAM_LIMIT", "Observed shared-IP capacity is lower. Wait for its next window.")
	}
	if u.Latest != 0 && now-u.Latest < l.Pace {
		return Fail("PACING", "Wait for the shared start interval.")
	}
	if ev.Provider == "zenodo" {
		if u.Minute >= 48 || u.Hour >= 1600 || u.GlobalStart != 0 && now-u.GlobalStart < 1250 {
			return Fail("GLOBAL_RATE", "Wait for Zenodo capacity.")
		}
		if ev.Op == "search" && (u.Searches >= 24 || u.SearchStart != 0 && now-u.SearchStart < 2500) {
			return Fail("SEARCH_RATE", "Wait for Zenodo search capacity.")
		}
	}
	if ev.Op == "file" || ev.PreflightBytes > 0 {
		size := ev.Bytes
		if ev.Op != "file" {
			size = ev.PreflightBytes
		}
		if u.Files >= l.Transfers {
			return Fail("TRANSFER_LIMIT", "No file attempts remain.")
		}
		if size <= 0 || size > l.Bytes-u.Bytes {
			return Fail("BYTE_LIMIT", "Check declared length and remaining file capacity.")
		}
	}
	if ev.Op != "file" {
		if ev.Search != "" && u.Attempts >= l.Attempts {
			return Fail("SEARCH_LIMIT", "Review the search attempt limit.")
		}
		if u.Metadata >= l.Metadata {
			return Fail("METADATA_LIMIT", "No metadata attempts remain.")
		}
	}
	return nil
}
func (p *Manager) reserve(ev event, l Allowance, now int64) *Fault {
	var blocked *Fault
	hold, e := p.st.ReserveUpload(65536)
	if e != nil {
		var capacity *Fault
		if errors.As(e, &capacity) {
			return capacity
		}
		return Fail("LEDGER", "Accounting unavailable. No request was sent.")
	}
	defer hold.Release()
	e = hold.Publish(func(tx *sql.Tx) error {
		u, e := count(tx, ev.Provider, ev.Search, now)
		if e != nil {
			return e
		}
		if blocked = budget(l, u, ev, now); blocked != nil {
			return nil
		}
		if f := u.Feedback; f.Known {
			f.Remaining--
			if e = storeFeedback(tx, ev.Provider, f); e != nil {
				return e
			}
		}
		_, e = tx.Exec("INSERT INTO ledger VALUES (?,?,?,?,?,?,'pending')", ev.ID, ev.Provider, ev.Op, ev.Search, now, ev.Bytes)
		return e
	})
	if e != nil {
		return Fail("LEDGER", "Accounting unavailable. No request was sent.")
	}
	return blocked
}

// Bad feedback closes the affected route through observe. An explicit
// exhaustion or 429 additionally pauses every provider sharing the IP.
func zeroBalance(h http.Header) bool {
	for _, v := range h.Values("X-RateLimit-Remaining") {
		if n, err := strconv.ParseUint(v, 10, 31); err == nil && n == 0 {
			return true
		}
	}
	return false
}

func cooldown(h http.Header, now int64, strikes int, jitter int64) int64 {
	fallback := now + (60000 << min(max(0, strikes), 10)) + jitter
	next, badReset := latestReset(h, now)
	if badReset {
		next = max(next, fallback)
	}
	values := h.Values("Retry-After")
	if len(values) == 0 {
		return max(next, fallback)
	}
	for _, v := range values {
		if stamp, ok := headerTime(v, now); ok {
			next = max(next, stamp)
		} else if date, err := http.ParseTime(v); err == nil && date.UnixMilli() > now {
			next = max(next, date.UnixMilli())
		} else {
			next = max(next, fallback)
		}
	}
	return next
}

func (p *Manager) finish(ev event, n int64, state string, h http.Header, status int) error {
	return p.st.Tx(func(tx *sql.Tx) error {
		now := max(ev.Started, p.now().UnixMilli())
		if e := observe(tx, ev.Provider, h, now); e != nil {
			return e
		}
		exhausted := status == http.StatusTooManyRequests || zeroBalance(h)
		if exhausted || len(h.Values("Retry-After")) > 0 {
			var strikes int
			if e := tx.QueryRow("SELECT strikes FROM cooldown WHERE bucket='*'").Scan(&strikes); e != nil && e != sql.ErrNoRows {
				return e
			}
			until := cooldown(h, now, strikes, time.Now().UnixNano()%5000)
			if exhausted {
				f, e := observed(tx, ev.Provider, now)
				if e != nil {
					return e
				}
				until = max(until, f.Until)
			}
			if _, e := tx.Exec(`INSERT INTO cooldown VALUES('*',?,1) ON CONFLICT(bucket)
   DO UPDATE SET until_ms=max(until_ms,excluded.until_ms), strikes=strikes+1`, until); e != nil {
				return e
			}
		}
		result, e := tx.Exec("UPDATE ledger SET time=max(time,?),bytes=?,state=? WHERE id=? AND state='pending'", ev.Started, n, state, ev.ID)
		if e != nil {
			return e
		}
		if changed, e := result.RowsAffected(); e != nil || changed != 1 {
			return fmt.Errorf("missing reservation")
		}
		return nil
	})
}
