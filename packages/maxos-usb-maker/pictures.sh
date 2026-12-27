#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Puts the pictures and the font (Inter, SIL Open Font License) in place: pictures.sh SOURCE
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
artwork=$here/../maxos-artwork
mkdir -p "$1/ui/fonts" "$1/ui/pictures"
cp /usr/share/fonts/opentype/inter/Inter-{Regular,SemiBold}.otf "$1/ui/fonts/"
wallpapers=$(mktemp -d)
trap 'rm -r "$wallpapers"' EXIT
python3 "$artwork/wallpapers.py" "$wallpapers" 960
python3 "$here/assets.py" "$artwork" "$wallpapers/aurora.jpg" "$1/ui/pictures"
