#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Start the desktop without a screen and take pictures of it. For development.
#   test.sh SCRIPT [WIDTHxHEIGHT] [glass|lite]
# SCRIPT runs once the shell is up. Pictures go to /root/shots. With AT=FOLDER, home and pictures
# are in that folder instead, so that several can run at once.
here=/mnt/c/MaxOS/packages
at=${AT:-/root}
script=$(realpath "$1") size=${2:-1920x1080} kind=${3:-glass}
mkdir -p $at/shots $at/dhome /root/data/bin /root/data/applications
cp $here/maxos-desktop/src/data/settings.json /root/data/
cp $here/maxos-desktop/src/data/applications/*.desktop /root/data/applications/
mkdir -p /root/data/themes && cp $here/maxos-desktop/src/data/themes/*.maxtheme /root/data/themes/
mkdir -p /root/data/share && ln -sfn /root/data/applications /root/data/share/applications
for name in shell settings taskmanager calculator store installer welcome windows remote greeter dialog lock screenshot; do
	ln -sf /root/desk/maxos-desktop /root/data/bin/maxos-$name
done
cat > $at/dstart.sh <<END
export HOME=$at/dhome XDG_CONFIG_HOME=$at/dhome/.config MAXOS_DATA_DIR=/root/data PATH=/root/data/bin:\$PATH
export XDG_DATA_DIRS=/root/data/share:/usr/share XDG_CURRENT_DESKTOP=MaxOS MAXOS_PROFILE=${PROFILE:-$([ $kind = lite ] && echo lite || echo full)}
export QT_FORCE_STDERR_LOGGING=1
# A keyboard that stays, as on a real computer; the ones wtype adds come and go
wtype -s 600000 &
keyboard=\$!
maxos-shell > $at/shots/shell.log 2>&1 &
shell=\$!
sleep ${WAIT:-1.5}
cd $at/shots
. "$script" > $at/shots/scene.log 2>&1
kill \$shell \$keyboard 2>/dev/null
END
# The same window manager settings a new user gets
config=$at/dhome/.config/maxos/wm
[ -n "$KEEP" ] || rm -rf "$at/dhome/.config/maxos" "$at/dhome/.local/share/themes"
if [ -f "$SETTINGS" ]; then mkdir -p $at/dhome/.config/maxos && cp "$SETTINGS" $at/dhome/.config/maxos/theme.json; fi
MAXOS_PROFILE=${PROFILE:-$([ $kind = lite ] && echo lite || echo full)} MAXOS_DATA_DIR=/root/data XDG_CONFIG_HOME=$at/dhome/.config \
	/root/desk/maxos-desktop defaults $at/defaults
mkdir -p $config $at/dhome/.local/share/themes
cp $at/defaults/wm/* $config/ && cp -r $at/defaults/themes/MaxOS $at/dhome/.local/share/themes/
export XDG_DATA_HOME=$at/dhome/.local/share XDG_DATA_DIRS=/root/data/share:/usr/share
[ $kind = lite ] && export WLR_RENDERER=pixman
exec dbus-run-session -- bash $here/maxos-wm/test/headless.sh /root/wm/$kind/build/labwc $config $at/dstart.sh $size
