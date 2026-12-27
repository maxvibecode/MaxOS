#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Runs the window manager without a screen and takes screenshots. For development.
#   headless.sh BINARY CONFIG_DIR SCRIPT [WIDTHxHEIGHT]
# SCRIPT is run inside the session; when it ends, the session ends.
if [ -z "$IN_NAMESPACE" ]; then
	exec env IN_NAMESPACE=1 unshare -m bash "$0" "$@"
fi
binary=$1 config=$2 script=$3 size=${4:-1920x1080}

# See wsl-shim.c. WSL's X11 socket folder is read-only as well.
if [ -e /dev/dri/card0 ] && [ ! -e /dev/udmabuf ]; then
	shim=/var/tmp/maxos-build/wsl-shim.so source=$(dirname "$0")/wsl-shim.c
	[ $shim -nt "$source" ] || gcc -shared -fPIC -O1 -o $shim "$source" -ldl
	preload=$shim
fi
mount -t tmpfs -o mode=1777 tmpfs /tmp/.X11-unix 2>/dev/null

export XDG_RUNTIME_DIR=$(mktemp -d /tmp/headless.XXXXXX)
export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=${OUTPUTS:-1} WLR_RENDERER_ALLOW_SOFTWARE=1 LANG=C.UTF-8
unset WAYLAND_DISPLAY DISPLAY
cat >"$XDG_RUNTIME_DIR/start" <<END
unset LD_PRELOAD
wlr-randr --output HEADLESS-1 --custom-mode $size >/dev/null 2>&1
bash "$script"
kill \$LABWC_PID
END
timeout "${LIMIT:-60}" env LD_PRELOAD=$preload "$binary" ${DEBUG:+-d} -C "$config" \
	-s "sh $XDG_RUNTIME_DIR/start" >"${LOG:-/tmp/headless.log}" 2>&1
echo "exit $?"
rm -rf "$XDG_RUNTIME_DIR"
