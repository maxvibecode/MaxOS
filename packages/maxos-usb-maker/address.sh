# SPDX-License-Identifier: GPL-3.0-or-later
# Where the USB Maker finds the newest ISO: beside the packages of the last release. Without a
# repository in release/distribution.conf it offers to use an ISO that is on the computer.
_about=${MAXOS_RELEASE:-$(dirname "${BASH_SOURCE[0]}")/../../release}/distribution.conf
_repository=$(sed -n 's/^Repository=//p' "$_about" | tr -d '\r ')
export MAXOS_MANIFEST_URL=${MAXOS_MANIFEST_URL:-${_repository:+https://github.com/$_repository/releases/latest/download/latest.json}}
