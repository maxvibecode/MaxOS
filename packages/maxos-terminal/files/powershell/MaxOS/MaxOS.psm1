# SPDX-License-Identifier: GPL-3.0-or-later
# Commands that PowerShell only has on Windows, for MaxOS. They have the names, parameters and
# properties that scripts expect. PowerShell loads this module when one of them is first used.

function Json {
    # Runs a program that prints JSON
    $command, $rest = $args
    if (-not (Get-Command $command -CommandType Application -ErrorAction Ignore)) { return }
    $text = & $command @rest 2> $null
    if ($text) { try { $text | ConvertFrom-Json } catch { } }
}

function Lines {
    # What a program prints, or nothing if it isn't there
    $command, $rest = $args
    if (Get-Command $command -CommandType Application -ErrorAction Ignore) { & $command @rest 2> $null }
}

function Facts([string] $class) { & /usr/lib/maxos/wincmd -c "facts $class" | ConvertFrom-Json }

function Fits($value, [string[]] $patterns) {
    if (-not $patterns) { return $true }
    foreach ($p in $patterns) { if ($value -like $p) { return $true } }
    $false
}

function Missing([string] $what, [string] $id, $target) {
    $PSCmdlet = (Get-Variable PSCmdlet -Scope 1).Value
    $PSCmdlet.WriteError([Management.Automation.ErrorRecord]::new([Management.Automation.ItemNotFoundException]::new($what), $id, 'ObjectNotFound', $target))
}

# ---------------------------------------------------------------- services

# What Windows calls it -> what does that work here
$services = @{ spooler = 'cups'; dhcp = 'NetworkManager'; wlansvc = 'NetworkManager'; netman = 'NetworkManager'; bthserv = 'bluetooth'; w32time = 'systemd-timesyncd'; sshd = 'ssh'; lanmanserver = 'smbd'
    eventlog = 'systemd-journald'; schedule = 'cron'; audiosrv = 'user:pipewire'; audioendpointbuilder = 'user:wireplumber'; 'ssh-agent' = 'user:ssh-agent'; vmcompute = 'libvirtd'; winmgmt = 'dbus'; themes = 'user:maxos-shell' }

function Unit([string] $name) {
    $unit = $services[$name] ?? $name
    if ($unit.StartsWith('user:')) { '--user', $unit.Substring(5) } else { '--system', $unit }
}

function Get-Service {
    [CmdletBinding(DefaultParameterSetName = 'Default')]
    param(
        [Parameter(Position = 0, ParameterSetName = 'Default', ValueFromPipeline, ValueFromPipelineByPropertyName)] [Alias('ServiceName')] [string[]] $Name,
        [Parameter(ParameterSetName = 'DisplayName', Mandatory)] [string[]] $DisplayName, [string[]] $Include, [string[]] $Exclude, [string[]] $ComputerName)
    begin { $wanted = @() }
    process { $wanted += $Name }
    end {
        $wanted = @($wanted | Where-Object { $_ })
        $all = @{}
        foreach ($f in Json systemctl list-unit-files --type=service --output=json --no-pager) {
            $n = $f.unit_file -replace '\.service$'
            if ($n -notlike '*@') { $all[$n] = [pscustomobject]@{ PSTypeName = 'MaxOS.Service'; Status = 'Stopped'; Name = $n; DisplayName = $n; StartType = @{ enabled = 'Automatic'; 'enabled-runtime' = 'Automatic'; disabled = 'Manual'; masked = 'Disabled' }[$f.state] ?? 'Manual' } }
        }
        foreach ($u in Json systemctl list-units --type=service --all --output=json --no-pager) {
            $n = $u.unit -replace '\.service$'
            if ($u.load -eq 'not-found') { continue }
            if (-not $all.ContainsKey($n)) { $all[$n] = [pscustomobject]@{ PSTypeName = 'MaxOS.Service'; Status = 'Stopped'; Name = $n; DisplayName = $n; StartType = 'Automatic' } }
            $all[$n].DisplayName = $u.description
            $all[$n].Status = @{ active = 'Running'; activating = 'StartPending'; deactivating = 'StopPending' }[$u.active] ?? 'Stopped'
        }
        $shown = if ($wanted) {
            foreach ($w in $wanted) {
                $known = $services[$w]
                $found = @(if ($known -like 'user:*') {
                        $state = (& systemctl --user is-active $known.Substring(5) 2> $null) -eq 'active'
                        [pscustomobject]@{ PSTypeName = 'MaxOS.Service'; Status = if ($state) { 'Running' } else { 'Stopped' }; Name = $known.Substring(5); DisplayName = $known.Substring(5); StartType = 'Automatic' }
                    } else { $all.Values | Where-Object Name -Like ($known ?? $w) | Sort-Object Name })
                if ($found) { $found }
                elseif (-not [WildcardPattern]::ContainsWildcardCharacters($w)) { Missing "Cannot find any service with service name '$w'." 'NoServiceFoundForGivenName,MaxOS' $w }
            }
        } else { $all.Values | Where-Object { Fits $_.DisplayName $DisplayName } | Sort-Object Name }
        $shown | Where-Object { (Fits $_.Name $Include) -and -not ($Exclude -and (Fits $_.Name $Exclude)) } | Add-Member -MemberType AliasProperty ServiceName Name -PassThru
    }
}

function Change([string] $how, [string[]] $names, [switch] $show) {
    foreach ($n in $names) {
        $scope, $unit = Unit $n
        $problem = & systemctl $scope $how $unit 2>&1
        if ($LASTEXITCODE) { Write-Error "Service '$n' cannot be changed: $($problem -join ' ')" -Category OpenError -TargetObject $n }
        elseif ($show) { Get-Service $n }
    }
}

function Start-Service { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipeline, ValueFromPipelineByPropertyName)] [Alias('ServiceName')] [string[]] $Name, [switch] $PassThru) process { Change start $Name -show:$PassThru } }
function Stop-Service { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipeline, ValueFromPipelineByPropertyName)] [Alias('ServiceName')] [string[]] $Name, [switch] $Force, [switch] $NoWait, [switch] $PassThru) process { Change stop $Name -show:$PassThru } }
function Restart-Service { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipeline, ValueFromPipelineByPropertyName)] [Alias('ServiceName')] [string[]] $Name, [switch] $Force, [switch] $PassThru) process { Change restart $Name -show:$PassThru } }
function Set-Service {
    [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [Alias('ServiceName')] [string] $Name, [ValidateSet('Automatic', 'AutomaticDelayedStart', 'Manual', 'Disabled')] [string] $StartupType, [ValidateSet('Running', 'Stopped')] [string] $Status, [switch] $PassThru)
    if ($StartupType) {
        if ($StartupType -ne 'Disabled') { Change unmask $Name }
        Change @{ Automatic = 'enable'; AutomaticDelayedStart = 'enable'; Manual = 'disable'; Disabled = 'mask' }[$StartupType] $Name
    }
    if ($Status) { Change @{ Running = 'start'; Stopped = 'stop' }[$Status] $Name }
    if ($PassThru) { Get-Service $Name }
}

