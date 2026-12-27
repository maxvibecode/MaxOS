#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A pretend second computer in the same network, inside the test machine: other_pc.py plug | look PASSWORD

"plug" makes the network (this computer is 10.79.0.1, the other one 10.79.0.2). "look" tells what the other one
finds: open ports, the name that Windows would show, folders, and what it may do with them."""
import json
import re
import socket
import subprocess
import sys
import urllib.request

ME, SPACE = "10.79.0.1", ["ip", "netns", "exec", "other"]
HEAD = '<?xml version="1.0" encoding="utf-8"?><soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:wsa="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:wsd="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:wsdp="http://schemas.xmlsoap.org/ws/2006/02/devprof"><soap:Header><wsa:To>{}</wsa:To><wsa:Action>http://schemas.xmlsoap.org/ws/{}</wsa:Action><wsa:MessageID>urn:uuid:00000000-0000-4000-8000-00000000000{}</wsa:MessageID></soap:Header><soap:Body>{}</soap:Body></soap:Envelope>'


def do(*command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", check=False)
    return result.stdout


def windows_name():
    """Windows asks everybody in the network who is there, and then fetches the name from each address"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("10.79.0.2"))
    s.bind(("10.79.0.2", 0))
    s.sendto(HEAD.format("urn:schemas-xmlsoap-org:ws:2005:04:discovery", "2005/04/discovery/Probe", 1, "<wsd:Probe><wsd:Types>wsdp:Device</wsd:Types></wsd:Probe>").encode(), ("239.255.255.250", 3702))
    try:
        address = re.search(rb"XAddrs>\s*(http://[^\s<]+)", s.recvfrom(9000)[0])[1].decode()
        body = HEAD.format("urn:uuid:" + address.rpartition("/")[2], "2004/09/transfer/Get", 2, "").encode()
        with urllib.request.urlopen(urllib.request.Request(address, body, {"Content-Type": "application/soap+xml"}), timeout=4) as answer:
            return re.search(rb"Computer>([^</]+)", answer.read())[1].decode()
    except (OSError, TypeError):
        return ""


def inside(password):
    """Runs as the other computer"""
    ports = []
    for port in (22, 139, 445, 3389, 5357, 5900, 631):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex((ME, port)) == 0:
                ports.append(port)
    found = {"ports": ports, "name": windows_name()}
    if 445 in ports:
        def smb(share, word, commands):
            return do("smbclient", f"//{ME}/{share}", "-U", f"alex%{word}", "-c", commands)
        found["folders"] = re.findall(r"(?m)^\s+(\S.*?)\s+Disk", do("smbclient", "-L", f"//{ME}", "-U", f"alex%{password}"))
        smb("Papers", password, "get letter.txt /tmp/other-letter.txt; put /etc/hostname from-other.txt")
        with open("/tmp/other-letter.txt", encoding="utf-8") as f:
            found["letter"] = f.read().strip()
        found["read only"] = "ACCESS_DENIED" in smb("Trips", password, "put /etc/hostname no.txt")
        found["wrong password"] = "LOGON_FAILURE" in smb("Papers", "nope", "ls")
        found["nobody"] = "NT_STATUS" in do("smbclient", f"//{ME}/Papers", "-N", "-c", "ls")
        found["encrypted"] = "letter.txt" in do("smbclient", "--client-protection=encrypt", f"//{ME}/Papers", "-U", f"alex%{password}", "-c", "ls")
    if 22 in ports:
        with open("/tmp/other-answer", "w", encoding="utf-8") as f:
            f.write(f"#!/bin/sh\necho '{password}'\n")
        do("chmod", "700", "/tmp/other-answer")
        way = ["env", "SSH_ASKPASS=/tmp/other-answer", "SSH_ASKPASS_REQUIRE=force", "ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "NumberOfPasswordPrompts=1"]
        found["ssh"] = do(*way, f"alex@{ME}", "whoami").strip().splitlines()[-1:]
        found["root"] = "denied" in do(*way, f"root@{ME}", "whoami")
    print(json.dumps(found))


if sys.argv[1] == "plug":
    for line in ("ip netns add other", "ip link add here type veth peer name there", "ip link set there netns other", "ip addr add 10.79.0.1/24 dev here", "ip link set here up",
                 "ip -n other addr add 10.79.0.2/24 dev there", "ip -n other link set there up", "ip -n other link set lo up"):
        subprocess.run(line.split(), check=True)
elif sys.argv[1] == "look":
    print(do(*SPACE, sys.executable, __file__, "inside", sys.argv[2]).strip())
else:
    inside(sys.argv[2])
