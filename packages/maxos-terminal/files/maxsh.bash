# SPDX-License-Identifier: GPL-3.0-or-later
# Bash as MaxOS shows it in a terminal. It is still Bash: ~/.bashrc and everything in it counts.
# "maxsh" starts it with  bash --rcfile THIS-FILE  and ~/.bashrc of a new account reads it as well,
# so that a terminal inside another program knows the same commands.

[ -n "${__maxsh_loaded-}" ] && return
__maxsh_loaded=1
if [ -z "${BASH_SOURCE[1]-}" ]; then
	[ -r /etc/bash.bashrc ] && . /etc/bash.bashrc
	__maxsh_debian_prompt=$PS1
	[ -r ~/.bashrc ] && . ~/.bashrc
fi
. /etc/profile.d/maxos-terminal.sh

shopt -s checkwinsize histappend autocd 2> /dev/null
HISTSIZE=10000 HISTFILESIZE=20000 HISTCONTROL=ignoreboth

# Runs a line for the Command Prompt. It can change the folder and the variables of this terminal.
__win() {
	local state code
	state=$(mktemp "${XDG_RUNTIME_DIR:-/tmp}/maxsh.XXXXXX") || return 1
	MAXSH_STATE=$state /usr/lib/maxos/wincmd -c "$1"
	code=$?
	[ -s "$state" ] && . "$state"
	command rm -f "$state"
	return $code
}

# Programs started by hand belong into the same Windows folder as all others, unless somebody names another one
wine() {
	if [ -n "${WINEPREFIX-}" ] || [ ! -x /usr/bin/maxos-wine ]; then command wine "$@"; else maxos-wine tool "$@"; fi
}
winetricks() {
	if [ -n "${WINEPREFIX-}" ] || [ ! -x /usr/bin/maxos-wine ]; then command winetricks "$@"; else
		maxos-wine ready && WINEPREFIX=${XDG_DATA_HOME:-$HOME/.local/share}/maxos/windows/main command winetricks "$@"
	fi
}

# A name that nobody knows
command_not_found_handle() {
	/usr/lib/maxos/command-not-found "$1"
	return 127
}

# ---------------------------------------------------------------- the prompt
# Two lines are never needed: the folder, the branch of a Git project, and a mark that turns red after a failure.
__maxsh_prompt() {
	local code=$? mark=32 branch= folder=$PWD root= shown
	__hint "$code" "$(HISTTIMEFORMAT= builtin history 1 | sed 's/^ *[0-9]* *//')"
	history -a
	[ $code = 0 ] || mark=31
	while [ -n "$folder" ]; do
		if [ -e "$folder/.git" ]; then
			root=$folder/.git
			[ -f "$root" ] && read -r _ root < "$root"
			[ -r "$root/HEAD" ] && read -r branch < "$root/HEAD"
			case $branch in
				ref:*) branch=${branch#ref: refs/heads/} ;;
				*) branch=${branch:0:8} ;;
			esac
			break
		fi
		folder=${folder%/*}
	done
	shown=${PWD/#"$HOME"/\~}
	PS1='\[\e[0m\]'
	[ -n "$SSH_CONNECTION" ] && PS1+='\[\e[2m\]\u@\h\[\e[0m\] '
	[ "$EUID" = 0 ] && PS1+='\[\e[31m\]root\[\e[0m\] '
	PS1+='\[\e[1;34m\]\w\[\e[0m\]'
	[ -n "$branch" ] && PS1+=" \[\e[35m\]${branch//[\\\$\`]/}\[\e[0m\]"
	PS1+=" \[\e[1;${mark}m\]❯\[\e[0m\] "
	PS1="\[\e]0;${shown//[\\\$\`]/}\a\]$PS1"
	return $code
}
# Somebody's own prompt stays
if [ "$PS1" = "${__maxsh_debian_prompt-}" ] || [[ $PS1 == *'\u@\h'*'\w'*'\$ ' && $PS1 != *'$('* ]]; then
	PROMPT_COMMAND=__maxsh_prompt
	PROMPT_DIRTRIM=4
else
	PROMPT_COMMAND="${PROMPT_COMMAND:+$PROMPT_COMMAND; }history -a"
fi
unset __maxsh_debian_prompt

# ---------------------------------------------------------------- keys
bind 'set completion-ignore-case on' 'set show-all-if-ambiguous on' 'set colored-stats on' 'set mark-symlinked-directories on' 'set enable-bracketed-paste on' 2> /dev/null
bind '"\e[A": history-search-backward' '"\e[B": history-search-forward' '"\eOA": history-search-backward' '"\eOB": history-search-forward' '"\e[1;5C": forward-word' '"\e[1;5D": backward-word' '"\e[3;5~": kill-word' '"\C-h": backward-kill-word' 2> /dev/null

# The big list of completions takes a while to read, so it is read when Tab is first pressed
if ! declare -F _init_completion _comp_initialize > /dev/null && [ -r /usr/share/bash-completion/bash_completion ]; then
	__maxsh_completion() {
		complete -r -D
		unset -f __maxsh_completion
		. /usr/share/bash-completion/bash_completion
		return 124
	}
	complete -D -F __maxsh_completion
fi

# ---------------------------------------------------------------- PowerShell and Command Prompt lines
if enable -f /usr/lib/maxos/maxsh.so __maxsh __posh __route __hint 2> /dev/null; then
	__maxsh
else
	__hint() { :; }
fi
