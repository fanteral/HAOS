# RK3528-Motherboard first-stage bootloader

These two binaries are the persistent first-stage bootloader extracted from
the 18.3 first-flash package for this RK3528 / AIC8800D80 board:

- `idbloader.img` — placed at offset 0x8000 (313344 bytes)
- `u-boot.itb` — placed at offset 0x800000 (1322808 bytes)

The first 16 MiB are the `spl.img` partition. `idbloader.img` is loaded at
32 KiB and `u-boot.itb` at 8 MiB. The USB flashing tool must therefore write
sector 0 onward and then continue at sector 10240, leaving the gap in between
untouched.

The same `u-boot.itb` must also be written at 10 MiB (sector 20480). Rockchip's
SPL falls back to this second copy; the vendor image has it, and without it the
boot chain stays in MaskROM after the SPL.

The expected hashes are recorded in `loader.sha256`. The vendor
`image-head.bin` / `image-system.bin` were only read, not modified.

This is the vendor's first-stage bootloader. The second-stage U-Boot
(`u-boot-rk3528-auto.img`) is built from the official U-Boot 2026.04 source by
`uboot-proper/build.sh`. The exact source commit of the first-stage loader is
not published by the vendor.

The RAM-download loader used by the USB first-flash process is
`tools/usb-loader.bin` at the repository root, with the host tooling under
`tools/rkdeveloptool/`.

License: see `COPYING.rkbin` for the Rockchip rkbin portion. U-Boot is
GPL-2.0-or-later. Keep both notices when redistributing.
