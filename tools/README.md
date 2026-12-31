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

> This script has not yet been exercised on physical hardware in this working
> tree. The manual equivalent is documented in the repository README.
