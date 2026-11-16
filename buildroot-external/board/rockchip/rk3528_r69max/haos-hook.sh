#!/bin/bash

function haos_pre_image() {
    local boot_data loader_dir
    boot_data="$(path_boot_dir)"
    loader_dir="${RK3528_R69MAX_LOADER_DIR:-/cache/rk3528_r69max/loader}"

    # Require the captured, verified loader pair for this development target.
    if ! (cd "${loader_dir}" && sha256sum --check "${BOARD_DIR}/loader.sha256"); then
        echo "Expected verified R69MAX loader files in ${loader_dir}" >&2
        return 1
    fi
    cp "${loader_dir}/idbloader.img" "${loader_dir}/u-boot.itb" "${BINARIES_DIR}/"

    # The staged proper and the handoff script share a fixed CRC and load address.
    local proper_dir="${BOARD_DIR}/uboot-proper"
    if ! (cd "${loader_dir}" && sha256sum --check "${proper_dir}/proper.sha256"); then
        echo "Expected verified R69MAX U-Boot proper in ${loader_dir}" >&2
        return 1
    fi

    cp "${loader_dir}/u-boot-r69max-auto.img" "${boot_data}/"
    cp "${BINARIES_DIR}/boot.scr" "${boot_data}/boot-vendor.scr"
    cp "${BINARIES_DIR}/boot.scr" "${boot_data}/haos-boot.scr"
    cp "${BINARIES_DIR}/rk3528-r69max.dtb" "${BINARIES_DIR}/Image" "${boot_data}/"
    "${HOST_DIR}/bin/mkimage" -A arm64 -O linux -T script -C none \
        -n "R69MAX proper handoff" -d "${proper_dir}/handoff.ush" "${boot_data}/boot.scr"
}

function haos_post_image() {
    convert_disk_image_xz
}
