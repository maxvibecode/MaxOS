#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# One step of the pipeline (.github/workflows), the same on GitHub's machines and on any other Linux.
#
#   ci.sh outside STEP...    runs the step in a container with the Debian that MaxOS is built on
#   ci.sh packages           builds the packages; what did not change is taken from the last release
#   ci.sh next               builds them on another Debian (MAXOS_CODENAME), as a trial
#   ci.sh image              builds the ISO and the USB Maker into out/
#   ci.sh install            installs the ISO in out/ in every way
#   ci.sh update             updates it in every way: good ones, broken ones, power cuts
#   ci.sh last               the last published ISO gets the packages that were just built
#   ci.sh measure            memory, start and space, compared with the last release
#   ci.sh watch CHANNEL      what the servers offer today, on the last published ISO
#   ci.sh publish            puts what was built and tested into the testing channel
#   ci.sh decide FOLDER      after both watches: holds a broken update back, or promotes a good one
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
work=/var/tmp/maxos-build
releases=${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-}/releases
threads=$(nproc)
memory=$(($(sed -n 's/^MemTotal: *\([0-9]*\).*/\1/p' /proc/meminfo) / 1000000)) # GB
# A test computer has 3 or 4 GB of memory and 3 or 4 processors. GitHub's machines (16 GB, 4 threads) take two.
together=$((memory / 7 < threads / 2 ? memory / 7 : threads / 2))
[ "$together" -ge 1 ] || together=1

