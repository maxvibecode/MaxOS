#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the UEFI firmware the Secure Boot tests run on, once, into the cache.
#
# Debian's Secure Boot firmware for QEMU protects its variables with system
# management mode, which KVM can't run inside another virtual machine (WSL, most
# cloud machines). This builds the same source with Secure Boot enforced and that
# protection left out. Only the tests use it; it is not part of MaxOS.
set -euo pipefail
OUT=/var/cache/maxos/firmware
[ -s "$OUT/OVMF_CODE_4M.sb.fd" ] && exit 0

export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq --no-install-recommends nasm acpica-tools uuid-dev bc python3 g++ make xz-utils >/dev/null
work=$(mktemp -d /var/tmp/maxos-firmware.XXXXXX)
trap 'rm -rf "$work"' EXIT
cd "$work"

mkdir -p state/lists/partial cache/archives/partial
echo "deb-src [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] http://deb.debian.org/debian $(. /etc/os-release; echo "$VERSION_CODENAME") main" >src.list
apt="-o Dir::Etc::sourcelist=$work/src.list -o Dir::Etc::sourceparts=/dev/null -o Dir::State::lists=$work/state/lists -o Dir::Cache=$work/cache"
apt-get $apt update -qq
apt-get $apt source -qq edk2 >/dev/null 2>&1
cd edk2-*/

export PYTHON_COMMAND=python3
make -s -C BaseTools/Source/C -j"$(nproc)" >"$work/basetools.log" 2>&1 || { tail -30 "$work/basetools.log"; exit 1; }
set +u
. ./edksetup.sh >/dev/null
set -u
build -a X64 -t GCC5 -b RELEASE -p OvmfPkg/OvmfPkgX64.dsc -n "$(nproc)" \
	-D FD_SIZE_4MB -D SECURE_BOOT_ENABLE=TRUE -D TPM2_ENABLE=TRUE -D NETWORK_IP6_ENABLE=FALSE \
	-D BUILD_SHELL=FALSE >"$work/build.log" 2>&1 || { tail -40 "$work/build.log"; exit 1; }
install -Dm644 Build/OvmfX64/RELEASE_GCC5/FV/OVMF_CODE.fd "$OUT/OVMF_CODE_4M.sb.fd"
echo "Secure Boot test firmware ready"
