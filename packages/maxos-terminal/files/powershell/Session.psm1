# SPDX-License-Identifier: GPL-3.0-or-later
# The PowerShell that runs beside Bash in a MaxOS terminal. Bash sends it one line at a time
# (see maxsh.c), and this module takes the place of the keyboard: PowerShell asks it for the
# next line, and it first reports how the last one went.
#
# Bash sends:    FOLDER ENVIRONMENT VARIABLES LINE          each Base64, "-" for nothing new
# It gets back:  CODE FOLDER CHANGED-ENVIRONMENT NAMES KEYS
using namespace System.Management.Automation.Language

$utf8 = [Text.UTF8Encoding]::new($false)
$from = [IO.StreamReader]::new([IO.FileStream]::new([Microsoft.Win32.SafeHandles.SafeFileHandle]::new([IntPtr]8, $true), [IO.FileAccess]::Read, 1, $false))
$to = [IO.FileStream]::new([Microsoft.Win32.SafeHandles.SafeFileHandle]::new([IntPtr]9, $true), [IO.FileAccess]::Write, 1, $false)
$session = $ExecutionContext.SessionState.Module.GetVariableFromCallersModule('ExecutionContext').Value.SessionState

$known = [Collections.Generic.Dictionary[string, string]]::new()     # the environment as Bash has it
$given = [Collections.Generic.Dictionary[string, string]]::new()     # variables that came from Bash
$atStart = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$first = $true

# Variables of Windows that only PowerShell gets. Bash would show them in every list.
$windows = 'APPDATA', 'COMPUTERNAME', 'HOMEDRIVE', 'HOMEPATH', 'LOCALAPPDATA', 'NUMBER_OF_PROCESSORS', 'OS', 'PROCESSOR_ARCHITECTURE', 'ProgramData', 'ProgramFiles', 'PUBLIC', 'SystemDrive', 'SystemRoot',
    'TEMP', 'TMP', 'USERDOMAIN', 'USERNAME', 'USERPROFILE', 'windir', 'PSModulePath', 'MAXSH_SESSION', 'POWERSHELL_TELEMETRY_OPTOUT', 'POWERSHELL_UPDATECHECK', 'POWERSHELL_DISTRIBUTION_CHANNEL', '_'

function Code([string] $text) { if ($text) { [Convert]::ToBase64String($utf8.GetBytes($text)) } else { '-' } }
function Decode([string] $text) { if ($text -eq '-') { '' } else { $utf8.GetString([Convert]::FromBase64String($text)) } }

function Get-Names {
    # What was made here: "$name" for variables, "name" for functions and aliases
    $names = [Collections.Generic.List[string]]::new()
    foreach ($v in $session.PSVariable.GetValue('ExecutionContext').SessionState.InvokeProvider.ChildItem.Get('Variable:', $false)) { $names.Add('$' + $v.Name) }
    foreach ($place in 'Function:', 'Alias:') {
        foreach ($f in $session.InvokeProvider.ChildItem.Get($place, $false)) { $names.Add($f.Name) }
    }
    $names
}

