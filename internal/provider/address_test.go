// SPDX-License-Identifier: Apache-2.0
package provider

import (
	"net/netip"
	"testing"
)

// Literal addresses only. Never perform DNS or connect to any address.
func TestDeliveryAddressSpace(t *testing.T) {
	for _, s := range []string{
		"100:0:0:1::1", "5f00::1", "fec0::1", "3ffe::1", "4000::1", "1::1",
		"168.63.129.16", "::ffff:168.63.129.16", "::ffff:8.8.8.8%scope",
		"64:ff9b::808:808", "64:ff9b:1::1", "2001::1", "2001:db8::1", "2002::1",
		"3fff::1", "3fff:fff::1", "::ffff:127.0.0.1", "2001:4860::8888%scope",
	} {
		if public(netip.MustParseAddr(s)) {
			t.Errorf("not an eligible provider address %s", s)
		}
	}
	for _, s := range []string{"8.8.8.8", "::ffff:8.8.8.8", "2001:4860:4860::8888", "2606:4700:4700::1111"} {
		if !public(netip.MustParseAddr(s)) {
			t.Errorf("expected global address %s", s)
		}
	}
}

func TestResolvedAndConnectedPeer(t *testing.T) {
	v4 := netip.MustParseAddr("8.8.8.8")
	v6 := netip.MustParseAddr("2606:4700:4700::1111")
	special := netip.MustParseAddr("100:0:0:1::1")
	for _, answer := range [][]netip.Addr{nil, {{}}, {special, v4}, {v4, v6, special}} {
		if _, ok := destination(answer); ok {
			t.Fatal("ambiguous resolver answer")
		}
	}
	want, ok := destination([]netip.Addr{v6, v4})
	if !ok || !matchesPeer(want, netip.AddrPortFrom(v6, 443)) {
		t.Fatal("valid peer refused")
	}
	for _, peer := range []netip.AddrPort{netip.AddrPortFrom(v4, 443), netip.AddrPortFrom(v6, 8443), netip.AddrPortFrom(special, 443), {}} {
		if matchesPeer(want, peer) {
			t.Fatal("unexpected peer accepted")
		}
	}
}
