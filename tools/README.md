# Host tools for RK3528-Motherboard first flash

The board boots from eMMC and has no SD/TF slot. The first installation must
therefore use the USB MaskROM/Loader interface. The files here make that
process independent of the original vendor download package:

- `usb-loader.bin` — RAM download loader loaded with `rkdeveloptool db`
  (547264 bytes, SHA256
  `7eaf294dd9f7e569e5788f91925fad443455a91d5153cffbe1c58f6038562239`)
- `rkdeveloptool/macos-arm64/rkdeveloptool` — macOS arm64 command-line tool
  (SHA256
  `1a328d45b3fc840e254cfb4ba410549f2e8003c0323f12350fd0048c430aca14`), with
  its license and source archive in the same directory
- `flash-emmc.py` — the first-flash wrapper used below
- `prepare-rkdevtool.py` — splits the compressed image into the two raw ranges
  needed by Rockchip RKDevTool on Windows

The loader and macOS tool were extracted unmodified from the vendor 18.3
first-flash package. The persistent first-stage bootloader written into the
HAOS image is kept in
`buildroot-external/board/rockchip/rk3528_motherboard/loader/` and is
documented there with its own hashes.

## Usage

Build and download `haos_rk3528-motherboard-<version>.img.xz`, then connect the
box through USB in MaskROM/Loader mode and run:

```sh
python3 tools/flash-emmc.py haos_rk3528-motherboard-19.0.img.xz
```

The script:

1. streams and decompresses the image, splitting it into the two ranges
   `[0,7168)` and `[10240,end)`;
2. checks that the skipped range `[7168,10240)` in the image is all zero;
3. verifies the RK3528 USB ID and chip, downloads `usb-loader.bin`;
4. backs up the first 16 MiB and the vendor/RKSS area;
5. writes both ranges and reads every written sector back, repairing isolated
   mismatches with a bounded retry;
6. checks that the vendor/RKSS area is unchanged and only then resets the box.

The default tool is the bundled macOS arm64 binary. On another host, pass a
compatible command-line `rkdeveloptool` with `--tool PATH`; the bundled source
archive can be used to build one. `--yes` skips the interactive confirmation.
Logs are written to `flash-emmc.log` and the backup to
`device-backup-<timestamp>/` in the current directory.

The image is board-specific even though the USB ID is SoC-specific. A different
RK3528 box can enumerate with the same ID; verify the device before writing.

## Windows: Rockchip RKDevTool

RKDevTool is Rockchip's official Windows GUI flasher. It does not have the
automatic backup and read-back verification of `flash-emmc.py`, and it must not
be allowed to overwrite the vendor/RKSS sectors `[7168,10240)`. Prepare the two
ranges first (Python 3 required):

```powershell
py tools\prepare-rkdevtool.py haos_rk3528-motherboard-19.0.img.xz --output-dir rkdevtool-out
```

This produces `rkdevtool-head.img` (write at sector address `0x00000000`) and
`rkdevtool-system.img` (write at sector address `0x00002800`). In RKDevTool's
`下载镜像` tab, select `usb-loader.bin` as the Loader (RAM address
`0xCCCCCCCC`), enable `强制按地址写`, add the two files with those addresses,
select eMMC and execute. RKDevTool addresses are **512-byte sectors**, so the
second address is `0x00002800`, not the byte offset `0x00500000`.

To write a single full image at `0x00000000` instead, first read the device's
vendor range and merge it back:

```powershell
py tools\prepare-rkdevtool.py haos_rk3528-motherboard-19.0.img.xz --vendor vendor-7168-10240.img --output-dir rkdevtool-out
```

`vendor-7168-10240.img` is a raw copy of sectors `[7168,10240)` (3 MiB); a
backup starting at sector 0 and at least 5 MiB (such as the 16 MiB export) is
also accepted. This produces `rkdevtool-full.img` for address `0x00000000`.
The result contains this device's vendor data and must stay private. Without a
vendor backup, use the two-range method above; never write the unmodified zero
gap over the device's vendor/RKSS area.

Before writing, use `高级功能` to download the loader and export sectors
`0..32767` as a backup. The full Windows procedure, including read-back
verification, is in the repository README (`README_RK3528.md`).

> This script has not yet been exercised on physical hardware in this working
> tree. The manual equivalent is documented in the repository README.