ready() { # what a step needs, on a new machine
	bash build/setup-builder.sh "$@"
	[ -e /dev/kvm ] || echo "::warning::This machine has no KVM, so the tests take much longer."
	mkdir -p "$work/repo"
	if [ -d out/packages ]; then cp out/packages/*.deb "$work/repo/"; fi
}

iso() { ls -t out/MaxOS-*.iso | head -n 1; }

last_iso() { # the newest ISO that somebody can have installed, or nothing before the first release
	mkdir -p out/last
	curl -fsSL --retry 4 -o out/last/latest.json "$releases/latest/download/latest.json" || return 0
	local file
	file=$(python3 -c 'import json; print(json.load(open("out/last/latest.json"))["file"])')
	curl -fsSL --retry 4 -C - -o out/last/last.iso "$file"
	python3 -c 'import json; print(json.load(open("out/last/latest.json"))["sha256"], "", "out/last/last.iso")' | sha256sum -c --quiet - >&2
	echo out/last/last.iso
}

save() { # MESSAGE: what the pipeline changed in the source goes back into it
	git add VERSION build/sources.list release
	git -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -q -m "$1" || return 0
	local to=https://x-access-token:$GITHUB_TOKEN@${GITHUB_SERVER_URL#https://}/$GITHUB_REPOSITORY
	# Somebody may have changed the source meanwhile. Then this state is kept beside it, for the tag
	# of the release, and the next run makes the same changes again.
	git push -q "$to" HEAD:refs/heads/main || git push -q "$to" "HEAD:refs/heads/build-${MAXOS_BUILD:-$(date -u +%Y%m%d)}"
}

passed() { # REPORT of tests/update.py
	[ -s "$1" ] && python3 -c 'import json, sys; sys.exit(not all(r["ok"] for r in json.load(open(sys.argv[1]))["results"]))' "$1"
}

case ${1:-} in
outside)
	shift
	# GitHub's machines have two disks, and which one has more room changed over the years
	disk=${MAXOS_DISK:-$(df --output=avail,target / /mnt 2>/dev/null | sort -rn | awk 'NR == 1 { print $2 }')}
	disk=${disk%/}/maxos
	sudo mkdir -p "$disk/work" "$disk/cache"
	devices=()
	if [ -e /dev/kvm ]; then
		sudo chmod 666 /dev/kvm
		devices=(--device /dev/kvm)
	fi
	names=() # secrets are not among them: only the steps that publish have the key, and they don't build anything
	# With their values, because sudo on newer systems gives nothing of the environment to the program it starts
	while read -r name; do names+=(-e "$name=${!name}"); done < <(compgen -e | grep -E '^(GITHUB_[A-Z_]+|MAXOS_(BUILD|VERSION|CODENAME|SLOW)|JOBS|WINE_JOBS)$' | grep -v TOKEN)
	image=debian:${MAXOS_CODENAME:-$(sed -n 's/^Debian=//p' release/distribution.conf | tr -d '[:space:]')}
	sudo docker run --rm --privileged "${devices[@]}" "${names[@]}" -v "$PWD:/maxos" -v "$disk/work:$work" -v "$disk/cache:/var/cache/maxos" \
		${RUNNER_TEMP:+-v "$RUNNER_TEMP:$RUNNER_TEMP"} -w /maxos "$image" bash /maxos/tools/ci.sh "$@"
	sudo chown -R "$(id -u):$(id -g)" .
	;;
packages)
	ready
	python3 tests/pipeline.py
	# "kept" goes from one run to the next: packages that were built, but not published because something after them failed
	mkdir -p kept/repo kept/downloads /var/cache/maxos/downloads
	cp -a kept/repo/. "$work/repo/"
	cp -a kept/downloads/. /var/cache/maxos/downloads/
	keep() {
		rm -rf kept/repo kept/downloads
		mkdir -p kept/downloads
		cp -a "$work/repo" kept/repo
		grep -v '^#' build/sources.list | while read -r name url _; do
			if [ -n "$name" ]; then cp -a "/var/cache/maxos/downloads/$name-$(basename "$url")" kept/downloads/ 2>/dev/null || true; fi
		done
	}
	trap keep EXIT
	python3 tools/pipeline.py reuse
	JOBS=$threads bash build/mkpkg.sh
	;;
next) # another library or compiler shows its problems here; nothing of it is published
	ready
	JOBS=$threads bash build/mkpkg.sh
	;;
image)
	ready # every step starts in an empty container; only the folders $work and /var/cache/maxos go from one to the next
	JOBS=$threads bash build/image.sh
	bash packages/maxos-usb-maker/portable.sh out
	mkdir -p out/packages
	cp "$work"/repo/*.deb out/packages/
	;;
install)
	ready testing
	python3 tests/run.py "$(iso)" secureboot bios beside two-drives beside-bios asleep bitlocker small --jobs "$together"
	;;
update)
	ready testing
	python3 tests/run.py "$(iso)" encrypted by-hand --keep --jobs "$together"
	python3 tests/update.py "$(iso)" --jobs "$together"
	;;
last)
	ready testing
	if [ -z "$(last_iso)" ]; then echo "There is no published version yet."; exit; fi
	python3 tests/update.py out/last/last.iso last
	;;
measure)
	ready testing
	python3 tests/idle.py "$(iso)" --profiles lite,full --jobs "$together" --out out/idle
	cp out/idle/idle.json out/measured.json
	if curl -fsSL --retry 4 -o out/before.json "$releases/latest/download/measured.json"; then
		python3 tools/pipeline.py compare out/before.json out/measured.json
	else
		echo "There is no earlier measurement."
	fi
	;;
watch)
	ready testing
	if [ -z "$(last_iso)" ]; then echo "There is no published version yet."; exit; fi
	python3 tests/update.py out/last/last.iso watch --channel "$2"
	;;
publish)
	version=$(tr -d '[:space:]' <VERSION)
	save "MaxOS $version, build $MAXOS_BUILD"
	extra=(out/MaxOS-USB-Maker.exe out/MaxOS-USB-Maker-linux)
	if [ -s out/measured.json ]; then extra+=(out/measured.json); fi
	iso=()
	if [ "${MAXOS_ISO:-yes}" = yes ]; then iso=(--iso "$(iso)"); fi
	python3 tools/pipeline.py publish out/packages --build "$MAXOS_BUILD" --since "$(git rev-parse HEAD)" "${iso[@]}" --extra "${extra[@]}"
	;;
decide)
	python3 tools/pipeline.py alive
	stable=$2/stable testing=$2/testing
	if [ -s "$stable/watch/hold.json" ]; then
		python3 tools/pipeline.py hold "$stable/watch/hold.json"
		save "Hold back an update that did not work in the daily test"
	elif [ -e "$stable/report.json" ] && ! passed "$stable/report.json"; then
		python3 tools/pipeline.py issue "The daily test of the stable channel failed" "MaxOS could not find out by itself which part is to blame. The pictures and logs are at the bottom of the page of the run: ${GITHUB_SERVER_URL:-}/${GITHUB_REPOSITORY:-}/actions/runs/${GITHUB_RUN_ID:-}"
	fi
	if passed "$testing/report.json"; then python3 tools/pipeline.py promote; fi
	;;
*)
	sed -n '2,16p' "$0"
	exit 2
	;;
esac
