# SPDX-License-Identifier: GPL-3.0-or-later
# Shared helpers for the MaxOS build scripts. Source this file, don't run it.
set -euo pipefail
export LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
export PYTHONDONTWRITEBYTECODE=1 # its cache files next to a source would count as a change

SRC=${SRC:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
WORK=/var/tmp/maxos-build
CACHE=${MAXOS_CACHE:-/var/cache/maxos}
OUT=${MAXOS_OUT:-$SRC/out}
REPO=${MAXOS_REPO:-$WORK/repo}
JOBS=${JOBS:-$(nproc)}
MAXOS_VERSION=${MAXOS_VERSION:-$(tr -d '[:space:]' < "$SRC/VERSION")}
MAXOS_CODENAME=${MAXOS_CODENAME:-$(sed -n 's/^Debian=//p' "$SRC/release/distribution.conf" | tr -d '[:space:]')} # the Debian it is made for
# A published build has a number such as 20270114.1. Its packages end in +maxosMAJOR.NUMBER.
MAXOS_SUFFIX=${MAXOS_BUILD:+"+maxos${MAXOS_VERSION%%.*}.$MAXOS_BUILD"}
MAXOS_RELEASE=${MAXOS_RELEASE:-$SRC/release} # where it is published, with which key, and what is new; tests have their own
export MAXOS_VERSION MAXOS_CODENAME MAXOS_RELEASE MAXOS_BUILD=${MAXOS_BUILD:-}

[ "$(id -u)" != 0 ] || mkdir -p "$WORK" "$CACHE/downloads" "$REPO" # without root, it only compares (mkpkg.sh --hashes)

if [ -t 1 ]; then _b=$'\e[1;36m' _r=$'\e[1;31m' _n=$'\e[0m'; else _b='' _r='' _n=''; fi
say() { printf '%s==>%s [%3ds] %s\n' "$_b" "$_n" "$SECONDS" "$*"; }
die() { printf '%serror:%s %s\n' "$_r" "$_n" "$*" >&2; exit 1; }
need_root() { [ "$(id -u)" = 0 ] || die "this step needs root"; }

has_sum() { [ -e "$2" ] && echo "$1  $2" | sha256sum -c --status -; }
_place=${GITHUB_REPOSITORY:-$(sed -n 's/^Repository=//p' "$MAXOS_RELEASE/distribution.conf" | tr -d '[:space:]')}
KEPT=${_place:+${GITHUB_SERVER_URL:-https://github.com}/$_place/releases/download/sources}

# fetch NAME: download a source pinned in build/sources.list, check its SHA-256
# and print the path of the verified file.
fetch() {
	local name=$1 url sum file from
	read -r _ url sum < <(grep -E "^$name[[:space:]]" "$SRC/build/sources.list") ||
		die "no source called '$name' in build/sources.list"
	sum=${sum%$'\r'}
	file=$CACHE/downloads/$name-$(basename "$url")
	if ! has_sum "$sum" "$file"; then
		# A server can be down, or send something else under the same name for a while. Then it is asked again,
		# and at last the copy counts that MaxOS keeps of what it is built from.
		for from in "$url" "$url" ${KEPT:+"$KEPT/$sum"} "$url"; do
			rm -f "$file.part"
			if curl -fsSL --retry 3 --retry-delay 3 --connect-timeout 20 --speed-limit 500 --speed-time 60 -o "$file.part" "$from"; then
				if has_sum "$sum" "$file.part"; then break; fi
				echo "$from is not the file with the checksum $sum" >&2
			fi
			sleep 4
		done
		has_sum "$sum" "$file.part" || die "could not download $url with the right checksum"
		mv "$file.part" "$file"
	fi
	echo "$file"
}

# version_of NAME: the version of a pinned source, as Debian writes it (12.0~rc3).
version_of() {
	awk -v name="$1" '$1 == name { print $2 }' "$SRC/build/sources.list" |
		grep -oE '[0-9]+(\.[0-9]+)+(-rc[0-9]+)?|[0-9]{8}' | tail -1 | sed 's/-rc/~rc/'
}

# unpack NAME DIR: fetch a source archive and extract it into DIR.
unpack() {
	local file
	file=$(fetch "$1")
	mkdir -p "$2"
	case $file in
	*.zip) (cd "$2" && unzip -q -o "$file") ;;
	*.tar.zst | *.tar.zstd) tar --zstd -xf "$file" -C "$2" --strip-components=1 ;;
	*) tar -xf "$file" -C "$2" --strip-components=1 ;;
	esac
}
