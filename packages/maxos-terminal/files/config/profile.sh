# SPDX-License-Identifier: GPL-3.0-or-later
# The tools of administrators and the Windows commands of MaxOS, for every shell
for d in /usr/local/sbin /usr/sbin /usr/lib/maxos/winbin; do
	case ":$PATH:" in *":$d:"*) ;; *) PATH=$PATH:$d ;; esac
done
unset d

# PowerShell and .NET report nothing to Microsoft, wherever they are started
export POWERSHELL_TELEMETRY_OPTOUT=1 POWERSHELL_UPDATECHECK=Off DOTNET_CLI_TELEMETRY_OPTOUT=1
