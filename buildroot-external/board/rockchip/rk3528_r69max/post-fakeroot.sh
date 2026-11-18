#!/bin/sh
set -eu
root=$1
# mkusers has finished: retain the complete current-image account definitions.
install -D -m 644 "$root/etc/passwd" "$root/usr/share/r69-openssh/passwd.initial"
install -D -m 600 "$root/etc/shadow" "$root/usr/share/r69-openssh/shadow.initial"
ln -snf /mnt/overlay/etc/haos-auth/passwd "$root/etc/passwd"
ln -snf /mnt/overlay/etc/haos-auth/shadow "$root/etc/shadow"
