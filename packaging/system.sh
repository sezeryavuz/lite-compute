#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
case "$1" in
  amd64) triplet=x86_64-linux-gnu; loader=lib64/ld-linux-x86-64.so.2 ;;
  arm64) triplet=aarch64-linux-gnu; loader=lib/ld-linux-aarch64.so.1 ;;
  *) exit 1 ;;
esac
mkdir -p /runtime/lib/"$triplet" /runtime/lib64 /runtime/etc /runtime/data \
  /runtime/tmp /runtime/app/licenses/system
cp -L "/base/lib/$triplet/$(basename "$loader")" "/runtime/$loader"
for lib in libc.so.6 libm.so.6 libdl.so.2 libutil.so.1 libz.so.1 libpthread.so.0 \
  libgcc_s.so.1 libstdc++.so.6 librt.so.1 libresolv.so.2 libnss_dns.so.2 libnss_files.so.2
do
  cp -L "/base/lib/$triplet/$lib" "/runtime/lib/$triplet/$lib"
done
for pkg in libc6 libstdc++6 libgcc-s1 zlib1g
do
  cp -L "/base/doc/$pkg/copyright" "/runtime/app/licenses/system/$pkg"
  dpkg-query --admindir=/base/db -W -f='${Package} ${Version}\n' "$pkg" >> /runtime/app/licenses/system/versions
done
cp /base/common/* /runtime/app/licenses/system/
printf 'litecompute:x:65532:65532:LiteCompute:/nonexistent:/sbin/nologin\n' >/runtime/etc/passwd
printf 'litecompute:x:65532:\n' >/runtime/etc/group
chmod 1777 /runtime/tmp
chown 65532:65532 /runtime/data
chmod 0700 /runtime/data
