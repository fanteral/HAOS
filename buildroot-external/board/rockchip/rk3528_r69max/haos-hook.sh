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

    echo r69-ab-v1 > "${boot_data}/r69-ab-layout.txt"
    # Pair each slot's kernel and DTB. Shared FAT copies are rescue-only.
    if (( $(stat -c %s "${BINARIES_DIR}/Image") > 33554432 )); then
        echo "Kernel overlaps the boot script buffer; revise RAM layout before building" >&2
        return 1
    fi
    mkdir -p "${BINARIES_DIR}/r69-kernel"
    cp "${BINARIES_DIR}/Image" "${BINARIES_DIR}/rk3528-r69max.dtb" "${BINARIES_DIR}/r69-kernel/"
    bash "${BOARD_DIR}/uboot-proper/build.sh" "${HOST_DIR}" /cache sd "${boot_data}"
    cp "${BINARIES_DIR}/rk3528-r69max.dtb" "${BINARIES_DIR}/Image" "${boot_data}/"

}

function haos_post_image() {
    convert_disk_image_xz
    cp "${BOARD_DIR}/ab-ota-verification.md" "${BINARIES_DIR}/R69MAX_AB_VALIDATION.md"
}
