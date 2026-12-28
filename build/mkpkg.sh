#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds MaxOS packages into a local apt repository.
#
#   mkpkg.sh [NAME...]     build the named packages, or all of them
#   mkpkg.sh --hashes      only print what each package would be built from (tools/pipeline.py)
#
# Each packages/NAME/package.sh sets these variables and functions:
#   Section Depends Recommends Provides Conflicts Replaces Description
#   Architecture        amd64 (default) or all
#   Version             defaults to the MaxOS version; a published build adds its number
# A build() can write more lines for the control file into out/control.
#   build()             compiles in $BUILD (a fresh copy of the package source)
#   install_files()     installs into $DEST
# Maintainer scripts (postinst, prerm, triggers, conffiles...) live in
# packages/NAME/debian/. ${shlibs:Depends} in Depends is filled in from the ELF
# files. "# sources: a b" names entries of build/sources.list the package uses
# and "# shares: dir" other folders it reads; it is rebuilt only when its own
# files or one of those change.
. "$(dirname "$0")/lib.sh"
[ "${1:-}" = --hashes ] || need_root

source_hash() { # NAME
	local src=$SRC/packages/$1 wanted shared
	(
		cd "$src"
		find . -type f ! -name '*.pyc' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
		for shared in $(sed -n 's/^# shares: //p' package.sh | tr -d '\r'); do
			# The names without the folder of the source, because GitHub's steps work in different folders
			(cd "$SRC" && find "$shared" -type f ! -name '*.pyc' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum)
		done
		wanted=$(sed -n 's/^# sources: //p' package.sh | tr -d '\r' | tr ' ' '|')
		if [ -n "$wanted" ]; then grep -E "^($wanted)[[:space:]]" "$SRC/build/sources.list"; fi
		echo "${MAXOS_VERSION%%.*} $MAXOS_CODENAME"
		if [ "$1" = maxos-release ]; then echo "$MAXOS_VERSION $MAXOS_BUILD"; cat "$MAXOS_RELEASE"/*; fi
		cat "$SRC/build/mkpkg.sh"
	) | sha256sum | cut -c1-16
}

# elf_files DIR: 64-bit Linux programs and libraries below DIR.
elf_files() {
	find "$1" -path "$1/DEBIAN" -prune -o -type f \( -perm /111 -o -name '*.so*' \) -print0 |
		xargs -0 -r file -F '|' |
		sed -nE 's/\| +ELF 64-bit.*(executable|shared object).*x86-64.*//p'
}

shlib_deps() { # NAME ELF-FILES
	local dirs
	rm -rf "$WORK/shlibs"
	mkdir -p "$WORK/shlibs/debian"
	printf 'Source: %s\n\nPackage: %s\nArchitecture: amd64\n' "$1" "$1" >"$WORK/shlibs/debian/control"
	dirs=$(echo "$2" | sed -n '/\.so/p' | xargs -r -d '\n' dirname | sort -u | sed 's/^/-l/')
	cd "$WORK/shlibs"
	# shellcheck disable=SC2086
	echo "$2" | xargs -d '\n' dpkg-shlibdeps -O $dirs --ignore-missing-info 2>"$WORK/$1.shlibs.log" |
		sed -n 's/^shlibs:Depends=//p'
}

field() { [ -z "$2" ] || printf '%s: %s\n' "$1" "$2"; }

build_one() {
	local name=$1 src=$SRC/packages/$1 stamp=$REPO/.stamps/$1 hash
	[ -f "$src/package.sh" ] || die "no such package: $name"
	hash=$(source_hash "$name")
	mkdir -p "$REPO/.stamps"
	if [ "$(cat "$stamp" 2>/dev/null)" = "$hash" ] && ls "$REPO/${name}"_*.deb >/dev/null 2>&1; then
		say "$name is up to date"
		return
	fi

	say "Building $name"
	(
		Section=misc Architecture=amd64 Version=$MAXOS_VERSION
		Depends='' PreDepends='' Recommends='' Suggests='' Provides='' Conflicts='' Breaks='' Replaces=''
		Description=''
		BUILD=/var/tmp/maxos-build/src/$name
		DEST=/var/tmp/maxos-build/dest/$name
		rm -rf "$BUILD" "$DEST"
		mkdir -p "$BUILD" "$DEST/DEBIAN"
		rsync -a --no-owner --no-group --chmod=D755,F644 "$src/" "$BUILD/" # the checkout may belong to somebody else; Wine refuses such a folder
		# A checkout made on Windows may carry CRLF line endings.
		{ grep -rlIZ $'\r$' "$BUILD" || true; } | xargs -0 -r sed -i 's/\r$//'
		build() { :; }
		install_files() { :; }
		cd "$BUILD"
		# shellcheck disable=SC1091
		. ./package.sh
		# Bash ignores "set -e" in a command that is followed by "||", so the result is asked for afterwards
		Version+=$MAXOS_SUFFIX
		set +e
		(set -e; build) >"$WORK/$name.log" 2>&1
		result=$?
		set -e
		[ $result = 0 ] || {
			{ grep -nE 'error|Error|FAILED|undefined' "$WORK/$name.log" || true; } | head -30 >&2
			tail -25 "$WORK/$name.log" >&2
			die "$name failed to build (full log: $WORK/$name.log)"
		}
		cd "$BUILD"
		set +e
		(set -e; install_files) >>"$WORK/$name.log" 2>&1
		result=$?
		set -e
		[ $result = 0 ] || {
			tail -25 "$WORK/$name.log" >&2
			die "$name failed to install (full log: $WORK/$name.log)"
		}

		for f in preinst postinst prerm postrm triggers conffiles templates; do
			[ -f "debian/$f" ] || continue
			case $f in
			triggers | conffiles | templates) install -m644 "debian/$f" "$DEST/DEBIAN/$f" ;;
			*) install -m755 "debian/$f" "$DEST/DEBIAN/$f" ;;
			esac
		done

		elf=$(elf_files "$DEST")
		if [ -n "$elf" ]; then
			if [ -z "${NoStrip:-}" ]; then
				echo "$elf" | xargs -d '\n' strip --strip-unneeded -R .comment
			fi
			case $Depends in *'${shlibs:Depends}'*)
				libs=$(shlib_deps "$name" "$elf")
				Depends=${Depends//'${shlibs:Depends}'/$libs}
				;;
			esac
		fi
		Depends=$(echo "$Depends" | tr '\n\t' '  ' | sed -E 's/ +/ /g; s/(, ?)+/, /g; s/^[ ,]+//; s/[ ,]+$//')

		{
			field Package "$name"
			field Version "$Version"
			field Architecture "$Architecture"
			field Maintainer "MaxOS <maintainers@maxos.invalid>"
			field Section "$Section"
			field Priority optional
			field Installed-Size "$(du -sk --exclude=DEBIAN "$DEST" | cut -f1)"
			field Pre-Depends "$PreDepends"
			field Depends "$Depends"
			field Recommends "$Recommends"
			field Suggests "$Suggests"
			field Provides "$Provides"
			field Conflicts "$Conflicts"
			field Breaks "$Breaks"
			field Replaces "$Replaces"
			field MaxOS-Source "$hash"
			if [ -s out/control ]; then cat out/control; fi
			field Description "${Description:-MaxOS component}"
		} >"$DEST/DEBIAN/control"
		(cd "$DEST" && find . -path ./DEBIAN -prune -o -type f -printf '%P\0' | sort -z |
			xargs -0 -r md5sum) >"$DEST/DEBIAN/md5sums"
		rm -f "$REPO/${name}"_*.deb
		dpkg-deb --root-owner-group -Zzstd -z"${DEB_ZLEVEL:-12}" \
			--build "$DEST" "$REPO/${name}_${Version}_$Architecture.deb" >/dev/null
	)
	echo "$hash" >"$stamp"
	say "$name: $(du -h "$REPO/${name}"_*.deb | cut -f1)"
}

