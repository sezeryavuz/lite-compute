// SPDX-License-Identifier: Apache-2.0
package main

import (
	"bytes"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"github.com/sezeryavuz/lite-compute/internal/api"
	"github.com/sezeryavuz/lite-compute/internal/catalog"
)

const managedRoot = "/data/library"
const recoveryRoot = "/data/rehearsal"
const identityRoot = "/data/identity/"

var errManaged = errors.New("managed containment or identity unavailable")

type managed struct {
	authority, library, verifier string
	credentials                  *tls.Config
	checkRestore                 bool
}

func routeManaged() error {
	// A host with a readiness contract can rehearse recovery before opening
	// any listener. Only the separate rehearsal process gets the extra
	// writable tree. The serving process enters the standard boundary.
	if len(os.Args) == 3 && os.Args[1] == "managed" && os.Args[2] == "verify-start" {
		if !managedHost(false) {
			return errManaged
		}
		child := exec.Command("/app/litecompute", "managed", "check-restore")
		child.Stdout, child.Stderr = os.Stdout, os.Stderr
		if child.Run() != nil {
			return errManaged
		}
		return sealManaged(false)
	}
	drill := len(os.Args) == 3 && os.Args[2] == "check-restore"
	if len(os.Args) != 2 && !drill {
		return errManaged
	}
	if os.Args[1] == "managed" {
		return sealManaged(drill)
	}
	if !managedBoundary(drill) {
		return errManaged
	}
	setup, err := loadManaged()
	if err != nil {
		return errManaged
	}
	setup.checkRestore = drill
	return start([]string{"--hosted"}, setup)
}

// A single self-signed client leaf is trusted, never the system roots.
// The runner receives neither the private key nor the operator environment.
func transport(key tls.Certificate, clientDER []byte, host string) (*tls.Config, error) {
	leaf, e := x509.ParseCertificate(clientDER)
	if e != nil || leaf.IsCA || len(leaf.ExtKeyUsage) != 1 || leaf.ExtKeyUsage[0] != x509.ExtKeyUsageClientAuth || time.Now().Before(leaf.NotBefore) || time.Now().After(leaf.NotAfter) {
		return nil, errManaged
	}
	self, e := x509.ParseCertificate(key.Certificate[0])
	if e != nil || self.VerifyHostname(host) != nil || time.Now().Before(self.NotBefore) || time.Now().After(self.NotAfter) {
		return nil, errManaged
	}
	trust := x509.NewCertPool()
	trust.AddCert(leaf)
	return &tls.Config{
		Certificates: []tls.Certificate{key}, MinVersion: tls.VersionTLS13,
		ClientAuth: tls.RequireAndVerifyClientCert, ClientCAs: trust, SessionTicketsDisabled: true,
		VerifyConnection: func(s tls.ConnectionState) error {
			if s.ServerName != host || len(s.VerifiedChains) == 0 || len(s.PeerCertificates) != 1 || !bytes.Equal(s.PeerCertificates[0].Raw, clientDER) {
				return errManaged
			}
			return nil
		},
	}, nil
}

func loadManaged() (*managed, error) {
	host, library := os.Getenv("LC_HOST"), os.Getenv("LC_LIBRARY_ID")
	bound, err := os.ReadFile(identityRoot + "library")
	if err != nil || string(bound) != library || !libraryPattern.MatchString(library) || !validDNS(host) {
		return nil, errManaged
	}
	port, e := strconv.Atoi(os.Getenv("LC_PUBLIC_PORT"))
	if e != nil || port < 1 || port > 65535 {
		return nil, errManaged
	}
	authority := net.JoinHostPort(host, strconv.Itoa(port))
	if port == 443 {
		authority = host
	}
	key, e := tls.LoadX509KeyPair(identityRoot+"server.crt", identityRoot+"server.key")
	if e != nil {
		return nil, errManaged
	}
	secret, ok := key.PrivateKey.(*rsa.PrivateKey)
	if !ok || secret.N.BitLen() < 3072 {
		return nil, errManaged
	}
	peer, e := base64.StdEncoding.Strict().DecodeString(os.Getenv("LC_CLIENT_CERT"))
	if e != nil {
		return nil, errManaged
	}
	conf, e := transport(key, peer, host)
	if e != nil {
		return nil, errManaged
	}
	box, e := base64.StdEncoding.Strict().DecodeString(os.Getenv("LC_OWNER_BOX"))
	if e != nil {
		return nil, errManaged
	}
	digest, e := rsa.DecryptOAEP(sha256.New(), rand.Reader, secret, box, nil)
	if e != nil || len(digest) != 32 || bytes.Equal(digest, make([]byte, 32)) {
		return nil, errManaged
	}
	return &managed{authority: authority, library: library, verifier: hex.EncodeToString(digest), credentials: conf}, nil
}