# ---------------------------------------------------------------- the network

function Get-NetAdapter {
    [CmdletBinding()] param([Parameter(Position = 0, ValueFromPipelineByPropertyName)] [Alias('ifAlias', 'InterfaceAlias')] [string[]] $Name = '*', [string[]] $InterfaceDescription, [int[]] $InterfaceIndex, [switch] $Physical, [switch] $IncludeHidden)
    process {
        $about = @{}
        foreach ($a in Facts nic) { $about[$a.NetConnectionID] = $a.Name }
        foreach ($l in Json ip -json link) {
            if ($l.link_type -eq 'loopback' -or -not (Fits $l.ifname $Name) -or ($InterfaceIndex -and $l.ifindex -notin $InterfaceIndex)) { continue }
            $real = Test-Path "/sys/class/net/$($l.ifname)/device"
            if ($Physical -and -not $real) { continue }
            $speed = try { [long](Get-Content "/sys/class/net/$($l.ifname)/speed" -ErrorAction Stop) } catch { -1 }
            $text = if ($speed -ge 1000) { "$([math]::Round($speed / 1000, 1)) Gbps" } elseif ($speed -gt 0) { "$speed Mbps" } else { '' }
            $one = [pscustomobject]@{ PSTypeName = 'MaxOS.NetAdapter'; Name = $l.ifname; InterfaceDescription = $about[$l.ifname] ?? $l.ifname; ifIndex = $l.ifindex; Status = if ('LOWER_UP' -in $l.flags) { 'Up' } elseif ('UP' -in $l.flags) { 'Disconnected' } else { 'Disabled' }
                MacAddress = "$($l.address)".Replace(':', '-').ToUpper(); LinkSpeed = $text; MtuSize = $l.mtu; MediaType = if (Test-Path "/sys/class/net/$($l.ifname)/wireless") { 'Native 802.11' } else { '802.3' }; Virtual = -not $real; InterfaceAlias = $l.ifname; InterfaceIndex = $l.ifindex }
            if (Fits $one.InterfaceDescription $InterfaceDescription) { $one }
        }
    }
}
function Enable-NetAdapter { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [string[]] $Name, [switch] $Confirm) process { foreach ($n in $Name) { & nmcli device connect $n > $null } } }
function Disable-NetAdapter { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [string[]] $Name, [switch] $Confirm) process { foreach ($n in $Name) { & nmcli device disconnect $n > $null } } }
function Restart-NetAdapter { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [string[]] $Name) process { foreach ($n in $Name) { & nmcli device disconnect $n > $null; & nmcli device connect $n > $null } } }

function Get-NetIPAddress {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $IPAddress, [Parameter(ValueFromPipelineByPropertyName)] [string[]] $InterfaceAlias, [int[]] $InterfaceIndex, [ValidateSet('IPv4', 'IPv6')] [string[]] $AddressFamily)
    process {
        foreach ($l in Json ip -json addr) {
            if (-not (Fits $l.ifname $InterfaceAlias) -or ($InterfaceIndex -and $l.ifindex -notin $InterfaceIndex)) { continue }
            foreach ($a in $l.addr_info) {
                $family = if ($a.family -eq 'inet6') { 'IPv6' } else { 'IPv4' }
                if (($AddressFamily -and $family -notin $AddressFamily) -or -not (Fits $a.local $IPAddress)) { continue }
                [pscustomobject]@{ PSTypeName = 'MaxOS.NetIPAddress'; IPAddress = $a.local; InterfaceIndex = $l.ifindex; InterfaceAlias = $l.ifname; AddressFamily = $family; Type = 'Unicast'; PrefixLength = $a.prefixlen
                    PrefixOrigin = if ($a.dynamic) { 'Dhcp' } elseif ($a.scope -eq 'link') { 'WellKnown' } else { 'Manual' }; SuffixOrigin = if ($a.dynamic) { 'Dhcp' } elseif ($a.scope -eq 'link') { 'Link' } else { 'Manual' }; AddressState = 'Preferred' } | Add-Member ScriptMethod ToString { $this.IPAddress } -Force -PassThru
            }
        }
    }
}

function Get-NetIPConfiguration {
    [CmdletBinding()] param([Parameter(Position = 0)] [Alias('Interface')] [string[]] $InterfaceAlias, [switch] $All, [switch] $Detailed)
    $routes = @(Json ip -json route show default) + @(Json ip -json -6 route show default)
    foreach ($a in Get-NetAdapter) {
        if (-not (Fits $a.Name $InterfaceAlias)) { continue }
        $own = Get-NetIPAddress -InterfaceAlias $a.Name
        [pscustomobject]@{ InterfaceAlias = $a.Name; InterfaceIndex = $a.ifIndex; InterfaceDescription = $a.InterfaceDescription; IPv4Address = $own | Where-Object AddressFamily -EQ IPv4; IPv6Address = $own | Where-Object { $_.AddressFamily -eq 'IPv6' -and $_.PrefixOrigin -ne 'WellKnown' }
            IPv4DefaultGateway = ($routes | Where-Object { $_.dev -eq $a.Name -and $_.gateway -notlike '*:*' }).gateway; IPv6DefaultGateway = ($routes | Where-Object { $_.dev -eq $a.Name -and $_.gateway -like '*:*' }).gateway
            DNSServer = (Get-DnsClientServerAddress).ServerAddresses }
    }
}

