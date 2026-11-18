#!/usr/bin/env bash
# Run inside the HAOS build container, using its cross compiler and host tools.
set -euo pipefail
if [[ $# != 4 || ( $3 != sd && $3 != emmc ) ]]; then
    echo "Usage: $0 HOST_DIR CACHE_DIR sd|emmc OUTPUT_DIR" >&2
    exit 2
fi
host=$(realpath "$1")
cache=$(realpath "$2")
medium=$3
mkdir -p "$4"
out=$(realpath "$4")
board=$(cd "$(dirname "$0")/.." && pwd)
archive=$cache/dl/uboot/u-boot-2026.04.tar.bz2
echo "ac7c04b8b7004923b00a4e5d6699c5df4d21233bac9fda690d8cfbc209fff2fd  $archive" | sha256sum -c -
work=$(mktemp -d "$out/.proper.XXXXXX")
trap 'rm -rf "$work"' EXIT
tar -xf "$archive" -C "$work"
cd "$work/u-boot-2026.04"
for fix in "$board/uboot-proper/patches/"*.patch; do
    patch -p1 < "$fix"
done
cp "$board/uboot-proper/r69max-rk3528-auto_defconfig" configs/r69max-rk3528_defconfig
if [[ $medium == emmc ]]; then
    sed -i 's/setenv devnum 1; if fatload mmc 1:1/setenv devnum 0; if fatload mmc 0:1/' configs/r69max-rk3528_defconfig
fi
cp "$board/uboot-proper/rk3528-r69max.dts" arch/arm/dts/
export CROSS_COMPILE="$host/bin/aarch64-buildroot-linux-gnu-"
export PATH="$host/bin:$PATH"
export BISON_PKGDATADIR="$host/share/bison"
export LD_LIBRARY_PATH="$host/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
make r69max-rk3528_defconfig
make NO_PYTHON=1 -j"${R69_UBOOT_JOBS:-4}" HOSTCFLAGS="-I$host/include" HOSTLDFLAGS="-L$host/lib -Wl,-rpath,$host/lib" u-boot.bin
for config in CONFIG_CMD_SQUASHFS=y CONFIG_FS_SQUASHFS=y CONFIG_LZO=y CONFIG_CMD_BOOTI=y CONFIG_CMD_FS_GENERIC=y; do
    grep -qx "$config" .config
done
tools/mkimage -A arm64 -O u-boot -T standalone -C none -a 0x00800000 -e 0x00800000 -n "R69MAX $medium A/B proper" -d u-boot.bin "$out/u-boot-r69max-auto.img"
python3 - "$board/uboot-proper/handoff.ush" "$out" "$medium" <<'PY'
from pathlib import Path
import re,sys,zlib
source,out,medium=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
image=(out/'u-boot-r69max-auto.img').read_bytes()
crc=zlib.crc32(image)
s=source.read_text()
# All lengths and both byte orders are derived from the image just built.
s=s.replace('0xa4d10',hex(len(image))).replace('0x35fbcbcb',f'0x{crc:08x}').replace('0xcbcbfb35',f'0x{int.from_bytes(crc.to_bytes(4,"big"),"little"):08x}')
if medium=='emmc': s=s.replace('mmc 1:1','mmc 0:1')
(out/'handoff.ush').write_text(s)
PY
tools/mkimage -A arm64 -O linux -T script -C none -n "R69MAX proper handoff" -d "$out/handoff.ush" "$out/boot.scr"
tools/mkimage -A arm64 -O linux -T script -C none -n "R69MAX A/B" -d "$board/uboot-ab.ush" "$out/haos-boot.scr"
tools/mkimage -A arm64 -O linux -T script -C none -n "R69MAX rescue slot A" -d "$board/uboot-boot.ush" "$out/boot-vendor.scr"
cp .config "$out/proper.config"
(cd "$out" && sha256sum u-boot-r69max-auto.img boot.scr haos-boot.scr boot-vendor.scr > proper-build.sha256)
