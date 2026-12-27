# SPDX-License-Identifier: GPL-3.0-or-later
# sources: wlroots scenefx labwc libdrm pixman
Section=x11
Depends='${shlibs:Depends}, xwayland, hwdata'
Provides="x-wayland-compositor"
Description="MaxOS window manager
 A Wayland compositor based on labwc and wlroots. maxwm draws glass effects with
 the graphics card through SceneFX; maxwm-lite draws without any 3D graphics."

# Both variants share one patched labwc tree. The glass one swaps wlroots' scene
# renderer for SceneFX, which adds blur, soft shadows and rounded corners.
prepare_deps() { # DIR glass|lite
	local dir=$1 dep
	mkdir -p "$dir/subprojects"
	rm -f "$dir"/subprojects/*.wrap
	for dep in wlroots libdrm pixman; do unpack $dep "$dir/subprojects/$dep"; done
	patch -d "$dir/subprojects/wlroots" -p1 -s <"${here:-.}/patches/wlroots-title-buttons.patch"
	patch -d "$dir/subprojects/wlroots" -p1 -s <"${here:-.}/patches/wlroots-rest.patch"
	patch -d "$dir/subprojects/wlroots" -p1 -s <"${here:-.}/patches/wlroots-focus.patch"
	patch -d "$dir/subprojects/wlroots" -p1 -s <"${here:-.}/patches/wlroots-front.patch"
	printf '[wrap-file]\ndirectory = wlroots\n[provide]\nwlroots-0.20 = wlroots\n' >"$dir/subprojects/wlroots.wrap"
	printf '[wrap-file]\ndirectory = libdrm\n[provide]\nlibdrm = ext_libdrm\n' >"$dir/subprojects/libdrm.wrap"
	printf '[wrap-file]\ndirectory = pixman\n[provide]\npixman-1 = idep_pixman\n' >"$dir/subprojects/pixman.wrap"
	if [ "$2" = glass ]; then
		unpack scenefx "$dir/subprojects/scenefx"
		printf '[wrap-file]\ndirectory = scenefx\n[provide]\nscenefx-0.5 = scenefx\n' >"$dir/subprojects/scenefx.wrap"
		# It carries copies of two private wlroots functions. Rename them, so that
		# both libraries can be linked statically.
		grep -rlE 'output_pending_(resolution|image_description)' "$dir/subprojects/scenefx" |
			xargs sed -i -E 's/\boutput_pending_(resolution|image_description)\b/fx_output_pending_\1/g'
		patch -d "$dir/subprojects/scenefx" -p1 -s <"${here:-.}/patches/scenefx-rest.patch"
		# SceneFX provides these functions instead.
		sed -i "/'scene\/wlr_scene.c'/d" "$dir/subprojects/wlroots/types/meson.build"
	fi
}

configure() { # DIR glass|lite
	CFLAGS="-O2 -fstack-protector-strong -D_FORTIFY_SOURCE=3 -fPIE" LDFLAGS="-pie -Wl,-z,relro,-z,now -Wl,--as-needed" \
		meson setup "$1/build" "$1" --prefix=/usr --buildtype=release -Dc_std=gnu11 \
		-Ddefault_library=static -Dxwayland=enabled -Dman-pages=disabled -Dtest=disabled \
		-Dglass=$([ "$2" = glass ] && echo true || echo false) \
		--force-fallback-for=wlroots-0.20,libdrm,pixman-1,scenefx-0.5 \
		-Dpixman:tests=disabled -Dpixman:demos=disabled \
		-Dlibdrm:tests=false -Dlibdrm:cairo-tests=disabled -Dlibdrm:man-pages=disabled \
		-Dwlroots:werror=false -Dwlroots:examples=false \
		$([ "$2" = glass ] && echo "-Dscenefx:werror=false -Dscenefx:examples=false")
}

build() {
	mkdir -p tree
	unpack labwc tree
	(cd tree && for p in ../patches/labwc-*.patch; do patch -p1 -s <"$p"; done)
	cp -r src/. tree/
	for v in glass lite; do
		cp -r tree $v
		prepare_deps $v $v
		configure $v $v
		ninja -C $v/build
	done
}

install_files() {
	install -Dm755 glass/build/labwc "$DEST/usr/bin/maxwm"
	install -Dm755 lite/build/labwc "$DEST/usr/bin/maxwm-lite"
	install -Dm644 tree/LICENSE "$DEST/usr/share/doc/maxos-wm/copyright"
	install -Dm644 src/protocols/maxos-shell-v1.xml "$DEST/usr/share/maxos/protocols/maxos-shell-v1.xml"
}
