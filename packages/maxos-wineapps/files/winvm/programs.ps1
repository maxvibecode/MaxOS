# Tells MaxOS which programs are in the Start menu of Windows, so that they appear in its own menu.
# Runs at every sign-in. The folder of MaxOS is there only while MaxOS shows a window.
param([string]$Target = '\\tsclient\MaxOS\.local\share\maxos\winvm')
$ErrorActionPreference = 'SilentlyContinue'
for ($i = 0; $i -lt 30 -and -not (Test-Path $Target); $i++) { Start-Sleep 1 }
if (-not (Test-Path $Target)) { exit }
Add-Type -AssemblyName System.Drawing
$shell = New-Object -ComObject WScript.Shell
$icons = Join-Path $Target 'icons'
New-Item -ItemType Directory -Force $icons | Out-Null
$found = @()
do {
    $found = foreach ($file in Get-ChildItem "$env:ProgramData\Microsoft\Windows\Start Menu\Programs", "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter *.lnk) {
        $link = $shell.CreateShortcut($file.FullName)
        if ($link.TargetPath -notlike '*.exe' -or $link.TargetPath -like "$env:windir\*" -or $file.BaseName -match '(?i)uninstall|deinstall|readme|help$') { continue }
        $bytes = [Text.Encoding]::UTF8.GetBytes($link.TargetPath.ToLower())
        $id = -join ([Security.Cryptography.SHA1]::Create().ComputeHash($bytes)[0..5] | ForEach-Object { $_.ToString('x2') })
        $picture = Join-Path $icons "$id.png"
        if (-not (Test-Path $picture)) { [Drawing.Icon]::ExtractAssociatedIcon($link.TargetPath).ToBitmap().Save($picture) }
        [pscustomobject]@{ id = $id; name = $file.BaseName; program = $link.TargetPath; arguments = $link.Arguments; folder = $link.WorkingDirectory }
    }
    $text = ConvertTo-Json @($found | Sort-Object id -Unique) -Compress
    if ($text -ne $last) {
        [IO.File]::WriteAllText((Join-Path $Target 'programs.new'), $text)
        Move-Item (Join-Path $Target 'programs.new') (Join-Path $Target 'programs.json') -Force
        $last = $text
    }
    Start-Sleep 20
} while (Test-Path $Target)
