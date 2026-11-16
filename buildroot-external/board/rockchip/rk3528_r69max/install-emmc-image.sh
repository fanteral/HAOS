#!/bin/sh
set -eu
export LC_ALL=C

fail() { printf '%s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run from the HAOS host root shell."
[ "$#" = 1 ] || fail "Usage: sh install-emmc-image.sh /dev/mmcblkN"
case "$1" in /dev/mmcblk[0-9]*) target=$1 ;; *) fail "Expected an eMMC user area device." ;; esac
[ -b "$target" ] || fail "Target is not a block device."
name=${target#/dev/}
[ "$(lsblk -dn -o TYPE "$target")" = disk ] || fail "Target is not a whole disk."
[ "$(cat "/sys/class/block/$name/device/type")" = MMC ] || fail "Target is not eMMC."
boot=$(findmnt -n -o SOURCE /mnt/boot)
boot_disk=$(lsblk -dn -o PKNAME "$boot")
[ "$(cat "/sys/class/block/$boot_disk/device/type")" = SD ] || fail "Boot HAOS from SD first."
for mount_path in /mnt/data /mnt/overlay; do
    source=$(findmnt -n -o SOURCE --mountpoint "$mount_path")
    [ "$(lsblk -dn -o PKNAME "$source")" = "$boot_disk" ] || fail "$mount_path is not on the boot SD."
done
if lsblk -nr -o MOUNTPOINTS "$target" | grep -q '[^[:space:]]'; then
    fail "Unmount all target partitions and disable any target swap first."
fi
for device in $(lsblk -nr -o KNAME "$target"); do
    [ -z "$(ls -A "/sys/class/block/$device/holders")" ] || fail "$device is in use."
done

cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
image=haos-r69max-emmc.img
[ "$(blockdev --getss "$target")" -eq 512 ] || fail "Expected 512-byte logical sectors."
[ "$(blockdev --getsize64 "$target")" -ge "$(stat -c %s "$image")" ] || fail "Target is too small."
first=$(sgdisk -i 1 "$image" | awk '/^First sector:/{print $3}')
last=$(sgdisk -i 8 "$image" | awk '/^Last sector:/{print $3}')
[ "$first" = 32768 ] && [ "$last" -gt "$first" ] || fail "Unexpected image partition boundaries."
offset=$((first * 512))
bytes=$(((last + 1 - first) * 512))
cid=$(cat "/sys/class/block/$name/device/cid")
[ -n "$cid" ] || fail "Could not read target CID."
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS "$target"
printf 'This replaces all partitions on %s. Type its CID %s to continue: ' "$target" "$cid"
read -r confirmation
[ "$confirmation" = "$cid" ] || fail "Target confirmation did not match."

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dd if="$target" of="$tmp/loader.before" bs=512 skip=34 count=$((first - 34)) status=none
printf '%s\n' 'Writing HAOS partitions and verifying data...'
dd if="$image" of="$target" bs=4M skip="$offset" seek="$offset" count="$bytes" \
    iflag=skip_bytes,count_bytes oflag=seek_bytes conv=notrunc,fsync
blockdev --flushbufs "$target"
cmp -n "$bytes" "$image" "$target" "$offset" "$offset"
printf '%s\n' 'Installing GPT and assigning distinct eMMC partition UUIDs...'
sgdisk --replicate="$target" "$image"
sgdisk --move-second-header --randomize-guids "$target"
sync
blockdev --flushbufs "$target"
cmp -n $(((first - 34) * 512)) "$tmp/loader.before" "$target" 0 $((34 * 512))
verify=$(sgdisk --verify "$target")
printf '%s\n' "$verify"
printf '%s\n' "$verify" | grep -q "No problems found" || fail "GPT verification failed."
sgdisk --print "$target"
printf '%s\n' 'Installation verified. Shut down, remove SD and USB, then power on.'
