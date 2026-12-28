#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Checks who would run each line of routes.txt.  routes.sh [maxsh.so] [windows.tsv]
here=$(dirname "$(readlink -f "$0")")
so=${1:-/usr/lib/maxos/maxsh.so}
export MAXSH_TABLE=${2:-/usr/share/maxos/terminal/windows.tsv}
work=$(mktemp -d) && cd "$work" || exit 1
trap 'rm -rf "$work"' EXIT
touch a.txt b.txt file.txt configure x.ps1 run.bat setup.exe build.sh && chmod +x configure
mkdir bin && for name in tree ping; do printf '#!/bin/sh\n' > bin/$name && chmod +x bin/$name; done # MaxOS has them, a build machine may not
PATH=$work/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
enable -f "$so" __route || exit 1
good=0 bad=0
while IFS= read -r line; do
	[[ $line == \#* || -z $line ]] && continue
	want=${line%% *} text=${line#* } kind= result=
	__route "$text" kind result
	if [ "$kind" = "$want" ]; then
		good=$((good + 1))
	else
		bad=$((bad + 1))
		echo "$text   -> $kind, should be $want"
	fi
done < "$here/routes.txt"
echo "$good of $((good + bad)) lines go to the right place"
[ "$bad" = 0 ]
