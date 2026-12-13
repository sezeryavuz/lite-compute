// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"context"
	"crypto/tls"
	"net"
	"net/http"
	"net/netip"
	"time"
)

var special = []string{
	"0.0.0.0/8", "100.64.0.0/10", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24",
	"198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "240.0.0.0/4",
	"::/96", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20",
}

func public(ip netip.Addr) bool {
	ip = ip.Unmap()
	if !ip.IsGlobalUnicast() || ip.IsPrivate() || ip.Zone() != "" {
		return false
	}
	for _, cidr := range special {
		if netip.MustParsePrefix(cidr).Contains(ip) {
			return false
		}
	}
	return true
}

type idle struct{ net.Conn }

func (c idle) Read(buf []byte) (int, error) {
	if e := c.SetReadDeadline(time.Now().Add(30 * time.Second)); e != nil {
		return 0, e
	}
	return c.Conn.Read(buf)
}
func dial(ctx context.Context, network, address string) (net.Conn, error) {
	if address != "zenodo.org:443" {
		return nil, net.ErrClosed
	}
	ips, e := net.DefaultResolver.LookupNetIP(ctx, "ip", "zenodo.org")
	if e != nil || len(ips) == 0 {
		return nil, net.ErrClosed
	}
	for _, ip := range ips {
		if !public(ip) {
			return nil, net.ErrClosed
		}
	}
	d := net.Dialer{Timeout: 10 * time.Second}
	c, e := d.DialContext(ctx, "tcp", net.JoinHostPort(ips[0].String(), "443"))
	if e != nil {
		return nil, net.ErrClosed
	}
	remote := c.RemoteAddr().(*net.TCPAddr).AddrPort()
	if !public(remote.Addr()) || remote.Addr().Unmap() != ips[0].Unmap() || remote.Port() != 443 {
		c.Close()
		return nil, net.ErrClosed
	}
	return idle{c}, nil
}

// No client redirect handling, proxy discovery, keep-alive retries or HTTP/2
// connection sharing. Only a single freshly dialled request is permitted.
func transport() http.RoundTripper {
	return &http.Transport{DialContext: dial, DisableCompression: true, DisableKeepAlives: true,
		TLSClientConfig:     &tls.Config{MinVersion: tls.VersionTLS12, ServerName: "zenodo.org"},
		TLSHandshakeTimeout: 10 * time.Second, ResponseHeaderTimeout: 30 * time.Second, MaxResponseHeaderBytes: 32768}
}
