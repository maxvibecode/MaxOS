#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Development helper: keeps a git tree of the patched window manager.
#   dev.sh setup    unpack the pinned sources, apply patches/ and commit
#   dev.sh build    compile both variants into /root/wm/{glass,lite}
#   dev.sh export   write the changes back to patches/ and src/
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/../../build/lib.sh"
tree=/root/wm/tree
case $1 in
setup)
	rm -rf /root/wm/tree
	mkdir -p $tree
	unpack labwc $tree
	cd $tree
	git init -q
	git add -A
	git -c user.name=maxos -c user.email=build@maxos.invalid commit -qm upstream
	for p in "$here"/patches/labwc-*.patch; do [ -f "$p" ] && tr -d '\r' <"$p" | git apply --whitespace=nowarn; done
	cp -r "$here"/src/. $tree/
	;;
build)
	for v in ${2:-glass lite}; do
		mkdir -p /root/wm/$v/subprojects
		rsync -a --exclude=.git --exclude=/subprojects --exclude=/build $tree/ /root/wm/$v/
		(
			cd /root/wm
			. "$here/package.sh"
			[ -d /root/wm/$v/subprojects/wlroots ] || prepare_deps /root/wm/$v $v
			[ -d /root/wm/$v/build ] || configure /root/wm/$v $v
			ninja -C /root/wm/$v/build >/root/wm/$v.log 2>&1 || true
			grep -E '(error|undefined reference|FAILED|multiple definition)|^[.][.]/(src|include).*warning' /root/wm/$v.log | head -${LINES_MAX:-60} || true
		)
		ls -la /root/wm/$v/build/labwc
	done
	;;
export)
	cd $tree
	mkdir -p "$here/patches"
	git diff --ignore-submodules >"$here/patches/labwc-maxwm.patch"
	git ls-files --others --exclude-standard | while read -r f; do install -Dm644 "$f" "$here/src/$f"; done
	wc -l "$here/patches/labwc-maxwm.patch"
	;;
esac
