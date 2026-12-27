# SPDX-License-Identifier: GPL-3.0-or-later
# PowerShell on MaxOS, for everyone: what scripts and hands from Windows expect.
# It runs before every script, so it only uses the fast ways.

# The short names that PowerShell leaves out on Linux
foreach ($a in (
        ('cat', 'Get-Content'), ('compare', 'Compare-Object'), ('cp', 'Copy-Item'), ('diff', 'Compare-Object'), ('kill', 'Stop-Process'), ('ls', 'Get-ChildItem'), ('man', 'help'), ('mount', 'New-PSDrive'), ('mv', 'Move-Item'),
        ('ps', 'Get-Process'), ('rm', 'Remove-Item'), ('rmdir', 'Remove-Item'), ('sleep', 'Start-Sleep'), ('sort', 'Sort-Object'), ('start', 'Start-Process'), ('tee', 'Tee-Object'), ('ac', 'Add-Content'),
        ('gcim', 'Get-CimInstance'), ('gin', 'Get-ComputerInfo'), ('gip', 'Get-NetIPConfiguration'), ('gsv', 'Get-Service'), ('gwmi', 'Get-WmiObject'), ('sasv', 'Start-Service'), ('spsv', 'Stop-Service'), ('stz', 'Set-TimeZone'), ('tnc', 'Test-NetConnection'))) {
    if (-not (Get-Alias $a[0] -ErrorAction Ignore)) { Set-Alias $a[0] $a[1] -Scope Global }
}
Remove-Variable a

# These exist on Linux, but only say that they don't work there
function global:Set-ExecutionPolicy { param([Parameter(Position = 0)] $ExecutionPolicy, $Scope, [switch] $Force, [switch] $Confirm) Write-Verbose 'MaxOS runs scripts without a policy.' }
function global:Unblock-File { param([Parameter(Position = 0, ValueFromPipeline)] $Path, $LiteralPath) process { } }
function global:Get-Clipboard { param([switch] $Raw, [string] $Delimiter) $text = & wl-paste --no-newline 2> $null; if ($Raw) { $text -join "`n" } else { $text } }
function global:Set-Clipboard {
    param([Parameter(Position = 0, ValueFromPipeline)] [string[]] $Value, [switch] $Append, [switch] $PassThru)
    begin { $all = [Collections.Generic.List[string]]::new(); if ($Append) { $all.AddRange([string[]]@(Get-Clipboard)) } }
    process { foreach ($v in $Value) { $all.Add($v) } }
    end { $all -join "`n" | & wl-copy; if ($PassThru) { $all } }
}

# Where Windows keeps things
if (-not $env:USERPROFILE) {
    $prefix = "$HOME/.local/share/maxos/windows/main/drive_c"
    $env:USERPROFILE = $HOME
    $env:USERNAME = [Environment]::UserName
    $env:USERDOMAIN = $env:COMPUTERNAME = [Environment]::MachineName.ToUpperInvariant()
    $env:TEMP = $env:TMP = '/tmp'
    $env:APPDATA = "$prefix/users/$($env:USERNAME)/AppData/Roaming"
    $env:LOCALAPPDATA = "$prefix/users/$($env:USERNAME)/AppData/Local"
    $env:ProgramData = "$prefix/ProgramData"
    $env:ProgramFiles = "$prefix/Program Files"
    $env:SystemRoot = $env:windir = "$prefix/windows"
    $env:SystemDrive = $env:HOMEDRIVE = 'C:'
    $env:HOMEPATH = "\Users\$($env:USERNAME)"
    $env:PUBLIC = '/home/Shared'
    $env:NUMBER_OF_PROCESSORS = [Environment]::ProcessorCount
    $env:PROCESSOR_ARCHITECTURE = 'AMD64'
    $env:OS = 'Windows_NT'
    Remove-Variable prefix
}

# C:\Users and the other drives, so that scripts with Windows paths find their files
& {
    $folder = "$HOME/.local/share/maxos/drives/C"
    if (-not [IO.Directory]::Exists($folder)) {
        try {
            [void] [IO.Directory]::CreateDirectory($folder)
            $prefix = "$HOME/.local/share/maxos/windows/main/drive_c"
            foreach ($l in ('Users', '/home'), ('Temp', '/tmp'), ('Windows', "$prefix/windows"), ('Program Files', "$prefix/Program Files"), ('Program Files (x86)', "$prefix/Program Files (x86)"), ('ProgramData', "$prefix/ProgramData")) {
                [void] [IO.File]::CreateSymbolicLink("$folder/$($l[0])", $l[1])
            }
        } catch { return }
    }
    $drives = $ExecutionContext.SessionState.Drive
    $files = $ExecutionContext.SessionState.Provider.Get('FileSystem')[0]
    $letter = [int][char] 'D'
    $places = @(, ('C', $folder)) + @(, ('Z', '/')) + @(foreach ($base in "/media/$([Environment]::UserName)", "/run/media/$([Environment]::UserName)", '/mnt') {
            if ([IO.Directory]::Exists($base)) { foreach ($d in [IO.Directory]::GetDirectories($base)) { if ($letter -lt [int][char] 'Z') { , ([string][char] $letter++, $d) } } }
        })
    foreach ($p in $places) {
        try { [void] $drives.New([Management.Automation.PSDriveInfo]::new($p[0], $files, $p[1], '', $null), 'Global') } catch { }
    }
}

# A name that nobody knows: say what does the same here
$ExecutionContext.SessionState.InvokeCommand.CommandNotFoundAction = {
    param($name, $found)
    if ($name -match '^get-' -and $name -notmatch '^get-\w+-') { $name = $name.Substring(4) }
    $text = [Linq.Enumerable]::FirstOrDefault([IO.File]::ReadLines('/usr/share/maxos/terminal/windows.tsv'), [Func[string, bool]] { param($l) $l.StartsWith("$name`tno`t", 'OrdinalIgnoreCase') -or $l.StartsWith("get-$name`tno`t", 'OrdinalIgnoreCase') })
    if ($text) {
        $found.CommandScriptBlock = { & /usr/lib/maxos/wincmd -c "explain $name" }.GetNewClosure()
        $found.StopSearch = $true
    }
}
