#!/usr/bin/env python3
"""First-flash an eMMC-boot Home Assistant OS image for RK3528-Motherboard.

The device must be connected through its USB MaskROM/Loader interface. The
image is written in two pieces so that the vendor/RKSS reserved sectors
[7168, 10240) are left untouched. A boot-prefix backup is always saved
before the first write, and every written sector is read back and compared.
"""
import argparse
import lzma
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PRESERVE_LOW = 7168
PRESERVE_HIGH = 10240
SECTOR = 512
CHUNK = 16 * 1024 * 1024
HERE = Path(__file__).resolve().parent
ERROR_RE = re.compile(r"\b(?:failed|failure|error|invalid)\b", re.I)


def say(message):
    print(message, flush=True)


def sha256(path):
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while data := stream.read(CHUNK):
            digest.update(data)
    return digest.hexdigest()


def copy_exact(stream, destination, length):
    remaining = length
    while remaining:
        data = stream.read(min(CHUNK, remaining))
        if not data:
            raise ValueError("image ended before the expected length")
        destination.write(data)
        remaining -= len(data)


def split_image(image, work):
    """Split img[.xz] into the written ranges and check the skipped range."""
    opener = lzma.open if image.suffix.lower() == ".xz" else open
    head = work / "image-head.bin"
    system = work / "image-system.bin"
    gap_length = (PRESERVE_HIGH - PRESERVE_LOW) * SECTOR
    total = 0
    gap_seen = 0
    gap_nonzero = False

    say(f"Preparing image segments from {image.name} ...")
    with opener(image, "rb") as source:
        with head.open("wb") as destination:
            copy_exact(source, destination, PRESERVE_LOW * SECTOR)
        total += PRESERVE_LOW * SECTOR
        while gap_seen < gap_length:
            data = source.read(min(CHUNK, gap_length - gap_seen))
            if not data:
                raise ValueError("image ended inside the preserved sector range")
            if any(data):
                gap_nonzero = True
            gap_seen += len(data)
        if gap_nonzero:
            raise ValueError(
                "image has non-zero data in the preserved sectors "
                f"[{PRESERVE_LOW},{PRESERVE_HIGH}); refusing to skip it"
            )
        total += gap_seen
        with system.open("wb") as destination:
            while data := source.read(CHUNK):
                destination.write(data)
                total += len(data)

    if total % SECTOR:
        raise ValueError("image size is not a multiple of 512 bytes")
    if total <= PRESERVE_HIGH * SECTOR:
        raise ValueError("image is too small for the RK3528 boot layout")
    say(
        f"Image size {total} bytes; head {head.stat().st_size} bytes, "
        f"system {system.stat().st_size} bytes, preserved range is zero."
    )
    return head, system, total


class DeviceError(RuntimeError):
    pass


