#!/bin/bash

function haos_pre_image() {
    local boot_data loader_dir
    boot_data="$(path_boot_dir)"
    loader_dir="${RK3528_MOTHERBOARD_LOADER_DIR:-${BOARD_DIR}/loader}"

    # Require the captured, verified loader pair for this development target.
    if ! (cd "${loader_dir}" && sha256sum --check "${BOARD_DIR}/loader.sha256"); then
        echo "Expected verified RK3528-Motherboard loader files in ${loader_dir}" >&2
        return 1
    fi
    cp "${loader_dir}/idbloader.img" "${loader_dir}/u-boot.itb" "${BINARIES_DIR}/"

    echo rk3528-ab-v1 > "${boot_data}/rk3528-ab-layout.txt"
    # Pair each slot's kernel and DTB. Shared FAT copies are rescue-only.
    if (( $(stat -c %s "${BINARIES_DIR}/Image") > 33554432 )); then
        echo "Kernel overlaps the boot script buffer; revise RAM layout before building" >&2
        return 1
    fi
    mkdir -p "${BINARIES_DIR}/rk3528-motherboard-kernel"
    cp "${BINARIES_DIR}/Image" "${BINARIES_DIR}/rk3528-motherboard.dtb" "${BINARIES_DIR}/rk3528-motherboard-kernel/"
    bash "${BOARD_DIR}/uboot-proper/build.sh" "${HOST_DIR}" /cache emmc "${boot_data}"
    cp "${BINARIES_DIR}/rk3528-motherboard.dtb" "${BINARIES_DIR}/Image" "${boot_data}/"

}

function haos_post_image() {
    convert_disk_image_xz
}
