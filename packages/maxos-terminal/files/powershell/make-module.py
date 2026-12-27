#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the two files that belong to MaxOS.psm1: the list of its commands, by which PowerShell
finds them without loading it, and the tables that they are shown in.   make-module.py SOURCE TARGET VERSION"""
import re
import sys

TABLES = {  # type: property, width (0 = the rest, negative = to the right), title or an expression for sizes
    "Service": [("Status", 8), ("Name", 32), ("DisplayName", 0)],
    "NetAdapter": [("Name", 18), ("InterfaceDescription", 44), ("ifIndex", -7), ("Status", 12), ("MacAddress", 18), ("LinkSpeed", -10)],
    "NetRoute": [("ifIndex", 7), ("DestinationPrefix", 44), ("NextHop", 40), ("RouteMetric", -11), ("InterfaceAlias", 0)],
    "NetTCPConnection": [("LocalAddress", 34), ("LocalPort", 9), ("RemoteAddress", 34), ("RemotePort", 10), ("State", 11), ("OwningProcess", 0)],
    "DnsRecord": [("Name", 40), ("Type", 6), ("TTL", 6), ("Section", 10), ("Data", 0, "$_.IPAddress ?? $_.NameExchange ?? $_.NameHost ?? ($_.Strings -join ' ')")],
    "Disk": [("Number", -6), ("FriendlyName", 32), ("SerialNumber", 22), ("HealthStatus", 12), ("OperationalStatus", 17), ("Total Size", -10, "#Size"), ("PartitionStyle", 14)],
    "PhysicalDisk": [("DeviceId", -8), ("FriendlyName", 32), ("SerialNumber", 22), ("MediaType", 9), ("OperationalStatus", 17), ("HealthStatus", 12), ("Size", -10, "#Size")],
    "Partition": [("DiskNumber", -10), ("PartitionNumber", -15), ("Path", 18), ("MountPoint", 22), ("Size", -10, "#Size"), ("Type", 0)],
    "Volume": [("DriveLetter", 11), ("FriendlyName", 20, "$_.FileSystemLabel"), ("FileSystemType", 14, "$_.FileSystem"), ("DriveType", 9), ("HealthStatus", 12), ("SizeRemaining", -13, "#SizeRemaining"), ("Size", -10, "#Size")],
    "Event": [("TimeCreated", 22), ("Id", -8), ("LevelDisplayName", 16), ("Message", 0)],
    "LocalUser": [("Name", 20), ("Enabled", 7), ("Description", 0)],
    "ScheduledTask": [("TaskPath", 12), ("TaskName", 40), ("State", 8), ("NextRunTime", 0)],
    "Printer": [("Name", 34), ("Type", 8), ("DriverName", 12), ("PortName", 34), ("PrinterStatus", 14), ("Default", 0)],
    "PnpDevice": [("Status", 8), ("Class", 26), ("FriendlyName", 0)],
    "CounterSet": [("Timestamp", 24), ("CounterSamples", 0, "($_.CounterSamples | ForEach-Object { \"$($_.Path) : $([math]::Round($_.CookedValue, 3))\" }) -join \"`n\"")],
    "Acl": [("Path", 40), ("Owner", 14), ("Access", 0, "$_.AccessToString")],
    "NetIPAddress": None,
}
SIZE = "$n = $_.{0}; if ($null -eq $n) {{ '' }} elseif ($n -ge 1TB) {{ '{{0:0.##}} TB' -f ($n / 1TB) }} elseif ($n -ge 1GB) {{ '{{0:0.##}} GB' -f ($n / 1GB) }} else {{ '{{0:0.##}} MB' -f ($n / 1MB) }}"


def safe(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


source, target, version = sys.argv[1:4]
with open(source + "/MaxOS.psm1", encoding="utf-8") as f:
    code = f.read()
functions = re.findall(r"(?m)^function (\w+-\w+)", code)
functions = [n for n in functions if n != "Convert-Row"]
aliases = re.findall(r"(?m)^Set-Alias (\w+)", code)
views = []
for name, columns in TABLES.items():
    if not columns:
        continue
    heads, items = [], []
    for column in columns:
        title, width = column[0], column[1]
        script = column[2] if len(column) > 2 else ""
        heads.append("<TableColumnHeader><Label>" + title + "</Label>" + (f"<Width>{abs(width)}</Width>" if width else "") + ("<Alignment>Right</Alignment>" if width < 0 else "") + "</TableColumnHeader>")
        items.append("<TableColumnItem><ScriptBlock>" + safe(SIZE.format(script[1:]) if script[0] == "#" else script) + "</ScriptBlock></TableColumnItem>" if script else f"<TableColumnItem><PropertyName>{title}</PropertyName></TableColumnItem>")
    views.append(f"<View><Name>{name}</Name><ViewSelectedBy><TypeName>MaxOS.{name}</TypeName></ViewSelectedBy><TableControl><TableHeaders>{''.join(heads)}</TableHeaders><TableRowEntries><TableRowEntry>{"<Wrap/>" if name in ("CounterSet", "Acl") else ""}<TableColumnItems>{''.join(items)}</TableColumnItems></TableRowEntry></TableRowEntries></TableControl></View>")
with open(target + "/MaxOS.format.ps1xml", "w", encoding="utf-8", newline="\n") as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n<Configuration><ViewDefinitions>\n' + "\n".join(views) + "\n</ViewDefinitions></Configuration>\n")
with open(target + "/MaxOS.psm1", "w", encoding="utf-8", newline="\n") as f:
    f.write(code)
quoted = ", ".join(f"'{n}'" for n in functions)
with open(target + "/MaxOS.psd1", "w", encoding="utf-8", newline="\n") as f:
    f.write(f"""@{{
RootModule = 'MaxOS.psm1'
ModuleVersion = '{version}'
GUID = '6d61786f-7300-4d58-8f53-706f77657273'
Author = 'MaxOS'
Description = 'Commands that PowerShell only has on Windows, for MaxOS'
PowerShellVersion = '7.4'
FormatsToProcess = 'MaxOS.format.ps1xml'
FunctionsToExport = {quoted}
AliasesToExport = {", ".join(f"'{n}'" for n in aliases)}
CmdletsToExport = @()
VariablesToExport = @()
}}
""")
print(len(functions), "commands")
