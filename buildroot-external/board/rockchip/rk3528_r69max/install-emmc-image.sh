#!/bin/sh
set -eu
export LC_ALL=C

fail() { printf '%s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run from the HAOS host root shell."
case "$#:${1:-}:${2:-}" in
    1:--confirm:|2:--confirm:--resume) ;;
    *) fail "Usage: sh install-emmc-image.sh --confirm [--resume]" ;;
esac

target=
for path in /sys/class/block/mmcblk*; do
    name=${path##*/}
    case "${name#mmcblk}" in ""|*[!0-9]*) continue ;; esac
    candidate="/dev/$name"
    [ -b "$candidate" ] || continue
    [ "$(lsblk -dn -o TYPE "$candidate")" = disk ] || continue
    [ -r "$path/device/type" ] || continue
    [ "$(cat "$path/device/type")" = MMC ] || continue
    [ -z "$target" ] || fail "More than one eMMC found."
    target=$candidate
done
[ -n "$target" ] || fail "No eMMC user area found."
root=$(findmnt -n -o SOURCE --mountpoint /)
boot_disk=$(lsblk -dn -o PKNAME "$root")
[ -n "$boot_disk" ] && [ "$(cat "/sys/class/block/$boot_disk/device/type")" = SD ] \
    || fail "The HAOS root filesystem must be on SD."
for mount_path in /mnt/boot /mnt/data /mnt/overlay; do
    source=$(findmnt -n -o SOURCE --mountpoint "$mount_path") || fail "$mount_path is not mounted."
    [ "$(lsblk -dn -o PKNAME "$source")" = "$boot_disk" ] \
        || fail "Mixed boot media: $mount_path is on $source. Boot a maintenance SD image that mounts all HAOS partitions from SD."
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
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS "$target"
printf 'Confirmed eMMC %s. Replacing its partitions.\n' "$target"

loader_checksum() (
    set -o pipefail
    dd if="$target" bs=512 skip=34 count=$((first - 34)) status=none | sha256sum
)

loader_before=$(loader_checksum)
if [ "${2:-}" != --resume ]; then
    printf '%s\n' 'Writing HAOS partitions...'
    dd if="$image" of="$target" bs=4M skip="$offset" seek="$offset" count="$bytes" \
        iflag=skip_bytes,count_bytes oflag=seek_bytes conv=notrunc,fsync
fi
blockdev --flushbufs "$target"

payload_checksum() (
    set -o pipefail
    dd if="$1" bs=4M skip="$offset" count="$bytes" \
        iflag=skip_bytes,count_bytes,fullblock status=none | sha256sum
)

printf '%s\n' 'Verifying HAOS partitions...'
image_checksum=$(payload_checksum "$image")
target_checksum=$(payload_checksum "$target")
[ "$image_checksum" = "$target_checksum" ] || fail "Partition contents differ. Run again without --resume to rewrite."
printf '%s\n' 'Installing GPT and assigning distinct eMMC partition UUIDs...'
sgdisk --replicate="$target" "$image"
sgdisk --move-second-header --randomize-guids "$target"
sync
blockdev --flushbufs "$target"
loader_after=$(loader_checksum)
[ "$loader_before" = "$loader_after" ] || fail "Reserved loader area checksum changed."
verify=$(sgdisk --verify "$target")
printf '%s\n' "$verify"
printf '%s\n' "$verify" | grep -q "No problems found" || fail "GPT verification failed."
sgdisk --print "$target"
printf '%s\n' 'Installation verified. Shut down, remove SD and USB, then power on.'
