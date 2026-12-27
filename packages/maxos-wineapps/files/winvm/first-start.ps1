# Runs once inside Windows, at the end of its setup, from the disc that MaxOS adds.
# It switches on what MaxOS needs to show the windows of single programs: Remote Desktop, for this
# computer only, because the virtual machine can't be reached from the network.
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$ts = 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server'
Set-ItemProperty $ts fDenyTSConnections 0 -Type DWord
Set-ItemProperty "$ts\WinStations\RDP-Tcp" UserAuthentication 1 -Type DWord
Enable-NetFirewallRule -Group '@FirewallAPI.dll,-28752'
foreach ($set in @(
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services', 'fAllowUnlistedRemotePrograms', 1),
    @('HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Terminal Server\TSAppAllowList', 'fDisabledAllowList', 1),
    @('HKLM:\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services', 'fSingleSessionPerUser', 1))) {
    New-Item $set[0] -Force -ErrorAction SilentlyContinue | Out-Null
    Set-ItemProperty $set[0] $set[1] $set[2] -Type DWord
}
powercfg /hibernate off
foreach ($what in 'standby-timeout-ac', 'monitor-timeout-ac', 'disk-timeout-ac') { powercfg /change $what 0 }
# Shutting down from MaxOS means shutting down, not sleeping
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 3
powercfg /setactive SCHEME_CURRENT
$home_ = "$env:ProgramFiles\MaxOS"
New-Item -ItemType Directory -Force $home_ | Out-Null
Copy-Item "$here\programs.ps1" $home_
Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run' MaxOS "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$home_\programs.ps1`""
# The controller takes this shutdown as the sign that Windows is ready
Remove-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' AutoAdminLogon -ErrorAction SilentlyContinue
Remove-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon' DefaultPassword -ErrorAction SilentlyContinue
shutdown.exe /s /t 3