function Send-Report([int] $code) {
    $changes = [Text.StringBuilder]::new()
    $now = [Environment]::GetEnvironmentVariables()
    foreach ($name in $now.Keys) {
        $old = ''
        if ($name -notin $windows -and (-not $known.TryGetValue($name, [ref] $old) -or $old -cne $now[$name])) {
            $known[$name] = $now[$name]
            [void] $changes.Append($name).Append('=').Append($now[$name]).Append([char] 0)
        }
    }
    foreach ($name in @($known.Keys)) {
        if (-not $now.Contains($name)) {
            [void] $known.Remove($name)
            [void] $changes.Append($name).Append([char] 0)
        }
    }
    $made = foreach ($n in Get-Names) { if (-not $atStart.Contains($n) -and -not ($n[0] -eq '$' -and $given.ContainsKey($n.Substring(1)))) { $n } }
    $folder = $session.Path.CurrentFileSystemLocation.ProviderPath
    # PowerShell reads the keyboard now and then while a command runs. What was typed for later goes back to Bash.
    $keys = [Text.StringBuilder]::new()
    if (-not [Console]::IsInputRedirected) {
        while ([Console]::KeyAvailable -and $keys.Length -lt 400) {
            $key = [Console]::ReadKey($true)
            if ($key.KeyChar -ne [char] 0) { [void] $keys.Append($key.KeyChar) }
        }
    }
    $line = $utf8.GetBytes("$code $(Code $folder) $(Code $changes.ToString()) $(Code ("`n" + ($made -join "`n") + "`n")) $(Code $keys.ToString())`n")
    $to.Write($line, 0, $line.Length)
    $to.Flush()
}

# Typed Windows paths become real ones, because programs of Linux don't know drives.
# Texts for people stay as they are.
function Convert-Paths([string] $text) {
    if ($text -notmatch '(?<![\w])[A-Za-z]:[\\/]|\\\\\w') { return $text }
    $tokens = $errors = $null
    $tree = [Parser]::ParseInput($text, [ref] $tokens, [ref] $errors)
    $spots = foreach ($s in $tree.FindAll({ param($n) $n -is [StringConstantExpressionAst] -and $n.Parent -is [CommandAst] -and $n.Value -match '^([A-Za-z]:[\\/]|\\\\\w)' }, $true)) {
        if ($s.Parent.GetCommandName() -notin 'Write-Host', 'Write-Output', 'Write-Warning', 'Write-Error', 'Write-Verbose', 'echo', 'write') { $s }
    }
    if (-not $spots) { return $text }
    $paths = (& /usr/lib/maxos/maxos_paths.py -0 @($spots.Value)) -join "`n" -split [char] 0
    for ($i = @($spots).Count - 1; $i -ge 0; $i--) {
        $s = @($spots)[$i].Extent
        if ($paths[$i]) { $text = $text.Remove($s.StartOffset, $s.EndOffset - $s.StartOffset).Insert($s.StartOffset, "'" + $paths[$i].Replace("'", "''") + "'") }
    }
    $text
}

function PSConsoleHostReadLine {
    [Diagnostics.DebuggerHidden()] param()
    $good = $?  # must come first
    $last = $session.PSVariable.GetValue('LASTEXITCODE')
    if ($script:first) {
        $script:first = $false
        foreach ($n in Get-Names) { [void] $atStart.Add($n) }
        foreach ($n in '$?', '$^', '$$', '$LASTEXITCODE', '$Matches', '$StackTrace', '$input', '$args', '$foreach', '$switch') { [void] $atStart.Add($n) }
        foreach ($e in [Environment]::GetEnvironmentVariables().GetEnumerator()) { $known[$e.Key] = $e.Value }
        Send-Report 0
    } else {
        Send-Report $(if ($good) { 0 } elseif ($last) { $last } else { 1 })
    }
    $line = $from.ReadLine()
    if ($null -eq $line) { [Environment]::Exit(0) }  # the terminal is gone
    $part = $line.Split(' ')
    if ($part[1] -ne '-') {
        $new = [Collections.Generic.HashSet[string]]::new()
        foreach ($entry in (Decode $part[1]).Split([char] 0, [StringSplitOptions]::RemoveEmptyEntries)) {
            $name, $value = $entry.Split('=', 2)
            [void] $new.Add($name)
            if ($name -notin $windows) {
                [Environment]::SetEnvironmentVariable($name, $value)
                $known[$name] = $value
            }
        }
        foreach ($name in @($known.Keys)) {
            if (-not $new.Contains($name) -and $name -notin $windows) {
                [Environment]::SetEnvironmentVariable($name, $null)
                [void] $known.Remove($name)
            }
        }
    }
    foreach ($entry in (Decode $part[2]).Split([char] 0, [StringSplitOptions]::RemoveEmptyEntries)) {
        $name, $value = $entry.Split('=', 2)
        $old = ''
        if (-not $given.TryGetValue($name, [ref] $old) -or $old -cne $value) {
            $given[$name] = $value
            try { $session.PSVariable.Set("global:$name", $value) } catch { }
        }
    }
    $folder = Decode $part[0]
    if ($session.Path.CurrentFileSystemLocation.ProviderPath -cne $folder -and [IO.Directory]::Exists($folder)) {
        [void] $session.Path.SetLocation([WildcardPattern]::Escape($folder))
        [Environment]::CurrentDirectory = $folder
    }
    $text = Decode $part[3]
    $tokens = $errors = $null
    [void] [Parser]::ParseInput($text, [ref] $tokens, [ref] $errors)
    if ($errors | Where-Object IncompleteInput) {
        return "Write-Error -Message '$($errors[0].Message.Replace("'", "''"))' -Category ParserError"
    }
    if ($text -match '^\s*exit\s*;?\s*$') { return '' }
    Convert-Paths $text
}

# Something that shows nothing. An empty prompt would become "PS>".
function prompt { "`e[0m" }

Export-ModuleMember -Function PSConsoleHostReadLine, prompt
