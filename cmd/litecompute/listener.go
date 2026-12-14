// SPDX-License-Identifier: Apache-2.0
package main

import (
	"net"
	"sync"
)

// Bound even connections that have not sent a request or completed
// authentication. Leave excess clients in the kernel's listen queue.
// Closing the listener also unblocks a full admission gate.
type limitedListener struct {
	net.Listener
	open chan struct{}
	done chan struct{}
	once sync.Once
}
type limitedConn struct {
	net.Conn
	release sync.Once
	owner   *limitedListener
}

func limitConnections(ln net.Listener, capacity int) *limitedListener {
	return &limitedListener{Listener: ln, open: make(chan struct{}, capacity), done: make(chan struct{})}
}

func (l *limitedListener) Accept() (net.Conn, error) {
	select {
	case <-l.done:
		return nil, net.ErrClosed
	case l.open <- struct{}{}:
	}
	c, e := l.Listener.Accept()
	if e != nil {
		<-l.open
		return nil, e
	}
	return &limitedConn{Conn: c, owner: l}, nil
}

func (l *limitedListener) Close() error {
	var e error
	l.once.Do(func() { close(l.done); e = l.Listener.Close() })
	return e
}

func (c *limitedConn) Close() error {
	var e error
	c.release.Do(func() { e = c.Conn.Close(); <-c.owner.open })
	return e
}
