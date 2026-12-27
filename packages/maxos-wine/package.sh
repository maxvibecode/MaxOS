# SPDX-License-Identifier: GPL-3.0-or-later
# sources: wine winemono winegecko32 winegecko64 dxvk dxvk1 vkd3d winetricks
Section=otherosfs
wine=$(version_of wine) # tools/upstream.py changes it in build/sources.list
Version=$wine-1
Depends='${shlibs:Depends}, libasound2t64 | libasound2, libasound2-plugins, libfontconfig1, libfreetype6, libgnutls30t64 | libgnutls30, libgl1, libegl1, libvulkan1, libx11-6, libxext6, libxcursor1, libxi6, libxrandr2, libxfixes3, libxrender1, libxcomposite1, libxinerama1, libxxf86vm1, libdbus-1-3, libcups2t64 | libcups2, libkrb5-3, libgssapi-krb5-2, libwayland-client0, libwayland-egl1, libxkbcommon0, libxkbregistry0, libudev1, cabextract, unzip'
Recommends="gstreamer1.0-plugins-good, gstreamer1.0-plugins-bad, gstreamer1.0-plugins-ugly, gstreamer1.0-libav, fonts-liberation, winbind"
Provides="wine (= $wine), wine64 (= $wine), wine32 (= $wine), libwine (= $wine), winetricks (= $(version_of winetricks))"
Conflicts="wine, wine64, wine32, wine64-preloader, wine32-preloader, wine-binfmt, winetricks"
Replaces="wine, wine64, wine32, winetricks"
Description="Runs Windows programs on MaxOS
 Wine built for 64-bit systems: 32-bit Windows programs run through WoW64, so no
 32-bit Linux libraries are needed. Includes Wine Mono (.NET), Wine Gecko (HTML),
 DXVK (Direct3D 8 to 11) and VKD3D-Proton (Direct3D 12)."

build() {
	mkdir tree obj
	unpack wine tree
	local p
	for p in patches/*.patch; do patch -d tree -p1 --no-backup-if-mismatch <"$p"; done
	cp files/program.ico tree/dlls/user32/resources/oic_winlogo.ico # for programs without an icon
	cd obj
	# Later builds only compile what changed
	if command -v ccache >/dev/null; then
		export CCACHE_DIR=$CACHE/ccache CCACHE_MAXSIZE=4G CCACHE_BASEDIR=$PWD/.. CC="ccache gcc"
		export i386_CC="ccache i686-w64-mingw32-gcc" x86_64_CC="ccache x86_64-w64-mingw32-gcc"
	fi
	# Windows code is optimized but carries no debug data, which would triple its size.
	CFLAGS="-O2 -pipe" CROSSCFLAGS="-O2 -pipe" ../tree/configure --prefix=/usr \
		--libdir=/usr/lib/x86_64-linux-gnu --mandir=/usr/share/man \
		--enable-archs=i386,x86_64 --disable-tests --without-oss --without-capi
	nice -n 15 make -j"${WINE_JOBS:-12}"
}

install_files() {
	local windows=$DEST/usr/lib/x86_64-linux-gnu/wine share=$DEST/usr/share/wine dir
	(cd obj && make DESTDIR="$DEST" install-lib STRIPPROG=true)
	rm -rf "$DEST/usr/share/applications" "$DEST"/usr/share/man/{de,fr,pl}*
	# By their name alone, Wine's tools would make a second Windows folder in ~/.wine
	install -Dm755 files/wine-tool "$DEST/usr/lib/maxos/wine-tool"
	local name
	for name in "$DEST"/usr/bin/*; do
		if [ "$(readlink "$name")" = wine ]; then ln -sfn ../lib/maxos/wine-tool "$name"; fi
	done
	find "$windows/x86_64-windows" -name '*.a' -delete
	find "$windows/i386-windows" -name '*.a' -delete
	find "$windows/x86_64-windows" -type f \( -name '*.dll' -o -name '*.exe' -o -name '*.drv' -o -name '*.sys' \) -print0 |
		xargs -0 -r -P8 -n40 x86_64-w64-mingw32-strip --strip-unneeded || true
	find "$windows/i386-windows" -type f \( -name '*.dll' -o -name '*.exe' -o -name '*.drv' -o -name '*.sys' \) -print0 |
		xargs -0 -r -P8 -n40 i686-w64-mingw32-strip --strip-unneeded || true

	# Shared copies: every prefix uses these instead of installing its own.
	mkdir -p "$share/mono" "$share/gecko"
	tar -xf "$(fetch winemono)" -C "$share/mono"
	tar -xf "$(fetch winegecko32)" -C "$share/gecko"
	tar -xf "$(fetch winegecko64)" -C "$share/gecko"
	# Programs never open these: copies of the .NET classes for building programs (code that
	# compiles code while it runs uses lib/mono/4.5), and the browser around the web view.
	rm -rf "$share"/mono/*/lib/mono/{*-api,xbuild,xbuild-frameworks,msbuild,lldb}
	rm -rf "$share"/gecko/*/{browser,gmp-clearkey,dictionaries}

	dir=$DEST/usr/share/maxos/direct3d
	mkdir -p "$dir" dxvk dxvk1 vkd3d
	unpack dxvk dxvk
	unpack dxvk1 dxvk1
	unpack vkd3d vkd3d
	for arch in x64 x32; do
		install -d "$dir/$arch"
		install -m644 dxvk/$arch/*.dll "$dir/$arch/"
		install -Dm644 -t "$dir/older/$arch" dxvk1/$arch/{d3d9,d3d10core,d3d11,dxgi}.dll # graphics cards with Vulkan 1.1
	done
	install -m644 vkd3d/x64/*.dll "$dir/x64/"
	install -m644 vkd3d/x86/*.dll "$dir/x32/"

	mkdir -p winetricks
	unpack winetricks winetricks
	install -Dm755 winetricks/src/winetricks "$DEST/usr/bin/winetricks"
	install -Dm644 tree/LICENSE "$DEST/usr/share/doc/maxos-wine/copyright"
	cat tree/COPYING.LIB >>"$DEST/usr/share/doc/maxos-wine/copyright"
	for name in dxvk vkd3d; do
		find $name -maxdepth 1 -iname 'LICENSE*' -exec cp {} "$DEST/usr/share/doc/maxos-wine/LICENSE.$name" \;
	done
}
