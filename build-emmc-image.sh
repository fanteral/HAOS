#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")"
repo=$PWD
board=$repo/buildroot-external/board/rockchip/rk3528_r69max
cache=${CACHE_DIR:-$HOME/hassos-cache}
if [[ $# != 2 ]]; then
    echo "Usage: $0 HAOS_IMG_XZ NEW_BUNDLE_DIRECTORY" >&2
    exit 2
fi
input=$(realpath "$1")
bundle=$(realpath -m "$2")
[[ -f $input && ! -e $bundle ]]
work=$(mktemp -d "$(dirname "$bundle")/.r69-emmc.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/package" "$work/proper"
image=$work/package/haos-r69max-emmc.img
xz -dc "$input" > "$image"
[[ $(sgdisk -i 1 "$image" | awk '/^First sector:/{print $3}') = 32768 ]]
fat="$image@@16777216"
if ! mtype -i "$fat" ::/r69-ab-layout.txt | grep -qx 'r69-ab-v1'; then
    echo 'Rebuild the HAOS image with paired kernel/DTB A/B support first.' >&2
    exit 1
fi
docker run --rm --user "$(id -u):$(id -g)" --entrypoint /bin/bash \
    -v "$repo:/build:ro" -v "$cache:/cache:ro" -v "$work/proper:/proper" hassos:local -ec '
    bash /build/buildroot-external/board/rockchip/rk3528_r69max/uboot-proper/build.sh /build/output_rk3528_r69max/host /cache emmc /proper
'
for f in boot.scr boot-vendor.scr haos-boot.scr u-boot-r69max-auto.img; do
    mcopy -o -i "$fat" "$work/proper/$f" "::/$f"
done
sgdisk --resize-table=32 --move-second-header "$image"
sgdisk --verify "$image"
[[ $(sgdisk --print "$image" | awk '/Partition table holds up to/{print $6}') = 32 ]]
cp "$board/install-emmc-image.sh" "$work/package/"
(cd "$work/package" && sha256sum haos-r69max-emmc.img install-emmc-image.sh > SHA256SUMS)
mv "$work/package" "$bundle"
printf 'U disk bundle: %s\n' "$bundle"
