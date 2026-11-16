#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

cd "$(dirname "$0")"
repo=$PWD
board=$repo/buildroot-external/board/rockchip/rk3528_r69max
out=$repo/output_rk3528_r69max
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
mkdir "$work/package"
tar -xf "$cache/dl/uboot/u-boot-2026.04.tar.bz2" -C "$work"
src=$work/u-boot-2026.04
sed 's/setenv devnum 1; if fatload mmc 1:1/setenv devnum 0; if fatload mmc 0:1/' \
    "$board/uboot-proper/r69max-rk3528-auto_defconfig" > "$src/configs/r69max-rk3528_defconfig"
cp "$board/uboot-proper/rk3528-r69max.dts" "$src/arch/arm/dts/"
docker run --rm --user "$(id -u):$(id -g)" --entrypoint /bin/bash \
    -v "$repo:/build:ro" -v "$src:/work" hassos:local -ec '
cd /work
export CROSS_COMPILE=/build/output_rk3528_r69max/host/bin/aarch64-buildroot-linux-gnu-
export PATH=/build/output_green/host/bin:$PATH
export BISON_PKGDATADIR=/build/output_green/host/share/bison
make r69max-rk3528_defconfig
grep -q "setenv devnum 0; if fatload mmc 0:1" .config
make -j4 HOSTCFLAGS="-I/build/output_green/host/include" HOSTLDFLAGS="-L/build/output_green/host/lib -Wl,-rpath,/build/output_green/host/lib" u-boot.bin
tools/mkimage -A arm64 -O u-boot -T standalone -C none -a 0x00800000 -e 0x00800000 -n "R69MAX eMMC U-Boot proper" -d u-boot.bin u-boot-r69max-auto.img
'
python3 - "$board/uboot-proper/handoff.ush" "$src" <<'PY'
from pathlib import Path
import sys
import zlib

source, directory = map(Path, sys.argv[1:])
image = (directory / "u-boot-r69max-auto.img").read_bytes()
crc = zlib.crc32(image)
swapped = int.from_bytes(crc.to_bytes(4, "big"), "little")
script = source.read_text()
for old, new in (
    ("mmc 1:1", "mmc 0:1"),
    ("0xa4d10", f"{len(image):#x}"),
    ("0x35fbcbcb", f"{crc:#010x}"),
    ("0xcbcbfb35", f"{swapped:#010x}"),
):
    if old not in script:
        raise SystemExit(f"Expected handoff template value: {old}")
    script = script.replace(old, new)
(directory / "handoff-emmc.ush").write_text(script)
PY
cp "$board/uboot-boot.ush" "$src/slot-a.ush"
docker run --rm --user "$(id -u):$(id -g)" --entrypoint /bin/bash \
    -v "$src:/work" -v "$repo:/build:ro" hassos:local -ec '
cd /work
export LD_LIBRARY_PATH=/build/output_green/host/lib
tools/mkimage -A arm64 -O linux -T script -C none -n "R69MAX eMMC handoff" -d handoff-emmc.ush boot.scr
tools/mkimage -A arm64 -O linux -T script -C none -n "R69MAX HAOS slot A" -d slot-a.ush haos-boot.scr
cp haos-boot.scr boot-vendor.scr
'
image=$work/package/haos-r69max-emmc.img
xz -dc "$input" > "$image"
[[ $(sgdisk -i 1 "$image" | awk '/^First sector:/{print $3}') = 32768 ]]
fat="$image@@16777216"
for f in boot.scr boot-vendor.scr haos-boot.scr u-boot-r69max-auto.img; do
    mcopy -o -i "$fat" "$src/$f" "::/$f"
done
sgdisk --resize-table=32 --move-second-header "$image"
sgdisk --verify "$image"
[[ $(sgdisk --print "$image" | awk '/Partition table holds up to/{print $6}') = 32 ]]
cp "$board/install-emmc-image.sh" "$work/package/"
(cd "$work/package" && sha256sum haos-r69max-emmc.img install-emmc-image.sh > SHA256SUMS)
mv "$work/package" "$bundle"
printf 'U disk bundle: %s\n' "$bundle"