// Only a separately prepared, empty volume has a one-use initialization
// marker. Losing the catalogue or a failed initialization cannot mint one.
func firstStart(root, library string) (bool, error) {
	file := filepath.Join(root, "initialize")
	st, e := os.Lstat(file)
	if errors.Is(e, os.ErrNotExist) {
		return false, nil
	}
	if e != nil || !st.Mode().IsRegular() || st.Mode().Perm() != 0400 {
		return false, errManaged
	}
	v, e := os.ReadFile(file)
	if e != nil || string(v) != library {
		return false, errManaged
	}
	items, e := os.ReadDir(root)
	if e != nil || len(items) != 1 {
		return false, errManaged
	}
	dir, e := os.Open(root)
	if e != nil {
		return false, errManaged
	}
	defer dir.Close()
	if os.Remove(file) != nil || dir.Sync() != nil {
		return false, errManaged
	}
	return true, nil
}

// This listener is never a path to the application. The platform's HTTP
// readiness probe cannot present a client certificate.
func readiness(app http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "GET" || r.RequestURI != "/readyz" || r.URL.Path != "/readyz" {
			w.WriteHeader(404)
			return
		}
		app.ServeHTTP(w, r)
	})
}
func serveManaged(server *http.Server, ln net.Listener, config *tls.Config) error {
	private, e := net.Listen("tcp4", "0.0.0.0:9443")
	if e != nil {
		ln.Close()
		return errManaged
	}
	health := &http.Server{Handler: readiness(server.Handler), ReadHeaderTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, IdleTimeout: 5 * time.Second, MaxHeaderBytes: 4096, ErrorLog: log.New(io.Discard, "", 0)}
	defer health.Close()
	// Stop both on an unexpected listener failure. No plaintext fallback.
	go func() {
		if health.Serve(limitConnections(ln, 8)) != http.ErrServerClosed {
			private.Close()
		}
	}()
	return server.Serve(tls.NewListener(limitConnections(private, 64), config))
}

func studyHash(s *catalog.Store) (string, error) {
	rows, e := s.DB.Query("SELECT id,kind,doc FROM records WHERE kind IN ('version','run') ORDER BY id")
	if e != nil {
		return "", e
	}
	defer rows.Close()
	h := sha256.New()
	for rows.Next() {
		var id, kind string
		var doc []byte
		if rows.Scan(&id, &kind, &doc) != nil {
			return "", errManaged
		}
		fmt.Fprintf(h, "%s/%s/%x\n", id, kind, sha256.Sum256(doc))
	}
	return hex.EncodeToString(h.Sum(nil)), rows.Err()
}

// No listener and no writer besides the exclusive maintenance connection.
// The verified, disposable copy never replaces the only live catalogue.
func checkRestore(s *catalog.Store, library string) error {
	dir, e := os.MkdirTemp(recoveryRoot, "verify-")
	if e != nil {
		return errManaged
	}
	backup, control, dst := dir+"/snapshot", dir+"/controls", dir+"/copy"
	ref, e := studyHash(s)
	if e != nil {
		return errManaged
	}
	digest, e := s.Backup(backup, revision, api.MethodInventory())
	if e != nil {
		return errors.New("snapshot unavailable")
	}
	cd, e := s.ExportControls(control)
	if e != nil || catalog.Restore(dst, backup, digest, control, cd) != nil {
		return errors.New("restore refused")
	}
	recovered, e := catalog.OpenBound(dst, "small", false, library)
	if e != nil {
		return errors.New("restored library did not verify")
	}
	got, e := studyHash(recovered)
	recovered.Close()
	if e != nil || ref != got || os.RemoveAll(dir) != nil {
		return errors.New("check restored study identity and temporary copy")
	}
	fmt.Println("Isolated restore verified library, versions, runs and objects")
	return nil
}

func validDNS(host string) bool {
	if len(host) > 253 || !strings.Contains(host, ".") {
		return false
	}
	for _, label := range strings.Split(host, ".") {
		if !dnsLabel.MatchString(label) {
			return false
		}
	}
	return true
}
