#!/usr/bin/env python3
"""Prepare a HAOS RK3528 image for Rockchip RKDevTool (Windows).

The RK3528-Motherboard keeps vendor data in eMMC sectors [7168, 10240).
RKDevTool has no equivalent of flash-emmc.py's automatic preserve/read-back
logic, but it can write raw files at absolute sector addresses when
"强制按地址写" (Force to write by address) is enabled.

Two modes are available:

* Default: split the image into the two ranges that must be written:
    rkdevtool-head.img:    sectors [0, 7168)     -> 0x00000000
    rkdevtool-system.img:  sectors [10240, end)  -> 0x00002800
  Sectors [7168, 10240) are never written.

* --vendor FILE: FILE is a raw copy of sectors [7168, 10240) (3 MiB), or a
  backup that starts at sector 0 and is at least 5 MiB (for example the 16 MiB
  backup from RKDevTool's 导出镜像). The vendor range is copied into the image
  and a single full image is produced:
    rkdevtool-full.img -> 0x00000000
  The full image then contains device-specific data; keep it private.

RKDevTool addresses are 512-byte sectors (not bytes).
"""
import argparse
import hashlib
import lzma
from pathlib import Path

PRESERVE_LOW = 7168
PRESERVE_HIGH = 10240
SECTOR = 512
CHUNK = 16 * 1024 * 1024
GAP_LENGTH = (PRESERVE_HIGH - PRESERVE_LOW) * SECTOR
HEAD_ADDRESS = 0x00000000
SYSTEM_ADDRESS = 0x00002800  # 10240 sectors
FULL_ADDRESS = 0x00000000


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


def read_vendor_region(path):
    """Return sectors [7168, 10240) from a vendor-region or full backup."""
    size = path.stat().st_size
    if size == GAP_LENGTH:
        offset = 0
    elif size >= PRESERVE_HIGH * SECTOR:
        offset = PRESERVE_LOW * SECTOR
    else:
        raise ValueError(
            "vendor backup is too small: expected a 3 MiB copy of sectors "
            "[7168,10240) or a backup starting at sector 0 and at least 5 MiB"
        )
    with path.open("rb") as stream:
        stream.seek(offset)
        region = stream.read(GAP_LENGTH)
    if len(region) != GAP_LENGTH:
        raise ValueError("vendor backup ended before sectors [7168,10240) were read")
    return region


def consume_zero_gap(source):
    remaining = GAP_LENGTH
    while remaining:
        data = source.read(min(CHUNK, remaining))
        if not data:
            raise ValueError("image ended inside the preserved sector range")
        if any(data):
            raise ValueError(
                "image has non-zero data in the preserved sectors "
                f"[{PRESERVE_LOW},{PRESERVE_HIGH}); refusing to write it"
            )
        remaining -= len(data)


def validate_size(total):
    if total % SECTOR:
        raise ValueError("image size is not a multiple of 512 bytes")
    if total <= PRESERVE_HIGH * SECTOR:
        raise ValueError("image is too small for the RK3528 boot layout")


def write_full_image(image, opener, output_dir, vendor_region):
    full_path = output_dir / "rkdevtool-full.img"
    total = 0
    with opener(image, "rb") as source:
        with full_path.open("wb") as full:
            copy_exact(source, full, PRESERVE_LOW * SECTOR)
            total += PRESERVE_LOW * SECTOR
            consume_zero_gap(source)
            total += GAP_LENGTH
            full.write(vendor_region)
            while data := source.read(CHUNK):
                full.write(data)
                total += len(data)
    validate_size(total)
    return full_path


def write_split_image(image, opener, output_dir):
    head_path = output_dir / "rkdevtool-head.img"
    system_path = output_dir / "rkdevtool-system.img"
    total = 0
    with opener(image, "rb") as source:
        with head_path.open("wb") as head:
            copy_exact(source, head, PRESERVE_LOW * SECTOR)
        total += PRESERVE_LOW * SECTOR
        consume_zero_gap(source)
        total += GAP_LENGTH
        with system_path.open("wb") as system:
            while data := source.read(CHUNK):
                system.write(data)
                total += len(data)
    validate_size(total)
    return head_path, system_path


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("image", type=Path, help="haos_rk3528-motherboard-*.img or .img.xz")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("."),
        help="directory for the generated files (default: current directory)",
    )
    parser.add_argument(
        "--vendor",
        type=Path,
        help=(
            "merge a backup of sectors [7168,10240) (3 MiB) or a backup starting "
            "at sector 0 (>= 5 MiB, e.g. the 16 MiB export) into one full image"
        ),
    )
    args = parser.parse_args()

    image = args.image.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    if not image.is_file():
        raise ValueError(f"image not found: {image}")
    output_dir.mkdir(parents=True, exist_ok=True)
    opener = lzma.open if image.suffix.lower() == ".xz" else open

    if args.vendor:
        vendor_path = args.vendor.expanduser().resolve()
        if not vendor_path.is_file():
            raise ValueError(f"vendor backup not found: {vendor_path}")
        vendor_region = read_vendor_region(vendor_path)
        full_path = write_full_image(image, opener, output_dir, vendor_region)
        print("Generated file:")
        print(f"  {full_path}")
        print(f"    address {FULL_ADDRESS:#010x} (sectors), {full_path.stat().st_size} bytes")
        print(f"    sha256 {sha256(full_path)}")
        print()
        print("RKDevTool: use the '下载镜像' tab with '强制按地址写' enabled.")
        print("Set the Loader row to tools/usb-loader.bin and keep its RAM address")
        print("(commonly 0xCCCCCCCC). Add this single image row:")
        print(f"  rkdevtool-full.img -> {FULL_ADDRESS:#010x}")
        print("The image now contains this device's vendor/RKSS data; keep it private.")
        return

    head_path, system_path = write_split_image(image, opener, output_dir)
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