function Get-NetRoute {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $DestinationPrefix, [string[]] $InterfaceAlias, [ValidateSet('IPv4', 'IPv6')] [string[]] $AddressFamily)
    $index = @{}
    foreach ($l in Json ip -json link) { $index[$l.ifname] = $l.ifindex }
    foreach ($family in 'IPv6', 'IPv4') {
        if ($AddressFamily -and $family -notin $AddressFamily) { continue }
        $six = $family -eq 'IPv6'
        foreach ($r in Json ip -json $(if ($six) { '-6' } else { '-4' }) route) {
            $to = if ($r.dst -eq 'default') { if ($six) { '::/0' } else { '0.0.0.0/0' } } elseif ($r.dst -notlike '*/*') { "$($r.dst)/$(if ($six) { 128 } else { 32 })" } else { $r.dst }
            if ((Fits $to $DestinationPrefix) -and (Fits $r.dev $InterfaceAlias)) {
                [pscustomobject]@{ PSTypeName = 'MaxOS.NetRoute'; ifIndex = $index[$r.dev]; DestinationPrefix = $to; NextHop = $r.gateway ?? $(if ($six) { '::' } else { '0.0.0.0' }); RouteMetric = $r.metric ?? 0; InterfaceAlias = $r.dev; InterfaceIndex = $index[$r.dev]; AddressFamily = $family }
            }
        }
    }
}

function Get-NetNeighbor {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $IPAddress, [string[]] $InterfaceAlias)
    foreach ($n in Json ip -json neigh) {
        if ((Fits $n.dst $IPAddress) -and (Fits $n.dev $InterfaceAlias)) { [pscustomobject]@{ IPAddress = $n.dst; LinkLayerAddress = "$($n.lladdr)".Replace(':', '-').ToUpper(); State = (Get-Culture).TextInfo.ToTitleCase("$($n.state)".ToLower()); InterfaceAlias = $n.dev } }
    }
}

function Sockets([string] $how) {
    foreach ($line in & ss -Hanp $how 2> $null) {
        $p = $line -split '\s+', 7
        $here, $there = foreach ($a in $p[3], $p[4]) { , (($a -replace '%\w+') -split ':(?=[^:]*$)') }
        $clean = { param($a) $a.Trim('[]').Replace('*', '0.0.0.0') -replace '^::ffff:' }
        [pscustomobject]@{ PSTypeName = 'MaxOS.NetTCPConnection'; LocalAddress = & $clean $here[0]; LocalPort = [int]$here[1]; RemoteAddress = & $clean $there[0]; RemotePort = if ($there[1] -eq '*') { 0 } else { [int]$there[1] }
            State = @{ LISTEN = 'Listen'; ESTAB = 'Established'; 'TIME-WAIT' = 'TimeWait'; 'CLOSE-WAIT' = 'CloseWait'; 'SYN-SENT' = 'SynSent'; 'SYN-RECV' = 'SynReceived'; 'FIN-WAIT-1' = 'FinWait1'; 'FIN-WAIT-2' = 'FinWait2'; 'LAST-ACK' = 'LastAck'; CLOSING = 'Closing' }[$p[0]] ?? 'Bound'
            OwningProcess = if ($p[5] -match 'pid=(\d+)') { [int]$Matches[1] } else { 0 } }
    }
}
function Get-NetTCPConnection {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $LocalAddress, [int[]] $LocalPort, [string[]] $RemoteAddress, [int[]] $RemotePort, [string[]] $State, [int[]] $OwningProcess)
    $found = Sockets '-t' | Where-Object { (Fits $_.LocalAddress $LocalAddress) -and (Fits $_.RemoteAddress $RemoteAddress) -and (Fits $_.State $State) -and (-not $LocalPort -or $_.LocalPort -in $LocalPort) -and (-not $RemotePort -or $_.RemotePort -in $RemotePort) -and (-not $OwningProcess -or $_.OwningProcess -in $OwningProcess) }
    if (-not $found -and $LocalPort) { Missing "No connections found with LocalPort $LocalPort." 'NotFound,MaxOS' $LocalPort }
    $found
}
function Get-NetUDPEndpoint {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $LocalAddress, [int[]] $LocalPort)
    Sockets '-u' | Where-Object { (Fits $_.LocalAddress $LocalAddress) -and (-not $LocalPort -or $_.LocalPort -in $LocalPort) } | Select-Object LocalAddress, LocalPort, OwningProcess
}

function Test-NetConnection {
    [CmdletBinding()] param([Parameter(Position = 0, ValueFromPipeline)] [Alias('RemoteAddress', 'cn')] [string] $ComputerName = 'deb.debian.org', [Parameter(Position = 1)] [ValidateSet('HTTP', 'RDP', 'SMB', 'WINRM')] [string] $CommonTCPPort, [Alias('RemotePort')] [int] $Port, [switch] $TraceRoute, [ValidateSet('Quiet', 'Detailed')] [string] $InformationLevel)
    process {
        if ($CommonTCPPort) { $Port = @{ HTTP = 80; RDP = 3389; SMB = 445; WINRM = 5985 }[$CommonTCPPort] }
        $address = try { [Net.Dns]::GetHostAddresses($ComputerName) | Sort-Object { $_.AddressFamily -ne 'InterNetwork' } | Select-Object -First 1 } catch { $null }
        if (-not $address) {
            Write-Warning "Name resolution of $ComputerName failed"
            if ($InformationLevel -eq 'Quiet') { return $false }
            return [pscustomobject]@{ ComputerName = $ComputerName; RemoteAddress = $null; PingSucceeded = $false }
        }
        $way = Json ip -json route get $address.ToString()
        $result = [ordered]@{ ComputerName = $ComputerName; RemoteAddress = $address.ToString() }
        if ($Port) { $result.RemotePort = $Port }
        $result.InterfaceAlias = $way.dev
        $result.SourceAddress = $way.prefsrc
        $good = $false
        if ($Port) {
            $socket = [Net.Sockets.TcpClient]::new($address.AddressFamily)
            try { $good = $socket.ConnectAsync($address, $Port).Wait(5000) -and $socket.Connected } catch { } finally { $socket.Dispose() }
            if (-not $good) { Write-Warning "TCP connect to ($address : $Port) failed" }
        }
        if (-not $good) {
            $answer = & ping -n -c 1 -W 3 $address.ToString() 2> $null | Select-String 'time=([\d.]+)'
            $result.PingSucceeded = [bool]$answer
            $result.'PingReplyDetails (RTT)' = if ($answer) { "$([math]::Round([double]$answer.Matches[0].Groups[1].Value)) ms" } else { '0 ms' }
        }
        if ($Port) { $result.TcpTestSucceeded = $good }
        if ($TraceRoute) { $result.TraceRoute = @(& traceroute -n -w 1 -q 1 $address.ToString() 2> $null | Select-Object -Skip 1 | ForEach-Object { ($_.Trim() -split '\s+')[1] }) }
        if ($InformationLevel -eq 'Quiet') { if ($Port) { $good } else { $result.PingSucceeded } } else { [pscustomobject]$result }
    }
}