hashes=no
if [ "${1:-}" = --hashes ]; then hashes=yes; shift; fi
if [ $# -gt 0 ]; then
	names=("$@")
else
	names=()
	for dir in "$SRC"/packages/*/; do
		[ -f "$dir/package.sh" ] && names+=("$(basename "$dir")")
	done
fi
if [ "$hashes" = yes ]; then
	for name in "${names[@]}"; do echo "$name $(source_hash "$name")"; done
	exit
fi
# Everything from other servers comes first: one that is down shows within a minute then, not after an hour of building
for name in "${names[@]}"; do
	if [ "$(cat "$REPO/.stamps/$name" 2>/dev/null)" = "$(source_hash "$name")" ]; then continue; fi
	for source in $(sed -n 's/^# sources: //p' "$SRC/packages/$name/package.sh" | tr -d '\r'); do fetch "$source" >/dev/null; done
done
for name in "${names[@]}"; do build_one "$name"; done

(
	cd "$REPO"
	apt-ftparchive packages . >Packages
	apt-ftparchive -o APT::FTPArchive::Release::Origin=MaxOS -o APT::FTPArchive::Release::Label=MaxOS release . >Release.new
	mv Release.new Release
)
say "Package repository ready: $(ls "$REPO"/*.deb | wc -l) packages"