class Device:
    def __init__(self, tool, log_path):
        self.tool = tool
        self.log_path = log_path
        self.location = None
        self.log_path.write_text("", encoding="utf-8")

    def run(self, *args, timeout=60):
        command = [str(self.tool), *[str(arg) for arg in args]]
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            cwd=self.tool.parent,
        )
        output = result.stdout.decode("utf-8", errors="replace")
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n{command}\n{output}")
        if result.returncode or ERROR_RE.search(output):
            raise DeviceError(
                f"{args[0]} failed (exit {result.returncode}): {output[-1500:]}"
            )
        return output

    def one(self, allow_absent=False):
        try:
            listing = self.run("ld", timeout=10)
        except (DeviceError, subprocess.TimeoutExpired):
            if allow_absent:
                return None
            raise DeviceError(
                "No Rockchip flashing device found; check the USB cable, "
                "power and MaskROM/Loader mode."
            ) from None
        lines = [
            line for line in listing.splitlines() if re.search(r"\bDevNo\s*=", line, re.I)
        ]
        if not lines:
            if allow_absent:
                return None
            raise DeviceError("No Rockchip flashing device found.")
        if len(lines) != 1:
            raise DeviceError("More than one Rockchip device is connected.")
        match = re.search(
            r"Vid=0x([0-9a-f]+),Pid=0x([0-9a-f]+),LocationID=([0-9a-f]+)"
            r"\s+(Maskrom|Loader)\s*$",
            lines[0],
            re.I,
        )
        if not match or tuple(int(value, 16) for value in match.groups()[:2]) != (
            0x2207,
            0x350C,
        ):
            raise DeviceError("The connected device is not an RK3528: " + lines[0])
        location = match.group(3).lower()
        if self.location is not None and self.location != location:
            raise DeviceError("The USB physical location changed; reconnect the box.")
        self.location = location
        return match.group(4).lower()

    def wait_for_maskrom(self):
        for _ in range(20):
            if self.one(allow_absent=True) == "maskrom":
                return
            time.sleep(1)
        raise DeviceError("The device did not enter MaskROM mode.")

    def wait_for_storage(self):
        for _ in range(30):
            self.one(allow_absent=True)
            try:
                info = self.run("rfi", timeout=5)
                if "Sectors" in info:
                    return info
            except (DeviceError, subprocess.TimeoutExpired):
                pass
            time.sleep(1)
        raise DeviceError("eMMC storage did not become ready after loading the loader.")

    def read(self, sector, length, path):
        if length % SECTOR:
            raise ValueError("read length is not sector aligned")
        if path.exists():
            path.unlink()
        self.run("rl", sector, length // SECTOR, path, timeout=180)
        if not path.is_file() or path.stat().st_size != length:
            raise DeviceError(f"readback of sector {sector} was incomplete")
        return path.read_bytes()


def verify_segment(device, segment, start_sector, work, label):
    """Read back a segment and repair only sectors that fail a re-read."""
    size = segment.stat().st_size
    offset = 0
    reread = 0
    repaired = 0

    with segment.open("rb") as source:
        while offset < size:
            expected = source.read(CHUNK)
            if not expected:
                break
            device.one()
            actual = device.read(
                start_sector + offset // SECTOR, len(expected), work / "readback.bin"
            )
            if actual != expected:
                for index in range(0, len(expected), SECTOR):
                    wanted = expected[index : index + SECTOR]
                    if actual[index : index + SECTOR] == wanted:
                        continue
                    sector = start_sector + (offset + index) // SECTOR
                    for _ in range(3):
                        if device.read(sector, SECTOR, work / "sector.bin") == wanted:
                            break
                    else:
                        repair = work / "repair.bin"
                        repair.write_bytes(wanted)
                        for _ in range(3):
                            device.one()
                            device.run("wl", sector, repair, timeout=180)
                            if device.read(sector, SECTOR, work / "sector.bin") == wanted:
                                repaired += 1
                                break
                        else:
                            raise DeviceError(
                                f"sector {sector} still differs after rewriting"
                            )
                    reread += 1
                    if reread > 4096:
                        raise DeviceError(
                            "too many unstable sectors; check power and the USB cable"
                        )
            offset += len(expected)
            say(
                f"{label} readback {offset * 100 // size}% "
                f"(rechecked {reread}, repaired {repaired})"
            )
    return reread, repaired


def flash(device, loader, work, head, system, image_size):
    mode = device.one()
    running_agent = False
    if mode == "maskrom":
        try:
            running_agent = "Sectors" in device.run("rfi", timeout=3)
        except (DeviceError, subprocess.TimeoutExpired):
            pass
    if mode == "loader" or running_agent:
        say("Resetting the previous download agent and entering MaskROM ...")
        device.run("rd", 3)
        time.sleep(1)
        device.wait_for_maskrom()

    say(f"Downloading the RAM loader {loader.name} ...")
    device.run("db", loader)
    info = device.wait_for_storage()
    chip = device.run("rci")
    if not re.search(r"38\s+32\s+35\s+33\b", chip):
        raise DeviceError("The reported chip is not RK3528; refusing to write.")
    sizes = re.findall(r"Flash Size:\s*(\d+)\s+Sectors", info, re.I)
    if len(sizes) != 1 or int(sizes[0]) * SECTOR < image_size:
        raise DeviceError("eMMC capacity is too small or could not be read.")

    backup = Path.cwd() / ("device-backup-" + time.strftime("%Y%m%d-%H%M%S"))
    backup.mkdir()
    say(f"Saving the boot prefix and vendor area to {backup} ...")
    before = device.read(0, CHUNK, backup / "boot-prefix.bin")
    if device.read(0, len(before), backup / "boot-prefix-confirm.bin") != before:
        raise DeviceError("The two boot-prefix reads differ; check power/USB first.")
    vendor_area = before[PRESERVE_LOW * SECTOR : PRESERVE_HIGH * SECTOR]
    (backup / "vendor-reserved.bin").write_bytes(vendor_area)
    if not any(vendor_area):
        say("Warning: the factory vendor-reserved area is all zero.")

    say("Writing the first segment; do not disconnect power or USB ...")
    device.one()
    device.run("wl", 0, head, timeout=1800)
    verify_segment(device, head, 0, work, "head")
    say("Writing the second segment; do not disconnect power or USB ...")
    device.one()
    device.run("wl", PRESERVE_HIGH, system, timeout=1800)
    verify_segment(device, system, PRESERVE_HIGH, work, "system")

    after = device.read(
        PRESERVE_LOW,
        len(vendor_area),
        work / "vendor-reserved-after.bin",
    )
    if after != vendor_area:
        raise DeviceError("The preserved vendor/RKSS area changed; not rebooting.")

    say("FLASH_OK: all written sectors verified and the vendor area is unchanged.")
    device.one()
    device.run("rd")
    say("Remove the flashing cable and power the box with its normal supply.")


def default_tool():
    system = {"Darwin": "macos", "Linux": "linux"}.get(platform.system())
    machine = platform.machine()
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "AMD64": "amd64"}.get(
        machine
    )
    if not system or not arch:
        return None
    return HERE / "rkdeveloptool" / f"{system}-{arch}" / "rkdeveloptool"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="haos_rk3528-motherboard-*.img or .img.xz")
    parser.add_argument("--tool", type=Path, help="path to a compatible rkdeveloptool")
    parser.add_argument("--loader", type=Path, default=HERE / "usb-loader.bin")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args(argv)

    image = args.image.expanduser().resolve()
    loader = args.loader.expanduser().resolve()
    tool = (args.tool.expanduser().resolve() if args.tool else default_tool())
    if not image.is_file():
        raise ValueError(f"image not found: {image}")
    if not loader.is_file():
        raise ValueError(f"RAM loader not found: {loader}")
    if not tool or not tool.is_file():
        raise ValueError(
            "No rkdeveloptool for this host is bundled; pass --tool with a "
            "compatible command-line rkdeveloptool."
        )

    say("RK3528-Motherboard eMMC first flash")
    say(f"image: {image}")
    say(f"loader: {loader} (sha256 {sha256(loader)})")
    say(f"tool: {tool} (sha256 {sha256(tool)})")
    say(
        "This writes the whole eMMC except sectors "
        f"[{PRESERVE_LOW},{PRESERVE_HIGH}); existing data will be replaced. "
        "Check that the device is actually this RK3528-Motherboard variant."
    )
    if not args.yes:
        try:
            answer = input("Type y and press Enter to continue: ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "y":
            say("Cancelled; nothing was changed.")
            return

    with tempfile.TemporaryDirectory(prefix="rk3528-flash-") as name:
        work = Path(name)
        head, system, image_size = split_image(image, work)
        device = Device(tool, Path.cwd() / "flash-emmc.log")
        mode = device.one()
        say(f"Found RK3528 at USB location {device.location} in {mode} mode.")
        flash(device, loader, work, head, system, image_size)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted; if writing started, re-enter MaskROM before retrying.", file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, DeviceError, subprocess.SubprocessError) as error:
        print("Flashing failed: " + str(error), file=sys.stderr)
        sys.exit(1)