function Resolve-DnsName {
    [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipeline)] [string] $Name, [Parameter(Position = 1)] [string] $Type = 'A_AAAA', [string[]] $Server, [switch] $DnsOnly, [switch] $NoHostsFile, [switch] $QuickTimeout)
    process {
        $at = foreach ($s in $Server) { "@$s" }
        $found = 0
        if ($Name -match '^[\d.]+$|^[0-9a-f:]*:[0-9a-f:]+$') { $lines = & dig +noall +answer +time=3 +tries=1 @at -x $Name }
        else { $lines = foreach ($t in $(if ($Type -eq 'A_AAAA') { 'AAAA', 'A' } else { $Type })) { & dig +noall +answer +time=3 +tries=1 @at $Name $t } }
        foreach ($l in $lines | Where-Object { $_ -and $_ -notlike ';*' } | Select-Object -Unique) {
            $p = $l -split '\s+', 5
            $one = [ordered]@{ PSTypeName = 'MaxOS.DnsRecord'; Name = $p[0].TrimEnd('.'); Type = $p[3]; TTL = [int]$p[1]; Section = 'Answer' }
            switch ($p[3]) {
                { $_ -in 'A', 'AAAA' } { $one.IPAddress = $p[4] }
                'MX' { $one.Preference, $one.NameExchange = $p[4] -split ' '; $one.Preference = [int]$one.Preference }
                'TXT' { $one.Strings = @([regex]::Matches($p[4], '"([^"]*)"').ForEach({ $_.Groups[1].Value })) }
                default { $one.NameHost = $p[4].TrimEnd('.') }
            }
            $found++
            [pscustomobject]$one
        }
        if (-not $found) { Missing "$Name : DNS name does not exist or has no such record." 'DNS_ERROR_RCODE_NAME_ERROR,MaxOS' $Name }
    }
}
function Get-DnsClientServerAddress {
    [CmdletBinding()] param([string[]] $InterfaceAlias)
    $servers = @(Get-Content /etc/resolv.conf | Where-Object { $_ -match '^nameserver\s+(\S+)' } | ForEach-Object { $Matches[1] })
    foreach ($a in Get-NetAdapter) { if (Fits $a.Name $InterfaceAlias) { [pscustomobject]@{ InterfaceAlias = $a.Name; InterfaceIndex = $a.ifIndex; AddressFamily = 'IPv4'; ServerAddresses = $servers } } }
}
function Clear-DnsClientCache { [CmdletBinding()] param() & /usr/lib/maxos/wincmd -c 'ipconfig /flushdns' | Write-Verbose }
function Get-NetConnectionProfile {
    [CmdletBinding()] param()
    foreach ($l in Lines nmcli -t -f 'NAME,DEVICE,TYPE' connection show --active) {
        $p = $l -split '(?<!\\):'
        if ($p[2] -ne 'loopback') { [pscustomobject]@{ Name = $p[0].Replace('\:', ':'); InterfaceAlias = $p[1]; NetworkCategory = 'Public'; IPv4Connectivity = 'Internet' } }
    }
}
function Get-NetFirewallProfile {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Name)
    $state = Json maxos-firewall status --json
    foreach ($n in 'Domain', 'Private', 'Public') { if (Fits $n $Name) { [pscustomobject]@{ Name = $n; Enabled = [bool]$state.on; DefaultInboundAction = 'Block'; DefaultOutboundAction = 'Allow' } } }
}
function Set-NetFirewallProfile {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Name, [switch] $All, $Enabled)
    & maxos-firewall $(if ("$Enabled" -in 'True', '1') { 'on' } else { 'off' })
}

# ---------------------------------------------------------------- the computer

