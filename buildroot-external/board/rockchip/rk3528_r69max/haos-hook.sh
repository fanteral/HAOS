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

    # The captured U-Boot is used for slot A bring-up with a raw kernel on FAT.
    cp "${BINARIES_DIR}/boot.scr" "${BINARIES_DIR}/rk3528-r69max.dtb" \
       "${BINARIES_DIR}/Image" "${boot_data}/"
}

function haos_post_image() {
    convert_disk_image_xz
}
