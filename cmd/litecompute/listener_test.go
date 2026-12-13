// SPDX-License-Identifier: Apache-2.0
package main

import (
	"errors"
	"net"
	"testing"
	"time"
)

func TestConnectionBudget(t *testing.T) {
	socket, e := net.Listen("tcp", "127.0.0.1:0")
	if e != nil {
		t.Fatal(e)
	}
	ln := limitConnections(socket, 1)
	defer ln.Close()
	dial := func() net.Conn {
		c, e := net.DialTimeout("tcp", ln.Addr().String(), time.Second)
		if e != nil {
			t.Fatal(e)
		}
		return c
	}
	client := dial()
	defer client.Close()
	server, e := ln.Accept()
	if e != nil {
		t.Fatal(e)
	}
	defer server.Close()
	next := dial()
	defer next.Close()
	type result struct {
		conn net.Conn
		err  error
	}
	out := make(chan result, 1)
	accept := func() { c, e := ln.Accept(); out <- result{c, e} }
	go accept()
	select {
	case <-out:
		t.Fatal("connection over budget")
	case <-time.After(30 * time.Millisecond):
	}
	server.Close()
	server.Close()
	select {
	case current := <-out:
		if current.err != nil {
			t.Fatal(current.err)
		}
		defer current.conn.Close()
	case <-time.After(time.Second):
		t.Fatal("slot not returned")
	}
	go accept()
	if e = ln.Close(); e != nil {
		t.Fatal(e)
	}
	select {
	case current := <-out:
		if !errors.Is(current.err, net.ErrClosed) {
			t.Fatal(current)
		}
	case <-time.After(time.Second):
		t.Fatal("shutdown stalled while full")
	}
}