function Convert-Row($row, [string] $class) {
    foreach ($p in $row.PSObject.Properties) { if ($p.Value -is [string] -and $p.Value -match '^\d{14}\.\d{6}$') { $p.Value = [datetime]::ParseExact($p.Value.Substring(0, 14), 'yyyyMMddHHmmss', $null) } }
    $row.PSObject.TypeNames.Insert(0, "MaxOS.$class")
    $row
}
function Get-CimInstance {
    [CmdletBinding()] param([Parameter(Position = 0, ValueFromPipeline)] [Alias('Class')] [string] $ClassName, [string] $Filter, [string] $Query, [string[]] $Property, [string] $Namespace, [string[]] $ComputerName)
    process {
        if ($Query -match '^\s*select\s+(.+?)\s+from\s+(\w+)(?:\s+where\s+(.+))?$') { $ClassName, $Filter = $Matches[2], $Matches[3]; if ($Matches[1] -ne '*') { $Property = $Matches[1] -split '\s*,\s*' } }
        $rows = Facts $ClassName
        if ($null -eq $rows) { Missing "MaxOS has no data for the class $ClassName. It knows: Win32_OperatingSystem, _Processor, _BIOS, _BaseBoard, _ComputerSystem, _LogicalDisk, _DiskDrive, _PhysicalMemory, _VideoController, _NetworkAdapter, _Process, _Service, _UserAccount." 'HRESULT 0x80041010,MaxOS' $ClassName; return }
        if ($Filter) {
            $test = [regex]::Replace($Filter, "(\w+)\s*(<>|!=|>=|<=|=|>|<|\blike\b)\s*('[^']*'|`"[^`"]*`"|[\w.]+)", {
                    param($m) $how = @{ '=' = '-eq'; '<>' = '-ne'; '!=' = '-ne'; '>' = '-gt'; '<' = '-lt'; '>=' = '-ge'; '<=' = '-le'; 'like' = '-like' }[$m.Groups[2].Value.ToLower()]
                    $value = $m.Groups[3].Value.Trim('''"').Replace("'", "''")
                    if ($how -eq '-like') { $value = $value.Replace('%', '*') }
                    '($_.' + $m.Groups[1].Value + " $how '" + $value + "')" }, 'IgnoreCase') -replace '\bAND\b', '-and' -replace '\bOR\b', '-or' -replace '\bNOT\b', '-not'
            if ($test -notmatch '[;`$]\(|&|\|') { $rows = $rows | Where-Object ([scriptblock]::Create($test)) }
        }
        foreach ($r in $rows) { $one = Convert-Row $r $ClassName; if ($Property) { $one | Select-Object $Property } else { $one } }
    }
}
function Get-WmiObject {
    [CmdletBinding()] param([Parameter(Position = 0)] [Alias('ClassName')] [string] $Class, [Parameter(Position = 1)] [string[]] $Property, [string] $Filter, [string] $Query, [string] $Namespace, [string[]] $ComputerName, [switch] $List)
    $more = @{}
    foreach ($n in 'Property', 'Filter', 'Query') { if ($PSBoundParameters[$n]) { $more[$n] = $PSBoundParameters[$n] } }
    Get-CimInstance $Class @more
}

function Get-ComputerInfo {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Property)
    $os, $cpu, $bios, $pc = (Facts os), (Facts cpu), (Facts bios), (Facts computersystem)
    $up = [datetime]::Now.AddSeconds( - [double]((Get-Content /proc/uptime) -split ' ')[0])
    $all = [pscustomobject][ordered]@{
        WindowsProductName = $os.Caption; WindowsVersion = $os.Version; BiosManufacturer = $bios.Manufacturer; BiosName = $bios.SMBIOSBIOSVersion; BiosReleaseDate = $bios.ReleaseDate; BiosFirmwareType = if (Test-Path /sys/firmware/efi) { 'Uefi' } else { 'Bios' }
        CsName = $pc.Name; CsDNSHostName = [Environment]::MachineName; CsManufacturer = $pc.Manufacturer; CsModel = $pc.Model; CsNumberOfLogicalProcessors = $cpu.NumberOfLogicalProcessors; CsNumberOfProcessors = 1; CsProcessors = @($cpu.Name)
        CsSystemType = 'x64-based PC'; CsTotalPhysicalMemory = $pc.TotalPhysicalMemory; CsUserName = $pc.UserName; OsName = $os.Caption; OsType = 'LINUX'; OsVersion = $os.Version; OsBuildNumber = $os.BuildNumber; OsArchitecture = '64-bit'
        OsLastBootUpTime = $up; OsUptime = [datetime]::Now - $up; OsLocalDateTime = [datetime]::Now; OsTotalVisibleMemorySize = $os.TotalVisibleMemorySize; OsFreePhysicalMemory = $os.FreePhysicalMemory; OsNumberOfProcesses = @(Get-Process).Count
        OsLocale = (Get-Culture).Name; OsWindowsDirectory = $env:windir; TimeZone = (Get-TimeZone).DisplayName; KeyboardLayout = (Get-Culture).Name; PowerPlatformRole = if (Test-Path /sys/class/power_supply/BAT*) { 'Mobile' } else { 'Desktop' } }
    if ($Property) { $all | Select-Object $Property } else { $all }
}
function Rename-Computer { [CmdletBinding()] param([Parameter(Position = 0, Mandatory)] [string] $NewName, [switch] $Restart, [switch] $Force) & hostnamectl set-hostname $NewName; if (-not $LASTEXITCODE) { if ($Restart) { Restart-Computer } else { Write-Warning "The changes will take effect after you restart the computer $([Environment]::MachineName)." } } }
function Set-TimeZone { [CmdletBinding(DefaultParameterSetName = 'Id')] param([Parameter(ParameterSetName = 'Id', Mandatory)] [string] $Id, [Parameter(Position = 0, ParameterSetName = 'Name', Mandatory)] [string] $Name) $zone = if ($Id) { $Id } else { $Name }; $iana = ''; if ([TimeZoneInfo]::TryConvertWindowsIdToIanaId($zone, [ref] $iana)) { $zone = $iana }; & timedatectl set-timezone $zone }
function Confirm-SecureBootUEFI { [CmdletBinding()] param() if (-not (Test-Path /sys/firmware/efi)) { Write-Error 'Cmdlet not supported on this platform: this computer starts without UEFI.' -Category NotImplemented; return }; $f = Get-Item /sys/firmware/efi/efivars/SecureBoot-* -ErrorAction Ignore; [bool]($f -and [IO.File]::ReadAllBytes($f.FullName)[4] -eq 1) }
function Get-Tpm { [CmdletBinding()] param() $there = Test-Path /dev/tpm0; [pscustomobject]@{ TpmPresent = $there; TpmReady = $there; TpmEnabled = $there; ManufacturerVersion = if ($there) { "TPM $(Get-Content /sys/class/tpm/tpm0/tpm_version_major -ErrorAction Ignore)" } } }
function Get-PnpDevice {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $InstanceId, [string[]] $FriendlyName, [string[]] $Class, [switch] $PresentOnly, [string[]] $Status)
    $found = @(foreach ($l in Lines lspci -mm) { $p = [regex]::Matches($l, '"([^"]*)"').ForEach({ $_.Groups[1].Value }); [pscustomobject]@{ PSTypeName = 'MaxOS.PnpDevice'; Status = 'OK'; Class = $p[0]; FriendlyName = "$($p[1]) $($p[2])"; InstanceId = "PCI\$($l.Split(' ')[0])" } }
        foreach ($l in Lines lsusb) { if ($l -match '^Bus (\d+) Device (\d+): ID (\S+)\s*(.*)') { [pscustomobject]@{ PSTypeName = 'MaxOS.PnpDevice'; Status = 'OK'; Class = 'USB'; FriendlyName = $Matches[4]; InstanceId = "USB\$($Matches[3])" } } })
    $found | Where-Object { (Fits $_.InstanceId $InstanceId) -and (Fits $_.FriendlyName $FriendlyName) -and (Fits $_.Class $Class) -and (Fits $_.Status $Status) }
}
function Get-Counter {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Counter = ('\Processor(_Total)\% Processor Time', '\Memory\Available MBytes'), [int] $SampleInterval = 1, [int] $MaxSamples = 1, [switch] $Continuous)
    for ($i = 0; $Continuous -or $i -lt $MaxSamples; $i++) {
        $a = (Get-Content /proc/stat -TotalCount 1) -split '\s+'; Start-Sleep $SampleInterval; $b = (Get-Content /proc/stat -TotalCount 1) -split '\s+'
        $all = 0; 1..8 | ForEach-Object { $all += [long]$b[$_] - [long]$a[$_] }
        $busy = 100 * (1 - ([long]$b[4] + [long]$b[5] - [long]$a[4] - [long]$a[5]) / [math]::Max(1, $all))
        $memory = @{}; foreach ($l in Get-Content /proc/meminfo) { $n, $v = $l -split ':\s+'; $memory[$n] = [long]($v -replace '\D') }
        $samples = foreach ($c in $Counter) {
            $value = switch -Wildcard ($c) { '*processor time' { $busy } '*available mbytes' { $memory.MemAvailable / 1024 } '*available bytes' { $memory.MemAvailable * 1024 } '*committed bytes in use' { 100 - 100 * $memory.MemAvailable / $memory.MemTotal } default { $null } }
            if ($null -eq $value) { Missing "The specified object was not found on the computer: $c" 'CounterApiError,MaxOS' $c } else { [pscustomobject]@{ Path = $c; InstanceName = '_total'; CookedValue = $value } }
        }
        [pscustomobject]@{ PSTypeName = 'MaxOS.CounterSet'; Timestamp = [datetime]::Now; CounterSamples = @($samples) }
    }
}

# ---------------------------------------------------------------- drives

function Blocks { (Json lsblk -J -b -o 'NAME,PATH,TYPE,SIZE,MODEL,SERIAL,TRAN,ROTA,FSTYPE,LABEL,UUID,MOUNTPOINT,FSAVAIL,PARTTYPENAME,PARTN,PTTYPE,HOTPLUG,RO').blockdevices | Where-Object { $_.name -notmatch '^(zram|ram)' } }
function Size([double] $n) { switch ($n) { { $_ -ge 1TB } { return '{0:0.##} TB' -f ($n / 1TB) } { $_ -ge 1GB } { return '{0:0.##} GB' -f ($n / 1GB) } { $_ -ge 1MB } { return '{0:0.##} MB' -f ($n / 1MB) } default { return '{0:0} KB' -f ($n / 1KB) } } }
function Get-Disk {
    [CmdletBinding()] param([Parameter(Position = 0)] [int[]] $Number, [string[]] $FriendlyName)
    $i = 0
    foreach ($d in Blocks | Where-Object type -EQ disk) {
        $n = $i++
        if (($null -ne $Number -and $n -notin $Number) -or -not (Fits $d.model $FriendlyName)) { continue }
        [pscustomobject]@{ PSTypeName = 'MaxOS.Disk'; Number = $n; FriendlyName = $d.model ?? $d.name; SerialNumber = $d.serial; HealthStatus = 'Healthy'; OperationalStatus = 'Online'; Size = $d.size; PartitionStyle = @{ gpt = 'GPT'; dos = 'MBR' }[$d.pttype ?? ''] ?? 'RAW'; BusType = "$($d.tran)".ToUpper(); Path = $d.path; IsReadOnly = $d.ro }
    }
}
function Get-PhysicalDisk {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $FriendlyName)
    $i = 0
    foreach ($d in Blocks | Where-Object type -EQ disk) { $n = $i++; if (Fits $d.model $FriendlyName) { [pscustomobject]@{ PSTypeName = 'MaxOS.PhysicalDisk'; DeviceId = $n; FriendlyName = $d.model ?? $d.name; SerialNumber = $d.serial; MediaType = if ($d.rota) { 'HDD' } else { 'SSD' }; BusType = "$($d.tran)".ToUpper(); OperationalStatus = 'OK'; HealthStatus = 'Healthy'; Size = $d.size } } }
}
function Get-Partition {
    [CmdletBinding()] param([int[]] $DiskNumber, [int[]] $PartitionNumber, [string] $DriveLetter)
    $i = 0
    foreach ($d in Blocks | Where-Object type -EQ disk) {
        $n = $i++
        foreach ($p in $d.children | Where-Object type -EQ part) {
            if (($null -ne $DiskNumber -and $n -notin $DiskNumber) -or ($PartitionNumber -and $p.partn -notin $PartitionNumber)) { continue }
            [pscustomobject]@{ PSTypeName = 'MaxOS.Partition'; DiskNumber = $n; PartitionNumber = $p.partn; Path = $p.path; Size = $p.size; Type = $p.parttypename; MountPoint = $p.mountpoint }
        }
    }
}
function Get-Volume {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $DriveLetter, [string[]] $FileSystemLabel, [string] $FilePath)
    $letters = @{}
    foreach ($d in Facts logicaldisk) { $letters[$d.VolumeName] = $d.DeviceID[0] }
    $walk = { param($b) if ($b.fstype -and $b.fstype -notin 'crypto_LUKS', 'LVM2_member', 'swap') { $b }; foreach ($c in $b.children) { & $walk $c } }
    $all = foreach ($b in Blocks) { & $walk $b }
    foreach ($v in $all | Sort-Object uuid, path -Unique) {
        $l = if ($v.mountpoint -eq '/') { 'C' } elseif ($v.mountpoint) { $letters[(Split-Path $v.mountpoint -Leaf)] }
        if (($DriveLetter -and $l -notin $DriveLetter.TrimEnd(':')) -or -not (Fits $v.label $FileSystemLabel)) { continue }
        [pscustomobject]@{ PSTypeName = 'MaxOS.Volume'; DriveLetter = $l; FileSystemLabel = $v.label; FileSystem = "$($v.fstype)".ToUpper(); DriveType = if ($v.hotplug) { 'Removable' } else { 'Fixed' }; HealthStatus = 'Healthy'; OperationalStatus = 'OK'; SizeRemaining = $v.fsavail; Size = $v.size; Path = $v.path; MountPoint = $v.mountpoint }
    }
}
function Mount-DiskImage {
    [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [Alias('FullName')] [string] $ImagePath, [switch] $PassThru)
    process {
        $file = (Resolve-Path -LiteralPath $ImagePath -ErrorAction Stop).ProviderPath
        $made = & udisksctl loop-setup -r -f $file
        if ($LASTEXITCODE) { return }
        $device = [regex]::Match("$made", '/dev/loop\d+').Value
        Start-Sleep -Milliseconds 300
        foreach ($d in Get-ChildItem "$device*") { & udisksctl mount -b $d.FullName 2> $null | Write-Host }
        if ($PassThru) { [pscustomobject]@{ ImagePath = $file; DevicePath = $device; Attached = $true } }
    }
}
function Dismount-DiskImage {
    [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [string] $ImagePath)
    process {
        $file = (Resolve-Path -LiteralPath $ImagePath -ErrorAction Stop).ProviderPath
        foreach ($l in (Json losetup -J -l).loopdevices | Where-Object 'back-file' -EQ $file) { foreach ($d in Get-ChildItem "$($l.name)*") { & udisksctl unmount -b $d.FullName 2> $null | Out-Null }; & udisksctl loop-delete -b $l.name }
    }
}

# ---------------------------------------------------------------- the log

function Events([int] $count, [string[]] $more) {
    & journalctl -o json --no-pager -n $count -r @more 2> $null | ForEach-Object {
        $e = $_ | ConvertFrom-Json -AsHashtable
        $level = [int]($e.PRIORITY ?? 6)
        $text = $e.MESSAGE
        if ($text -is [array]) { $text = [Text.Encoding]::UTF8.GetString([byte[]]$text) }
        [pscustomobject]@{ PSTypeName = 'MaxOS.Event'; TimeCreated = [DateTimeOffset]::FromUnixTimeMilliseconds([long]([long]$e.__REALTIME_TIMESTAMP / 1000)).LocalDateTime; Id = [int]($e._PID ?? 0); LevelDisplayName = if ($level -le 2) { 'Critical' } elseif ($level -eq 3) { 'Error' } elseif ($level -eq 4) { 'Warning' } else { 'Information' }
            Message = $text; ProviderName = $e.SYSLOG_IDENTIFIER ?? $e._COMM; Level = [math]::Max(1, $level - 1); LogName = if ($e._TRANSPORT -eq 'kernel') { 'System' } else { 'Application' }; MachineName = $e._HOSTNAME }
    }
}
function Get-WinEvent {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $LogName, [long] $MaxEvents = 200, [string[]] $ProviderName, [hashtable] $FilterHashtable, [string] $ListLog, [switch] $Oldest)
    if ($ListLog) { 'Application', 'Security', 'System' | Where-Object { $_ -like $ListLog } | ForEach-Object { [pscustomobject]@{ LogMode = 'Circular'; LogName = $_ } }; return }
    $more = @()
    if ($FilterHashtable) {
        $LogName ??= $FilterHashtable.LogName; $ProviderName ??= $FilterHashtable.ProviderName
        if ($FilterHashtable.StartTime) { $more += "--since=$(([datetime]$FilterHashtable.StartTime).ToString('yyyy-MM-dd HH:mm:ss'))" }
        if ($FilterHashtable.EndTime) { $more += "--until=$(([datetime]$FilterHashtable.EndTime).ToString('yyyy-MM-dd HH:mm:ss'))" }
        if ($FilterHashtable.Level) { $l = @($FilterHashtable.Level) | Measure-Object -Maximum; $more += "--priority=$(@(6, 2, 3, 4, 6, 7)[[int]$l.Maximum])" }
    }
    foreach ($p in $ProviderName) { $more += '-t', $p }
    if ($LogName -and @($LogName).Count -eq 1 -and $LogName[0] -eq 'System' -and -not $ProviderName) { $more += '-b' }
    if ('Security' -in $LogName) { $more += '-t', 'sudo', '-t', 'polkitd', '-t', 'maxos-greeter', '-t', 'sshd' }
    $found = Events $MaxEvents $more
    if (-not $found) { Missing 'No events were found that match the specified selection criteria.' 'NoMatchingEventsFound,MaxOS' $LogName }
    elseif ($Oldest) { $found | Sort-Object TimeCreated } else { $found }
}
function Get-EventLog {
    [CmdletBinding()] param([Parameter(Position = 0)] [string] $LogName, [int] $Newest = 100, [string[]] $EntryType, [string[]] $Source, [string] $Message, [datetime] $After, [datetime] $Before, [switch] $List)
    if ($List) { return Get-WinEvent -ListLog * }
    $more = @()
    if ($After) { $more += "--since=$($After.ToString('yyyy-MM-dd HH:mm:ss'))" }
    if ($Before) { $more += "--until=$($Before.ToString('yyyy-MM-dd HH:mm:ss'))" }
    if ($EntryType -and 'Information' -notin $EntryType) { $more += "--priority=$(if ('Warning' -in $EntryType) { 4 } else { 3 })" }
    foreach ($s in $Source) { $more += '-t', $s }
    Events $Newest $more | Where-Object { -not $Message -or $_.Message -like $Message } | Select-Object @{ n = 'Index'; e = { $_.Id } }, @{ n = 'Time'; e = { $_.TimeCreated.ToString('MMM dd HH:mm') } }, @{ n = 'EntryType'; e = { $_.LevelDisplayName } }, @{ n = 'Source'; e = { $_.ProviderName } }, Message
}

# ---------------------------------------------------------------- people, tasks, printers

function Get-LocalUser {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Name)
    foreach ($l in Get-Content /etc/passwd) { $p = $l -split ':'; if ([int]$p[2] -in 1000..60000 -and (Fits $p[0] $Name)) { [pscustomobject]@{ PSTypeName = 'MaxOS.LocalUser'; Name = $p[0]; Enabled = $p[6] -notmatch 'nologin|false'; Description = $p[4].Split(',')[0]; FullName = $p[4].Split(',')[0]; SID = $p[2]; HomeDirectory = $p[5] } } }
}
function Get-LocalGroup {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Name)
    foreach ($l in Get-Content /etc/group) { $p = $l -split ':'; $n = if ($p[0] -eq 'sudo') { 'Administrators' } else { $p[0] }; if ($n -like ($Name ?? '*') -or $p[0] -in $Name) { [pscustomobject]@{ Name = $n; Description = "Group $($p[0]) of MaxOS"; SID = $p[2] } } }
}
function Get-LocalGroupMember {
    [CmdletBinding()] param([Parameter(Position = 0, Mandatory)] [string] $Group)
    $real = if ($Group -eq 'Administrators') { 'sudo' } else { $Group }
    foreach ($l in Get-Content /etc/group) { $p = $l -split ':'; if ($p[0] -eq $real) { $p[3] -split ',' | Where-Object { $_ } | ForEach-Object { [pscustomobject]@{ ObjectClass = 'User'; Name = "$([Environment]::MachineName)\$_"; PrincipalSource = 'Local' } } } }
}
function Get-ScheduledTask {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $TaskName, [string[]] $TaskPath)
    foreach ($scope in '--system', '--user') {
        foreach ($t in Json systemctl $scope list-timers --all --output=json) {
            $n = $t.unit -replace '\.timer$' -replace '^task-'
            if (Fits $n $TaskName) { [pscustomobject]@{ TaskPath = if ($scope -eq '--user') { '\' } else { '\MaxOS\' }; TaskName = $n; State = 'Ready'; NextRunTime = if ($t.next) { [DateTimeOffset]::FromUnixTimeMilliseconds([long]($t.next / 1000)).LocalDateTime }; LastRunTime = if ($t.last) { [DateTimeOffset]::FromUnixTimeMilliseconds([long]($t.last / 1000)).LocalDateTime } } | Add-Member -TypeName MaxOS.ScheduledTask -PassThru }
        }
    }
}
function Start-ScheduledTask { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [string] $TaskName, [Parameter(ValueFromPipelineByPropertyName)] [string] $TaskPath) process { if (Test-Path "$HOME/.config/systemd/user/task-$TaskName.timer") { & systemctl --user start --no-block "task-$TaskName.service" } else { & systemctl start --no-block "$TaskName.service" } } }
function Get-Printer {
    [CmdletBinding()] param([Parameter(Position = 0)] [string[]] $Name)
    $first = (Lines lpstat -d) -replace '^.*: '
    foreach ($l in Lines lpstat -v) { if ($l -match '^device for (.+?): (.*)$' -and (Fits $Matches[1] $Name)) { $n, $uri = $Matches[1], $Matches[2]; [pscustomobject]@{ PSTypeName = 'MaxOS.Printer'; Name = $n; ComputerName = ''; Type = 'Local'; DriverName = 'IPP'; PortName = $uri; Shared = $false; Default = $n -eq $first; PrinterStatus = 'Normal' } } }
}
function Get-PrintJob { [CmdletBinding()] param([Parameter(Position = 0, ValueFromPipelineByPropertyName)] [Alias('Name')] [string] $PrinterName) process { foreach ($l in Lines lpstat -o $PrinterName) { $p = $l -split '\s+', 4; [pscustomobject]@{ Id = $p[0]; UserName = $p[1]; Size = $p[2]; SubmittedTime = $p[3] } } } }
function Out-Printer { [CmdletBinding()] param([Parameter(Position = 0)] [Alias('PrinterName')] [string] $Name, [Parameter(ValueFromPipeline)] $InputObject) end { $to = if ($Name) { '-d', $Name } else { @() }; @($input) | Out-String -Stream | & lp @to } }

# ---------------------------------------------------------------- apps, updates, restore points

function Get-AppxPackage { [CmdletBinding()] param([Parameter(Position = 0)] [string] $Name = '*', [switch] $AllUsers) Json app list --json | Where-Object { $_.name -like $Name -or $_.id -like $Name } | Select-Object @{ n = 'Name'; e = { $_.id } }, @{ n = 'DisplayName'; e = { $_.name } }, @{ n = 'Version'; e = { $_.version } }, @{ n = 'Source'; e = { $_.source } }, @{ n = 'PackageFullName'; e = { $_.id } } }
function Add-AppxPackage { [CmdletBinding()] param([Parameter(Position = 0, Mandatory)] [string] $Path) & app install $Path }
function Remove-AppxPackage { [CmdletBinding()] param([Parameter(Position = 0, Mandatory, ValueFromPipelineByPropertyName)] [Alias('PackageFullName')] [string] $Package) process { & app remove $Package } }
function Get-HotFix {
    [CmdletBinding()] param([Parameter(Position = 0)] [Alias('HFID')] [string[]] $Id)
    $day = $null
    $rows = foreach ($l in & sh -c 'cat /var/log/apt/history.log; zcat -f /var/log/apt/history.log.*.gz 2> /dev/null') {
        if ($l -match '^Start-Date: (\S+)') { $day = [datetime]$Matches[1] }
        elseif ($l -match '^Upgrade: (.*)') { foreach ($m in [regex]::Matches($Matches[1], '([^\s:,]+):\w+ \(([^,]+), ([^)]+)\)')) { [pscustomobject]@{ Source = [Environment]::MachineName; Description = 'Update'; HotFixID = "$($m.Groups[1].Value) $($m.Groups[3].Value)"; InstalledBy = 'MaxOS'; InstalledOn = $day } } }
    }
    $rows | Where-Object { Fits $_.HotFixID $Id } | Sort-Object InstalledOn
}
function Get-ComputerRestorePoint { [CmdletBinding()] param() $i = 0; foreach ($p in Json maxos-restore list --json) { [pscustomobject]@{ CreationTime = $p.time ?? $p.created ?? $p.id; Description = $p.title; SequenceNumber = ++$i; RestorePointType = $p.kind; Id = $p.id } } }
function Checkpoint-Computer { [CmdletBinding()] param([Parameter(Position = 0, Mandatory)] [string] $Description, [string] $RestorePointType) & pkexec /usr/lib/maxos/admin restore-create $Description }
function Restore-Computer {
    [CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')] param([Parameter(Position = 0, Mandatory)] $RestorePoint)
    $point = Get-ComputerRestorePoint | Where-Object { $_.Id -eq $RestorePoint -or "$($_.SequenceNumber)" -eq "$RestorePoint" }
    if (-not $point) { Missing "There is no restore point $RestorePoint. Get-ComputerRestorePoint lists them." 'RestorePointNotFound,MaxOS' $RestorePoint; return }
    if ($PSCmdlet.ShouldProcess("this computer, back to '$($point.Description)' of $($point.CreationTime)", 'Restart and restore')) { & pkexec /usr/lib/maxos/admin restore-to $point.Id }
}

# ---------------------------------------------------------------- rights

function Get-Acl {
    [CmdletBinding()] param([Parameter(Position = 0, ValueFromPipelineByPropertyName)] [Alias('PSPath', 'FullName')] [string[]] $Path = '.')
    process {
        foreach ($p in $Path) {
            foreach ($f in Get-Item $p) {
                $say = { param($bits) (@(if ($bits -match 'r') { 'Read' }; if ($bits -match 'w') { 'Write' }; if ($bits -match '[xst]') { 'Execute' }) -join ', ') }
                $m = $f.UnixMode
                [pscustomobject]@{ PSTypeName = 'MaxOS.Acl'; Path = $f.FullName; Owner = $f.User; Group = $f.Group; Access = @([pscustomobject]@{ IdentityReference = $f.User; FileSystemRights = & $say $m.Substring(1, 3); AccessControlType = 'Allow' }, [pscustomobject]@{ IdentityReference = $f.Group; FileSystemRights = & $say $m.Substring(4, 3); AccessControlType = 'Allow' }, [pscustomobject]@{ IdentityReference = 'Everyone'; FileSystemRights = & $say $m.Substring(7, 3); AccessControlType = 'Allow' })
                    AccessToString = "$($f.User) Allow $(& $say $m.Substring(1, 3))`n$($f.Group) Allow $(& $say $m.Substring(4, 3))`nEveryone Allow $(& $say $m.Substring(7, 3))" }
            }
        }
    }
}

Set-Alias gsv Get-Service
Set-Alias sasv Start-Service
Set-Alias spsv Stop-Service
Set-Alias gcim Get-CimInstance
Set-Alias gwmi Get-WmiObject
Set-Alias gip Get-NetIPConfiguration
Set-Alias tnc Test-NetConnection
Set-Alias gin Get-ComputerInfo
Set-Alias stz Set-TimeZone
Export-ModuleMember -Function *-* -Alias *
