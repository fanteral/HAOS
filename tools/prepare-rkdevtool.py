#!/usr/bin/env python3
"""Prepare a HAOS RK3528 image for Rockchip RKDevTool (Windows).

The RK3528-Motherboard keeps vendor data in eMMC sectors [7168, 10240).
RKDevTool has no equivalent of flash-emmc.py's automatic preserve/read-back
logic, but it can write raw files at absolute sector addresses when
"强制按地址写" (Force to write by address) is enabled. This script splits the
image into the two ranges that must be written:

  rkdevtool-head.img:    sectors [0, 7168)
  rkdevtool-system.img:  sectors [10240, end)

In RKDevTool's "下载镜像" tab the head file gets address 0x00000000 and the
system file gets address 0x00002800 (addresses are 512-byte sectors, not
bytes). Sectors [7168, 10240) are never written.
"""
import argparse
import hashlib
import lzma
from pathlib import Path

PRESERVE_LOW = 7168
PRESERVE_HIGH = 10240
SECTOR = 512
CHUNK = 16 * 1024 * 1024
HEAD_ADDRESS = 0x00000000
SYSTEM_ADDRESS = 0x00002800  # 10240 sectors


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def copy_exact(source, destination, length):
    remaining = length
    while remaining:
        data = source.read(min(CHUNK, remaining))
        if not data:
            raise ValueError("image ended before the expected length")
        destination.write(data)
        remaining -= len(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="haos_rk3528-motherboard-*.img or .img.xz")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("."),
        help="directory for the generated files (default: current directory)",
    )
    args = parser.parse_args()

    image = args.image.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    if not image.is_file():
        raise ValueError(f"image not found: {image}")
    output_dir.mkdir(parents=True, exist_ok=True)

    head_path = output_dir / "rkdevtool-head.img"
    system_path = output_dir / "rkdevtool-system.img"
    opener = lzma.open if image.suffix.lower() == ".xz" else open
    gap_length = (PRESERVE_HIGH - PRESERVE_LOW) * SECTOR
    total = 0

    print(f"Reading {image.name} ...")
    with opener(image, "rb") as source:
        with head_path.open("wb") as head:
            copy_exact(source, head, PRESERVE_LOW * SECTOR)
        total += PRESERVE_LOW * SECTOR

        remaining = gap_length
        while remaining:
            data = source.read(min(CHUNK, remaining))
            if not data:
                raise ValueError("image ended inside the preserved sector range")
            if any(data):
                raise ValueError(
                    "image has non-zero data in the preserved sectors "
                    f"[{PRESERVE_LOW},{PRESERVE_HIGH}); refusing to split it"
                )
            remaining -= len(data)
        total += gap_length

        with system_path.open("wb") as system:
            while data := source.read(CHUNK):
                system.write(data)
                total += len(data)

    if total % SECTOR:
        raise ValueError("image size is not a multiple of 512 bytes")
    if total <= PRESERVE_HIGH * SECTOR:
        raise ValueError("image is too small for the RK3528 boot layout")

    print("Generated files:")
    print(f"  {head_path}")
    print(f"    address {HEAD_ADDRESS:#010x} (sectors), {head_path.stat().st_size} bytes")
    print(f"    sha256 {sha256(head_path)}")
    print(f"  {system_path}")
    print(f"    address {SYSTEM_ADDRESS:#010x} (sectors), {system_path.stat().st_size} bytes")
    print(f"    sha256 {sha256(system_path)}")
    print()
    print("RKDevTool: use the '下载镜像' tab with '强制按地址写' enabled.")
    print("Set the Loader row to tools/usb-loader.bin and keep its RAM address")
    print("(commonly 0xCCCCCCCC). Add the two files above with these addresses:")
    print(f"  rkdevtool-head.img    -> {HEAD_ADDRESS:#010x}")
    print(f"  rkdevtool-system.img  -> {SYSTEM_ADDRESS:#010x}")
    print("Do not add a row for sectors [7168, 10240); that is the vendor area.")


if __name__ == "__main__":
    main()
