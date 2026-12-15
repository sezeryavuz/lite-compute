// SPDX-License-Identifier: Apache-2.0

// Command prepare-volume is a one-shot installer. Keep it out of the server
// image. Run with no service attached to a new, empty dedicated filesystem.
package main

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/pem"
	"errors"
	"fmt"
	"math/big"
	"os"
	"regexp"
	"strings"
	"syscall"
	"time"
)

const base = "/data"
const uid = 65532

var refused = errors.New("unsafe volume preparation")

func check(ok bool) {
	if !ok {
		panic(refused)
	}
}
func write(file string, b []byte, user int) {
	f, err := os.OpenFile(base+"/"+file, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0400)
	check(err == nil)
	_, err = f.Write(b)
	check(err == nil && f.Chown(user, user) == nil && f.Sync() == nil && f.Close() == nil)
}
func syncDir(dir string) {
	f, e := os.Open(dir)
	check(e == nil && f.Sync() == nil && f.Close() == nil)
}
func main() {
	defer func() {
		if recover() != nil {
			fmt.Fprintln(os.Stderr, refused)
			os.Exit(1)
		}
	}()
	check(len(os.Args) == 2 && os.Args[1] == "new-empty-volume" && os.Geteuid() == 0)
	check(syscall.Setrlimit(syscall.RLIMIT_CORE, &syscall.Rlimit{}) == nil)
	syscall.Umask(0077)
	host, id := os.Getenv("LC_HOST"), os.Getenv("LC_LIBRARY_ID")
	check(regexp.MustCompile("^[a-z0-9][a-z0-9.-]{1,251}[a-z0-9]$").MatchString(host) && strings.Contains(host, ".") && regexp.MustCompile("^[A-Z2-7]{26}$").MatchString(id))
	info, err := os.ReadFile("/proc/self/mountinfo")
	check(err == nil)
	count := 0
	for _, line := range strings.Split(string(info), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 6 {
			continue
		}
		check(!strings.HasPrefix(fields[4], base+"/"))
		if fields[4] == base {
			count++
			check(strings.Contains(","+fields[5]+",", ",rw,") && regexp.MustCompile(" - (ext4|xfs|btrfs|zfs) ").MatchString(line))
		}
	}
	check(count == 1)
	st, err := os.Lstat(base)
	check(err == nil && st.IsDir() && st.Sys().(*syscall.Stat_t).Uid == 0 && st.Mode().Perm()&0022 == 0)
	var fs syscall.Statfs_t
	check(syscall.Statfs(base, &fs) == nil && fs.Bavail*uint64(fs.Bsize) >= 3<<30)
	ent, err := os.ReadDir(base)
	check(err == nil)
	if len(ent) != 0 {
		check(len(ent) == 1 && ent[0].Name() == "lost+found" && ent[0].IsDir())
		lf, e := os.ReadDir(base + "/lost+found")
		check(e == nil && len(lf) == 0)
	}
	// Never traverse content for ownership correction. Only newly created files
	// change owners. The operator verifies the volume ID outside the container.
	check(os.Mkdir(base+"/identity", 0700) == nil)
	check(os.Mkdir(base+"/library", 0700) == nil)
	check(os.Mkdir(base+"/rehearsal", 0700) == nil && os.Chown(base+"/rehearsal", uid, uid) == nil)
	key, e := rsa.GenerateKey(rand.Reader, 3072)
	check(e == nil)
	serial, e := rand.Int(rand.Reader, new(big.Int).Lsh(big.NewInt(1), 127))
	check(e == nil)
	cert := &x509.Certificate{SerialNumber: serial, Subject: pkix.Name{CommonName: host}, DNSNames: []string{host}, NotBefore: time.Now().Add(-5 * time.Minute), NotAfter: time.Now().AddDate(1, 0, 0), KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	der, e := x509.CreateCertificate(rand.Reader, cert, cert, &key.PublicKey, key)
	check(e == nil)
	write("identity/server.key", pem.EncodeToMemory(&pem.Block{Type: "RSA PRIVATE KEY", Bytes: x509.MarshalPKCS1PrivateKey(key)}), uid)
	write("identity/server.crt", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der}), uid)
	write("identity/library", []byte(id), uid)
	write("library/initialize", []byte(id), uid)
	check(os.Chown(base+"/library", uid, uid) == nil && os.Chmod(base+"/identity", 0711) == nil)
	syncDir(base + "/identity")
	syncDir(base + "/library")
	syncDir(base)
	// Only the public certificate is exported. Use the authenticated control
	// plane, never an unverified first connection, to establish server trust.
	fmt.Println("Public certificate", base64.StdEncoding.EncodeToString(der))
}
