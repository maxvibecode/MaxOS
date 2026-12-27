# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests update-switch with real Btrfs file systems in image files. Runs as root on Linux.

    switch.py [update-switch]
"""
import json
import os
import subprocess
import sys
import tempfile

SWITCH = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "../files/update-switch"))
bad = 0


def sh(script, cwd):
    done = subprocess.run(["bash", "-ec", script], cwd=cwd, capture_output=True, text=True)
    assert done.returncode == 0, f"{script}\n{done.stdout}{done.stderr}"
    return done.stdout


def check(what, is_, should):
    global bad
    if is_ != should:
        bad += 1
        print(f"FAIL  {what}\n   is     {is_!r}\n   should {should!r}")
    else:
        print(f"ok    {what}")


def switch(top, *words):
    done = subprocess.run([sys.executable, SWITCH, *words], env={**os.environ, "MAXOS_TOP": top}, capture_output=True, text=True)
    return done.returncode, done.stdout


SYSTEM = r"""
btrfs -q subvolume create @; mkdir -p @points @updates
mkdir -p @/etc/net @/etc/keep @/usr/bin @/usr/local/bin @/var/lib/dpkg @/var/lib/app/data @/opt/tool/sub @/var/lib/maxos/update @/var/lib/docker @/root
printf 'root:x:0:0:root:/root:/bin/bash\ndaemon:x:1:1::/:/bin/sh\nalex:x:1000:1000:Alex:/home/alex:/bin/bash\n' > @/etc/passwd
printf 'root:*:1::::::\nalex:OLD:1::::::\n' > @/etc/shadow; chmod 640 @/etc/shadow; chgrp 42 @/etc/shadow
printf 'root:x:0:\nsudo:x:27:alex\naudio:x:29:alex\nalex:x:1000:\n' > @/etc/group
echo 'wifi=home' > @/etc/net/home; echo old > @/etc/app.conf; echo same > @/etc/keep/same; echo gone > @/etc/keep/gone; ln -s app.conf @/etc/link
echo v1 > @/usr/bin/program; echo v1 > @/usr/bin/other; echo 'status 1' > @/var/lib/dpkg/status; echo 1 > @/var/lib/app/data/count; echo t > @/opt/tool/sub/t; echo cache1 > @/etc/ld.so.cache
btrfs -q subvolume create @/var/lib/docker/volume; echo precious > @/var/lib/docker/volume/file
btrfs -q subvolume snapshot -r @ @points/base
btrfs -q subvolume snapshot @points/base @next
"""
UPDATE = r"""
echo '{"id": "u1", "point": "base"}' > @next/var/lib/maxos/update/this
echo v2 > @next/usr/bin/program; echo v1 > @next/usr/bin/new; echo 'status 2' > @next/var/lib/dpkg/status; echo cache2 > @next/etc/ld.so.cache
echo 'newd:x:990:990::/:/usr/sbin/nologin' >> @next/etc/passwd; echo 'newd:!:2::::::' >> @next/etc/shadow; echo 'newd:x:990:' >> @next/etc/group; sed -i 's/^audio:.*/audio:x:29:alex,newd/' @next/etc/group
echo shipped2 > @next/etc/app.conf; mkdir @next/etc/newd; echo x > @next/etc/newd/conf; rm @next/etc/keep/same
"""
PEOPLE = r"""
echo 'wifi=cafe' > @/etc/net/cafe; chmod 600 @/etc/net/cafe; echo 'wifi=home2' > @/etc/net/home
sed -i 's/OLD/NEW/' @/etc/shadow; echo 'kim:x:1001:1001:Kim:/home/kim:/bin/bash' >> @/etc/passwd; echo 'kim:K:3::::::' >> @/etc/shadow; echo 'kim:x:1001:' >> @/etc/group; sed -i 's/^audio:.*/audio:x:29:alex,kim/; s/^sudo:.*/sudo:x:27:alex,kim/' @/etc/group
echo mine > @/etc/app.conf; rm @/etc/keep/gone; echo 2 > @/var/lib/app/data/count; ln -sfn keep/same @/etc/link; mv @/opt/tool @/opt/renamed; mkdir -p @/srv/www/deep; echo hi > "@/srv/www/deep/a file.txt"; : > @/etc/empty
echo mytool > @/usr/local/bin/mytool; chmod 755 @/usr/local/bin/mytool; python3 -c 'import os; os.setxattr("@/usr/local/bin/mytool", "user.note", b"hello")'; echo hacked > @/usr/bin/program; echo own > @/usr/bin/own; echo cacheX > @/etc/ld.so.cache; mkfifo @/var/lib/app/pipe
echo later > @/var/lib/docker/volume/later
"""


def scenario(name, people=PEOPLE, before=""):
    print(f"--- {name}")
    folder = tempfile.mkdtemp(prefix="switch-", dir="/var/tmp")
    sh("truncate -s 300M disk && mkfs.btrfs -q disk && mkdir top && mount -o loop disk top", folder)
    top = folder + "/top"
    sh(SYSTEM + UPDATE + people + before, top)
    return folder, top


def end(folder):
    sh("umount top && rm disk && rmdir top && cd .. && rmdir " + folder, folder)


def text(top, path):
    try:
        with open(f"{top}/{path}", encoding="utf-8") as f:
            return f.read()
    except OSError as error:
        return type(error).__name__


folder, top = scenario("an update after somebody changed many things")
code, said = switch(top, "put", "u1")
check("it works", code, 0)
check("new program", text(top, "@/usr/bin/program"), "v2\n")
check("added program", text(top, "@/usr/bin/new"), "v1\n")
check("a program of one's own stays", text(top, "@/usr/bin/own"), "own\n")
check("new Wi-Fi", text(top, "@/etc/net/cafe"), "wifi=cafe\n")
check("changed Wi-Fi", text(top, "@/etc/net/home"), "wifi=home2\n")
check("its rights", oct(os.stat(f"{top}/@/etc/net/cafe").st_mode & 0o777), "0o600")
check("own version of a setting wins", text(top, "@/etc/app.conf"), "mine\n")
check("accounts", text(top, "@/etc/passwd").split(), "root:x:0:0:root:/root:/bin/bash daemon:x:1:1::/:/bin/sh alex:x:1000:1000:Alex:/home/alex:/bin/bash kim:x:1001:1001:Kim:/home/kim:/bin/bash newd:x:990:990::/:/usr/sbin/nologin".split())
check("new password", text(top, "@/etc/shadow").split(), "root:*:1:::::: alex:NEW:1:::::: kim:K:3:::::: newd:!:2::::::".split())
check("rights of the passwords", (oct(os.stat(f"{top}/@/etc/shadow").st_mode & 0o777), os.stat(f"{top}/@/etc/shadow").st_gid), ("0o640", 42))
check("groups", text(top, "@/etc/group").split(), "root:x:0: sudo:x:27:alex,kim audio:x:29:alex,kim,newd alex:x:1000: kim:x:1001: newd:x:990:".split())
check("deleted file stays deleted", os.path.exists(f"{top}/@/etc/keep/gone"), False)
check("the update's deletion counts too", os.path.exists(f"{top}/@/etc/keep/same"), False)
check("state of a service", text(top, "@/var/lib/app/data/count"), "2\n")
check("link", os.readlink(f"{top}/@/etc/link"), "keep/same")
check("renamed folder", (text(top, "@/opt/renamed/sub/t"), os.path.exists(f"{top}/@/opt/tool")), ("t\n", False))
check("new folder", text(top, "@/srv/www/deep/a file.txt"), "hi\n")
check("empty file", text(top, "@/etc/empty"), "")
check("tool with a note", (text(top, "@/usr/local/bin/mytool"), oct(os.stat(f"{top}/@/usr/local/bin/mytool").st_mode & 0o777), os.getxattr(f"{top}/@/usr/local/bin/mytool", "user.note")), ("mytool\n", "0o755", b"hello"))
check("generated file from the update", text(top, "@/etc/ld.so.cache"), "cache2\n")
check("list of packages from the update", text(top, "@/var/lib/dpkg/status"), "status 2\n")
check("Docker's data moved along", (text(top, "@/var/lib/docker/volume/file"), text(top, "@/var/lib/docker/volume/later")), ("precious\n", "later\n"))
check("the old system is the restore point", (text(top, "@points/base/usr/bin/program"), text(top, "@points/base/etc/net/cafe")), ("hacked\n", "wifi=cafe\n"))
check("nothing is left over", sorted(os.listdir(top)), ["@", "@points", "@updates"])
check("a second time is refused", switch(top, "put", "u1")[0], 1)
sh("echo during-trial > @/etc/net/trial", top)
check("undo works", switch(top, "undo", "base", "u1")[0], 0)
check("old system is back", (text(top, "@/usr/bin/program"), text(top, "@/etc/net/cafe"), text(top, "@/var/lib/dpkg/status")), ("hacked\n", "wifi=cafe\n", "status 1\n"))
check("Docker's data is back as well", text(top, "@/var/lib/docker/volume/file"), "precious\n")
check("the failed one is kept aside", sorted(os.listdir(top)), ["@", "@failed", "@points", "@updates"])
check("undo again does nothing", (switch(top, "undo", "base", "u1")[0], text(top, "@/var/lib/dpkg/status")), (0, "status 1\n"))
end(folder)

folder, top = scenario("nobody changed anything", people="")
check("it works", switch(top, "put", "u1")[0], 0)
check("the update's settings", text(top, "@/etc/app.conf"), "shipped2\n")
end(folder)

folder, top = scenario("somebody installed a program meanwhile", before="echo 'status 1b' > @/var/lib/dpkg/status")
check("it is refused", switch(top, "put", "u1")[0], 3)
check("the running system is untouched", (text(top, "@/usr/bin/program"), json.loads(text(top, "@next/var/lib/maxos/update/this"))["id"]), ("hacked\n", "u1"))
end(folder)

folder, top = scenario("an account number is taken twice", before="echo 'mine:x:990:990::/:/bin/sh' >> @/etc/passwd")
check("it is refused", switch(top, "put", "u1")[0], 1)
check("the running system is untouched", text(top, "@/usr/bin/program"), "hacked\n")
end(folder)

folder, top = scenario("the power goes off right after the exchange")
sh("mv @ @x && mv @next @ && mv @x @next", top)
check("undo finds the old system", (switch(top, "undo", "base", "u1")[0], text(top, "@/etc/net/cafe"), text(top, "@/var/lib/dpkg/status")), (0, "wifi=cafe\n", "status 1\n"))
end(folder)

folder, top = scenario("undo before anything was exchanged")
check("nothing happens", (switch(top, "undo", "base", "u1")[0], text(top, "@/var/lib/dpkg/status")), (0, "status 1\n"))
end(folder)

print(f"{bad} failed" if bad else "All good")
sys.exit(1 if bad else 0)
