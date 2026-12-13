// SPDX-License-Identifier: Apache-2.0
package api

import (
	"bytes"
	"context"
	"database/sql"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strconv"
	"testing"
	"time"

	. "github.com/sezeryavuz/lite-compute/internal/catalog"
	. "github.com/sezeryavuz/lite-compute/internal/model"
)

type interruptedDownload struct {
	*httptest.ResponseRecorder
	interrupt func()
}

func (w interruptedDownload) Write(b []byte) (int, error) {
	n, e := w.ResponseRecorder.Write(b)
	w.interrupt()
	return n, e
}

func TestDisclosureLifetime(t *testing.T) {
	st, e := Open(filepath.Join(t.TempDir(), "library"), "laptop", true)
	if e != nil {
		t.Fatal(e)
	}
	defer st.Close()
	auth, code := NewAccess("")
	p, _, ok := auth.exchange(code)
	if !ok {
		t.Fatal("pairing")
	}
	s := &Service{ctx: context.Background(), store: st, auth: auth}
	s.queue = newQueue(s)
	a, b, x, y := ID(), ID(), ID(), ID()
	stop := Now() + 60
	if e := st.Tx(func(tx *sql.Tx) error {
		for k, until := range map[string]int64{a: stop + 1, b: stop} {
			d := Dataset{ID: k, Rights: Rights{Expires: until}}
			if _, err := tx.Exec("INSERT INTO datasets(id,doc,created,expires) VALUES(?,?,?,?)", k, Canon(d), Now(), until); err != nil {
				return err
			}
		}
		if err := Put(tx, x, "version", b, Map{}, 0); err != nil {
			return err
		}
		return Put(tx, y, "version", a, Map{}, 0, x)
	}); e != nil {
		t.Fatal(e)
	}
	r := httptest.NewRequest(http.MethodGet, "http://localhost/", nil)
	w := httptest.NewRecorder()
	c := &call{r: r, p: p, w: w}
	ctx, done := s.watch(c, y)
	if until, ok := ctx.Deadline(); !ok || until.Unix() != stop {
		t.Fatal("lookup expiration")
	}
	revoker := func() {
		if _, err := st.DB.Exec("UPDATE datasets SET revoked=1 WHERE id=?", b); err != nil {
			t.Fatal(err)
		}
		s.queue.recheck()
	}
	c.w = interruptedDownload{w, revoker}
	source := bytes.Repeat([]byte("a"), 300000)
	out := stream(ctx, c, "result.json", int64(len(source)), bytes.NewReader(source))
	if out.status != 0 || w.Header().Get("Content-Length") != strconv.Itoa(len(source)) || w.Body.Len() != 65536 || ctx.Err() != context.Canceled {
		t.Fatal("withdrawal during transfer")
	}
	if stream(ctx, c, "result.json", 1, bytes.NewReader(source)).status != 404 {
		t.Fatal("resumed")
	}
	done()
	if len(s.queue.reads) != 0 {
		t.Fatal("retained read")
	}
	ctx, done = s.watch(c, y)
	defer done()
	if ctx.Err() != context.Canceled {
		t.Fatal("access after withdrawal")
	}
}

func TestDisconnectDuringRead(t *testing.T) {
	active, stop := context.WithCancel(context.Background())
	defer stop()
	a, code := NewAccess("")
	p, _, _ := a.exchange(code)
	s := &Service{ctx: active, auth: a}
	s.queue = newQueue(s)
	c := &call{r: httptest.NewRequest(http.MethodGet, "http://localhost/", nil), p: p}
	for _, how := range []string{"disconnect", "stop"} {
		if how == "stop" {
			a.issue(p)
		}
		ctx, end := s.watch(c)
		if until, ok := ctx.Deadline(); !ok || until.Unix() != p.Expires || ctx.Err() != nil {
			t.Fatal("session")
		}
		if how == "disconnect" {
			a.revoke(p.ID)
			s.queue.recheck()
		} else {
			stop()
		}
		select {
		case <-ctx.Done():
		case <-time.After(time.Second):
			t.Fatal("read still active")
		}
		end()
	}
}
