//go:build darwin && cgo

// SPDX-License-Identifier: Apache-2.0
package runner

/*
#cgo LDFLAGS: -lsandbox
#include <stdlib.h>
#include <libproc.h>
extern int sandbox_init(const char *profile, unsigned long flags, char **errorbuf);
static int isolate(void){
 return sandbox_init("(version 1)(deny default)(allow sysctl-read)", 0, NULL);
}
static long rss(int pid) {
 struct proc_taskinfo info;
 if(proc_pidinfo(pid,PROC_PIDTASKINFO,0,&info,sizeof(info)) != sizeof(info)) return 0;
 return info.pti_resident_size;
}
*/
import "C"

import (
	"errors"
	"os"
)

func isolate() error {
	if C.isolate() != 0 {
		return errors.New("sandbox")
	}
	// A permitted read here would mean the sandbox is ineffective.
	if f, e := os.Open("/etc/passwd"); e == nil {
		f.Close()
		return errors.New("read")
	}
	return nil
}
func rss(pid int) int64 { return int64(C.rss(C.int(pid))) }
