#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
cache_dir="${CACHE_DIR:-$HOME/hassos-cache}"
archive=docker-29.8.2-dind.qtrhUO.tar
if [[ ! -r "$cache_dir/$archive" ]]; then
    printf 'Missing cached Docker image archive: %s\n' "$cache_dir/$archive" >&2
    exit 1
fi

if (( $# == 0 )); then
    set -- bash -ec '
        make O=output_rk3528_r69max rk3528_r69max-config
        if [[ -f output_rk3528_r69max/host/bin/mkimage ]]; then
            make O=output_rk3528_r69max host-uboot-tools-rebuild
        fi
        kernel_dir=output_rk3528_r69max/build/linux-6.18.60
        patch_dir=buildroot-external/board/rockchip/rk3528_r69max/patches/linux
        if [[ -f "$kernel_dir/.stamp_extracted" && ! -f "$kernel_dir/.stamp_patched" ]]; then
            make O=output_rk3528_r69max linux-dirclean
        elif [[ -f "$kernel_dir/.stamp_patched" ]]; then
            for patch in "$patch_dir"/*.patch; do
                if [[ "$patch" -nt "$kernel_dir/.stamp_patched" ]]; then
                    make O=output_rk3528_r69max linux-dirclean
                    break
                fi
            done
        fi
        if compgen -G "output_rk3528_r69max/build/linux-*/.stamp_built" >/dev/null; then
            make O=output_rk3528_r69max linux-rebuild
        fi
        exec make O=output_rk3528_r69max rk3528_r69max
    '
fi

exec ./scripts/enter.sh bash -ec '
        archive=$1
        shift
        for attempt in $(seq 1 30); do
            if docker info >/dev/null 2>&1; then
                break
            fi
            sleep 1
        done
        docker load -i "$archive"
        docker tag public.ecr.aws/docker/library/docker:29.8.2-dind docker:29.8.2-dind
        exec "$@"
    ' bash "/cache/$archive" "$@"
