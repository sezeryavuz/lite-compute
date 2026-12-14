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

// The generic unicast predicate includes unassigned and special-use
// addresses. Accept native IPv6 only from the allocated unicast block.
var allocatedV6 = netip.MustParsePrefix("2000::/3")

var special = []string{
	"0.0.0.0/8", "100.64.0.0/10", "168.63.129.16/32", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24",
	"198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "240.0.0.0/4",
	"2001::/23", "2001:db8::/32", "2002::/16", "3ffe::/16", "3fff::/20",
}

func public(ip netip.Addr) bool {
	if ip.Zone() != "" {
		return false
	}
	ip = ip.Unmap()
	if !ip.IsGlobalUnicast() || ip.IsPrivate() || ip.Is6() && !allocatedV6.Contains(ip) {
		return false
	}
	for _, cidr := range special {
		if netip.MustParsePrefix(cidr).Contains(ip) {
			return false
		}
	}
	return true
}

func destination(ips []netip.Addr) (netip.AddrPort, bool) {
	for _, ip := range ips {
		if !public(ip) {
			return netip.AddrPort{}, false
		}
	}
	if len(ips) == 0 {
		return netip.AddrPort{}, false
	}
	return netip.AddrPortFrom(ips[0].Unmap(), 443), true
}
func matchesPeer(want, got netip.AddrPort) bool {
	return want.Port() == 443 && got.Port() == 443 && public(got.Addr()) && got.Addr().Unmap() == want.Addr()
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
	target, ok := destination(ips)
	if e != nil || !ok {
		return nil, net.ErrClosed
	}
	d := net.Dialer{Timeout: 10 * time.Second}
	c, e := d.DialContext(ctx, "tcp", target.String())
	if e != nil {
		return nil, net.ErrClosed
	}
	remote := c.RemoteAddr().(*net.TCPAddr).AddrPort()
	if !matchesPeer(target, remote) {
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
