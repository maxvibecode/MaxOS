#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Puts MaxOS on GitHub, once. From then on GitHub's machines build, test and publish it by
# themselves (docs/UPDATES.md), and every computer with MaxOS updates itself from there.
#
#   tools/publish-setup.sh OWNER/NAME
#
# It needs a GitHub account, and asks for the sign-in in a browser. Then it
#   1. makes the keys that sign every update. Computers only accept what is signed with them.
#   2. creates the public repository OWNER/NAME and sends the source there
#   3. gives GitHub the first key, for the one step that publishes
# It can be started again: what is there already stays.
#
# The file with the keys must not get lost, and nobody else may have it. Without it nothing can be
# published for the computers that have MaxOS already. The second key is a reserve: when GitHub's
# copy of the first one is ever in wrong hands, the second one takes its place.
set -euo pipefail
cd "$(dirname "$0")/.."
name=${1:-}
[[ "$name" =~ ^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$ ]] || { sed -n '2,17p' "$0"; exit 2; }
say() { printf '\n==> %s\n' "$*"; }

missing=()
for command in git gh gpg; do command -v $command >/dev/null || missing+=($command); done
if [ ${#missing[@]} -gt 0 ]; then
	say "Installing ${missing[*]}"
	sudo=$([ "$(id -u)" = 0 ] || echo sudo)
	$sudo apt-get update -qq
	$sudo apt-get install -y -qq git gh gnupg
fi

if ! gh auth status >/dev/null 2>&1; then
	say "Sign in to GitHub: open the address below in a browser and type the code"
	gh auth login --hostname github.com --git-protocol https --web --scopes repo,workflow
fi

# ---------------------------------------------------------------- The keys
folder=${MAXOS_KEYS:-$HOME/MaxOS-keys}
if [ -n "${WSL_DISTRO_NAME:-}" ] && [ -z "${MAXOS_KEYS:-}" ]; then # where somebody on Windows finds it
	home=$(wslpath "$(cd /mnt/c && cmd.exe /c 'echo %USERPROFILE%' 2>/dev/null | tr -d '\r')")
	folder=$home/Documents/MaxOS-keys
fi
if [ -s release/maxos.gpg ]; then
	[ -s "$folder/maxos-keys.asc" ] || { echo "release/maxos.gpg is there, but not its keys: $folder/maxos-keys.asc" >&2; exit 1; }
else
	say "Making the keys"
	mkdir -p "$folder"
	GNUPGHOME=$(mktemp -d)
	export GNUPGHOME
	trap 'gpgconf --kill all; rm -rf "$GNUPGHOME"' EXIT
	for one in "MaxOS updates" "MaxOS updates (reserve)"; do
		gpg --batch --quiet --passphrase '' --quick-generate-key "$one" ed25519 sign never
	done
	mapfile -t ids < <(gpg --list-secret-keys --with-colons | awk -F: '$1 == "fpr" { print $10 }')
	(umask 077 && gpg --armor --export-secret-keys >"$folder/maxos-keys.asc" && gpg --armor --export-secret-keys "${ids[0]}" >"$folder/first-key.asc")
	gpg --export >release/maxos.gpg
	cat >"$folder/READ ME.txt" <<-'TEXT'
		These are the keys that sign the updates of MaxOS.

		Keep a copy of maxos-keys.asc on another drive, and never give it to anybody.
		Without it, nothing can be published for computers that already have MaxOS.
	TEXT
fi

# ---------------------------------------------------------------- The source
sed -i "s|^Repository=.*|Repository=$name|" release/distribution.conf
if ! gh repo view "$name" >/dev/null 2>&1; then
	say "Creating the public repository $name"
	gh repo create "$name" --public --description "A 64-bit desktop system for people who come from Windows or Linux" --disable-wiki
fi
branch=main
if [ ! -d .git ]; then git init -q -b $branch; fi
# The address in every commit is public, so this is not the real one
who=$(gh api user --jq '"\(.id)+\(.login)@users.noreply.github.com"')
git config core.fileMode false # a Windows drive shows every file as a program
git add -A
git ls-files -z | while IFS= read -r -d '' file; do
	if [ "$(head -c 2 "$file" | tr -d '\0')" = '#!' ]; then printf '%s\0' "$file"; fi
done | xargs -0 git update-index --chmod=+x --
git -c user.name="$(gh api user --jq .login)" -c user.email="$who" commit -q -m "MaxOS $(cat VERSION)" ${MAXOS_COMMIT_NOTE:+-m "$MAXOS_COMMIT_NOTE"} || true

say "Giving GitHub the key, only for the step that publishes, and only from the branch $branch"
gh api -X PUT "repos/$name/environments/release" --input - >/dev/null <<<'{"deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}'
gh api -X POST "repos/$name/environments/release/deployment-branch-policies" -f name=$branch >/dev/null 2>&1 || true
gh secret set MAXOS_SIGNING_KEY --repo "$name" --env release <"$folder/first-key.asc"

say "Sending the source"
gh auth setup-git
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$name.git"
git push -q -u origin $branch

cat <<TEXT

GitHub is building MaxOS now. That takes a few hours, and nobody has to wait for it:
  https://github.com/$name/actions

The keys are in $folder. Keep a copy of maxos-keys.asc on another drive.
TEXT
