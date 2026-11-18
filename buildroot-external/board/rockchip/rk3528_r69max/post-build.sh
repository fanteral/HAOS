#!/bin/sh
set -eu
target=$1
# Buildroot does not uninstall packages when a reused .config disables them.
# Only remove aliases that still point to the old Dropbear multi-call binary.
for name in dbclient ssh scp dropbearkey dropbearconvert; do
    if [ "$(readlink "$target/usr/bin/$name" 2>/dev/null || true)" = ../sbin/dropbear ]; then
        rm -f "$target/usr/bin/$name"
    fi
done
rm -f "$target/usr/sbin/dropbear" "$target/usr/lib/systemd/system/multi-user.target.wants/dropbear.service"
