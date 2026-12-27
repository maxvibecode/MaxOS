#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the desktop program from the project folder into /root/desk
set -e
src=/mnt/c/MaxOS/packages/maxos-desktop/src
if [ ! -f /root/desk/build.ninja ]; then
	cmake -S $src -B /root/desk -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-O1 -g0" \
		-DMAXOS_SHELL_PROTOCOL=/mnt/c/MaxOS/packages/maxos-wm/src/protocols/maxos-shell-v1.xml > /root/desk.cmake.log 2>&1 || { tail -40 /root/desk.cmake.log; exit 1; }
fi
cd /root/desk
if ninja -k 0 > /root/desk.log 2>&1; then
	echo BUILD OK; grep -E "Warning|warning:" /root/desk.log | sort | uniq -c | sort -rn | head -${1:-20}
else
	echo BUILD FAILED; grep -E "error:|Error:|undefined reference" /root/desk.log | sort -u | head -${1:-60}
fi
