// SPDX-License-Identifier: Apache-2.0
package client

import (
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"time"
)

// No client material is attached unless a dedicated credential directory
// is explicitly requested for this HTTPS origin. Trust only the paired leaf.
func paired(dir string) *tls.Config {
	info, e := os.Lstat(dir)
	if !filepath.IsAbs(dir) || e != nil || !info.IsDir() || info.Mode().Perm()&0077 != 0 {
		return nil
	}
	for _, name := range []string{"server.crt", "client.crt", "client.key"} {
		f, e := os.Lstat(filepath.Join(dir, name))
		if e != nil || !f.Mode().IsRegular() || f.Size() > 16384 || f.Mode().Perm()&0077 != 0 {
			return nil
		}
	}
	pem, e := os.ReadFile(filepath.Join(dir, "server.crt"))
	pool := x509.NewCertPool()
	if e != nil || !pool.AppendCertsFromPEM(pem) {
		return nil
	}
	cert, e := tls.LoadX509KeyPair(filepath.Join(dir, "client.crt"), filepath.Join(dir, "client.key"))
	if e != nil {
		return nil
	}
	return &tls.Config{RootCAs: pool, Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS13}
}

func tunnelHandler(target *url.URL, host string, transport http.RoundTripper) http.Handler {
	proxy := &httputil.ReverseProxy{
		Transport: transport, ErrorLog: log.New(io.Discard, "", 0),
		Rewrite: func(p *httputil.ProxyRequest) {
			p.Out.URL.Scheme = "https"
			p.Out.URL.Host = target.Host
			p.Out.Host = target.Host
			if p.In.Header.Get("Origin") != "" {
				p.Out.Header.Set("Origin", target.String())
			}
		},
		ModifyResponse: func(r *http.Response) error {
			if r.StatusCode >= 300 && r.StatusCode < 400 {
				return http.ErrNotSupported
			}
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, _ *http.Request, _ error) { w.WriteHeader(http.StatusBadGateway) },
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := r.Header.Values("Origin")
		site := r.Header.Get("Sec-Fetch-Site")
		if r.Host != host || r.URL.IsAbs() || r.URL.Host != "" || r.Method == "CONNECT" || r.Header.Get("Upgrade") != "" ||
			len(origin) > 1 || len(origin) == 1 && origin[0] != "http://"+host || site != "" && site != "same-origin" && site != "none" {
			w.WriteHeader(403)
			return
		}
		proxy.ServeHTTP(w, r)
	})
}

// Tunnel is an optional local browser gateway. It never supplies an owner
// session or a client bearer, and never chooses its target from a request.
func Tunnel() int {
	origin := os.Getenv("LITECOMPUTE_URL")
	u, e := url.Parse(origin)
	conf := paired(os.Getenv("LITECOMPUTE_MTLS_DIR"))
	if e != nil || conf == nil || u.User != nil || u.Scheme != "https" || u.Hostname() == "" || origin != "https://"+u.Host {
		return 2
	}
	ln, e := net.Listen("tcp4", "127.0.0.1:0")
	if e != nil {
		return 6
	}
	defer ln.Close()
	peer := &http.Transport{TLSClientConfig: conf, DisableCompression: true, MaxConnsPerHost: 8, IdleConnTimeout: 30 * time.Second, ResponseHeaderTimeout: 180 * time.Second}
	defer peer.CloseIdleConnections()
	local := ln.Addr().String()
	s := http.Server{Handler: tunnelHandler(u, local, peer), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 120 * time.Second, WriteTimeout: 200 * time.Second, IdleTimeout: 30 * time.Second, MaxHeaderBytes: 16384, ErrorLog: log.New(io.Discard, "", 0)}
	fmt.Println("Private browser connection http://" + local + "/")
	if s.Serve(ln) != http.ErrServerClosed {
		return 6
	}
	return 0
}
