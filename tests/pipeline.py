#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests tools/pipeline.py and tools/publish.py: a small MaxOS is built, published, changed, held
back and promoted, with the real build scripts and an imitation of GitHub (fake_github.py). It
takes less than a minute and needs root, as every build does. tests/update.py tests what
computers make of it."""
import argparse
import contextlib
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.dirname(HERE)
PORT = 8190
bad = []


def check(what, good, detail=""):
    print(("ok   " if good else "FAIL ") + what + (f": {str(detail)[:500]}" if detail and not good else ""), flush=True)
    if not good:
        bad.append(what)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def small_source(folder):
    """The real scripts with the real package maxos-release and two tiny ones"""
    for name in ("build", "tools", "release", "image", "packages/maxos-release", ".github"):
        shutil.copytree(f"{SOURCE}/{name}", f"{folder}/{name}")
    write(folder + "/VERSION", "1.0.0\n")
    for name, source in (("maxos-one", ""), ("maxos-two", "# sources: dxvk\n# shares: shared\n")):
        write(f"{folder}/packages/{name}/package.sh", f'{source}Section=admin\nArchitecture=all\nDepends=""\nDescription="A test\n It only has one file."\n\nbuild() {{ :; }}\ninstall_files() {{ install -Dm644 file "$DEST/usr/share/{name}/file"; }}\n')
        write(f"{folder}/packages/{name}/file", "first\n")
    write(f"{folder}/shared/picture", "a picture\n")
    for name in ("news", "holds", "next"):
        write(f"{folder}/release/{name}.json", "{}\n")
    # The version that comes later has the same content. The real servers are not asked for anything.
    for version in ("3.2.1", "3.2.2"):
        write(f"{folder}/../dxvk-{version}.tar.gz", "not a real archive\n")
    write(f"{folder}/build/sources.list", f"dxvk file://{os.path.dirname(folder)}/dxvk-3.2.1.tar.gz {hashlib.sha256(b'not a real archive' + bytes([10])).hexdigest()}\n")


def main():
    folder = tempfile.mkdtemp(prefix="maxos-pipeline-")
    source, hub, work = folder + "/source", folder + "/hub", folder + "/repo"
    os.makedirs(hub)
    small_source(source)
    env = {**os.environ, "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "GNUPGHOME": folder + "/key"}
    os.makedirs(env["GNUPGHOME"], 0o700)
    subprocess.run(["gpg", "--batch", "--quiet", "--passphrase", "", "--quick-generate-key", "MaxOS tests <tests@maxos.invalid>", "ed25519", "sign", "never"], check=True, env=env)
    secret = subprocess.run(["gpg", "--armor", "--export-secret-keys"], check=True, env=env, capture_output=True, text=True).stdout
    with open(source + "/release/maxos.gpg", "wb") as f:
        f.write(subprocess.run(["gpg", "--export"], check=True, env=env, capture_output=True).stdout)
    here = f"http://127.0.0.1:{PORT}"
    output = folder + "/output"
    os.environ.update(PATH=env["PATH"], GITHUB_REPOSITORY="maker/maxos", GITHUB_API_URL=here, GITHUB_SERVER_URL=here, GITHUB_TOKEN="x", MAXOS_SIGNING_KEY=secret, MAXOS_REPO=work, MAXOS_RELEASE=source + "/release", GITHUB_OUTPUT=output, MAXOS_CACHE=folder + "/cache", GITHUB_STEP_SUMMARY=folder + "/summary")
    server = subprocess.Popen([sys.executable, HERE + "/fake_github.py", hub, str(PORT)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", PORT), 1):
            break
        time.sleep(0.05)
    sys.path.insert(0, source + "/tools")
    import pipeline
    import publish
    import upstream
    newer = []
    upstream.look = lambda days=5: (newer, [{"name": "labwc", "old": "0.20.3", "new": "0.21.0"}], [])

    def bring(changes):
        path = source + "/build/sources.list"
        with open(path, encoding="utf-8") as f:
            text = f.read()
        write(path, re.sub(r"(?m)^(dxvk\s.*)$", lambda m: m[1].replace(changes[0]["old"], changes[0]["new"]), text))
    upstream.write = bring

    def run(*words):
        """One step, and what it tells the next ones"""
        write(output, "")
        sys.argv = ["pipeline.py", *words]
        code = 0
        try:
            pipeline.main()
        except SystemExit as stop:
            code = stop.code
        with open(output, encoding="utf-8") as f:
            return {**dict(line.rstrip("\n").split("=", 1) for line in f), "code": code}

    def build(number):
        os.environ["MAXOS_BUILD"] = number
        shutil.rmtree(work, ignore_errors=True)  # GitHub's machines are always new
        run("reuse")
        before = {os.path.basename(f) for f in glob.glob(work + "/*.deb")}
        subprocess.run(["bash", source + "/build/mkpkg.sh"], check=True, stdout=subprocess.DEVNULL)
        os.environ.pop("MAXOS_BUILD")
        return before

    def offered(channel):
        return {name: entry for (name, _), entry in publish.published(channel)[1].items()}

    def page(path):
        with urllib.request.urlopen(f"{here}/maker/maxos/releases/{path}") as answer:
            return answer.read()

    try:
        # The first version of all
        told = run("look", "--build", "20270101.1")
        check("An empty repository gets the version of the source", told.get("build") == "yes" and told.get("version") == "1.0.0" and told.get("iso") == "yes", told)
        check("A new series of the window manager becomes an issue", [i["title"] for i in publish.ask("GET", "/issues")] == ["labwc 0.21.0 needs the changes of MaxOS"])
        build("20270101.1")
        write(folder + "/MaxOS-1.0.0-amd64.iso", "This is an ISO\n" * 1000)
        write(folder + "/MaxOS-USB-Maker.exe", "a program\n")
        write(folder + "/measured.json", "{}\n")
        write(hub + "/late", "3")
        run("publish", work, "--build", "20270101.1", "--iso", folder + "/MaxOS-1.0.0-amd64.iso", "--extra", folder + "/MaxOS-USB-Maker.exe", folder + "/measured.json")
        first = offered("stable")
        check("It waits until GitHub shows a new release", not os.path.exists(hub + "/late"))
        check("The first version goes to everybody at once", set(first) == {"maxos-release", "maxos-one", "maxos-two"} and first["maxos-one"]["Version"] == "1.0.0+maxos1.20270101.1", first)
        iso = json.loads(page("latest/download/latest.json"))
        check("The USB Maker finds the ISO", page(iso["file"].split("/releases/")[1]) == ("This is an ISO\n" * 1000).encode() and iso["version"] == "1.0.0" and iso["size"] == 15000, iso)
        # Nothing happens when nothing changed
        told = run("look", "--build", "20270102.1")
        check("Without a change nothing is built", told.get("build") == "no", told)
        check("The same issue is not opened twice", len(publish.ask("GET", "/issues")) == 1)
        # The account gets another name
        before = {}
        for name in ("VERSION", "release/distribution.conf", "release/news.json"):
            with open(f"{source}/{name}", encoding="utf-8") as f:
                before[name] = f.read()
        os.environ["GITHUB_REPOSITORY"] = "another-name/maxos"
        told = run("look", "--build", "20270102.2")
        os.environ["GITHUB_REPOSITORY"] = "maker/maxos"
        with open(source + "/release/distribution.conf", encoding="utf-8") as f:
            check("After a new name of the account the next version has the new address", told.get("build") == "yes" and "\nRepository=another-name/maxos\n" in f.read(), told)
        for name, text in before.items():
            write(f"{source}/{name}", text)
        # One package changes
        write(source + "/packages/maxos-one/file", "second\n")
        write(source + "/release/news.json", json.dumps({"since": "1.0.0", "notes": ["What 1.0.1 brings"]}))
        told = run("look", "--build", "20270103.1")
        check("A change makes the next version", told.get("build") == "yes" and told.get("version") == "1.0.1" and told.get("iso") == "no", told)
        taken = build("20270103.1")
        check("What did not change is taken from the last release", taken == {"maxos-two_1.0.0+maxos1.20270101.1_all.deb"}, taken)
        write(hub + "/break", "")
        done = run("publish", work, "--build", "20270103.1", "--extra", folder + "/MaxOS-USB-Maker.exe")
        check("An upload that breaks off is repeated", not done["code"] and not os.path.exists(hub + "/break") and page("download/testing/MaxOS-USB-Maker.exe") == b"a program\n", done)
        stable, testing = offered("stable"), offered("testing")
        check("The testing channel has it, and everybody else keeps the old one", testing["maxos-one"]["Version"].endswith("20270103.1") and stable["maxos-one"]["Version"].endswith("20270101.1"))
        check("Unchanged packages are not published again", testing["maxos-two"] == first["maxos-two"])
        told = run("look", "--build", "20270104.1")
        check("What is only in the testing channel is not built again", told.get("build") == "no", told)
        shutil.copytree(source, folder + "/another/place")
        marks = [subprocess.run(["bash", f"{place}/build/mkpkg.sh", "--hashes"], env={**os.environ, "MAXOS_BUILD": "1"}, capture_output=True, text=True, check=True).stdout for place in (source, folder + "/another/place")]
        check("The same source in another folder counts as the same", marks[0] == marks[1] and "maxos-two " in marks[0], marks)
        # Others have something newer while this version is on its way
        before = {}
        for name in ("VERSION", "build/sources.list", "release/news.json", "release/holds.json"):
            with open(f"{source}/{name}", encoding="utf-8") as f:
                before[name] = f.read()
        newer.append({"name": "dxvk", "old": "3.2.1", "new": "3.2.2"})
        told = run("look", "--build", "20270104.2")
        check("Newer parts from others don't start its three days anew", told.get("build") == "no", told)
        told = run("look", "--build", "20270104.3", "--patience", "0")
        check("When it does not get to everybody, they are taken", told.get("build") == "yes" and told.get("version") == "1.0.1", told)
        newer.clear()
        for name, text in before.items():
            write(f"{source}/{name}", text)
        # GitHub's clock starts the daily test several times a day
        event, real = os.environ.get("GITHUB_EVENT_NAME"), publish.waiting
        os.environ["GITHUB_EVENT_NAME"] = "schedule"
        said = [run("due").get("due")]
        for hours, age in ((6, 0.5), (21, 0.5), (6, 3.1), (6, None)):
            write(hub + "/tested", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - hours * 3600)))
            publish.waiting = lambda age=age: age
            said.append(run("due").get("due"))
        publish.waiting = real
        os.environ.pop("GITHUB_EVENT_NAME")
        if event:
            os.environ["GITHUB_EVENT_NAME"] = event
        check("The daily test runs once a day, and again when a version had its three days", said == ["yes", "no", "yes", "yes", "no"], said)
        run("promote")
        check("It stays there for three days", offered("stable") == stable)
        run("promote", "--days", "0")
        check("Then it goes to everybody", offered("stable") == testing)
        check("The page of the version still has the ISO's address and the USB Maker", json.loads(page("latest/download/latest.json")) == iso and page("latest/download/MaxOS-USB-Maker.exe") == b"a program\n" and page("latest/download/measured.json") == b"{}\n")
        # Something newer from others
        newer.append({"name": "dxvk", "old": "3.2.1", "new": "3.2.2"})
        write(source + "/release/news.json", json.dumps({"since": "1.0.0", "notes": ["What 1.0.1 brings", "What a person added"]}))
        told = run("look", "--build", "20270110.1")
        newer.clear()
        with open(source + "/release/news.json", encoding="utf-8") as f:
            news = json.load(f)
        check("A newer DXVK makes the next version, and people can read it", told.get("version") == "1.0.2" and news["notes"] == ["What a person added", "Games with DirectX 8 to 11 run with DXVK 3.2.2"], (told, news))
        # Better or worse?
        result = {"machine": "A", "profiles": {n: {"memory": {"used": m}, "start": "Startup finished in 1.9s (kernel) + 2.3s (userspace) = 4.200s", "disk used": 2300, "processes": 30} for n, m in (("lite", 330), ("full", 420))}}
        write(folder + "/old.json", json.dumps(result))
        better = json.loads(json.dumps(result))
        better["profiles"]["full"]["memory"]["used"] = 409
        write(folder + "/new.json", json.dumps(better))
        code = run("compare", folder + "/old.json", folder + "/new.json")["code"]
        with open(source + "/release/news.json", encoding="utf-8") as f:
            news = json.load(f)
        check("What got better is written down", not code and news["performance"] == [{"what": "Memory at rest", "before": "420 MB", "after": "409 MB"}], news)
        better["profiles"]["full"].update(memory={"used": 470}, start="Startup finished in 1.9s (kernel) + 1min 32.3s (userspace) = 1min 34.200s")
        write(folder + "/new.json", json.dumps(better))
        check("A clear step back is refused", run("compare", folder + "/old.json", folder + "/new.json")["code"] == 1)
        better["profiles"]["full"].update(memory={"used": 421}, start="Startup finished in 1.9s (kernel) + 4.3s (userspace) = 6.300s")
        better["machine"] = "B"
        write(folder + "/new.json", json.dumps(better))
        check("A slower test machine is no step back", run("compare", folder + "/old.json", folder + "/new.json")["code"] == 0)
        better["machine"] = "A"
        write(folder + "/new.json", json.dumps(better))
        check("The same machine starting 2 s later is one", run("compare", folder + "/old.json", folder + "/new.json")["code"] == 1)
        build("20270110.1")
        run("publish", work, "--build", "20270110.1")
        # Debian offers something broken
        write(folder + "/hold.json", json.dumps({"skip": {"src:linux": {"from": "7.4.1-1", "until": "2027-01-20"}}}))
        run("hold", folder + "/hold.json", "--build", "20270111.1")
        now = {c: offered(c) for c in ("stable", "testing")}
        rules = {c: json.loads(e["maxos-release"]["MaxOS-News"])["hold"] for c, e in now.items()}
        check("Everybody is told to skip it, in both channels", all(list(r) == ["src:linux"] and r["src:linux"]["from"] == "7.4.1-1" for r in rules.values()), rules)
        check("Only the package with that rule is new", now["stable"]["maxos-one"] == testing["maxos-one"] and now["stable"]["maxos-release"]["Version"] == "1.0.1+maxos1.20270111.1" and now["testing"]["maxos-release"]["Version"] == "1.0.2+maxos1.20270111.1", {c: e["maxos-release"]["Version"] for c, e in now.items()})
        write(folder + "/release.deb", "")
        with open(folder + "/release.deb", "wb") as f:
            f.write(page(now["stable"]["maxos-release"]["Filename"]))
        inside = subprocess.run(["sh", "-c", f"dpkg-deb --fsys-tarfile {folder}/release.deb | tar -xO ./usr/lib/os-release; dpkg-deb -c {folder}/release.deb"], capture_output=True, text=True, check=True).stdout
        check("That package is complete", 'BUILD_ID="20270111.1"' in inside and "maxos.gpg" in inside and "root/root" in inside, inside)
        size = len(glob.glob(hub + "/assets/*")) if os.path.isdir(hub + "/assets") else 0
        run("hold", folder + "/hold.json", "--build", "20270112.1")
        check("The same rule is not published twice", offered("stable") == now["stable"] and (not size or size == len(glob.glob(hub + "/assets/*"))))
        told = run("look", "--build", "20270113.1")
        check("After that nothing is built either", told.get("build") == "no", told)
        # Somebody else can't publish
        other = {**env, "GNUPGHOME": folder + "/other"}
        os.makedirs(other["GNUPGHOME"], 0o700)
        subprocess.run(["gpg", "--batch", "--quiet", "--passphrase", "", "--quick-generate-key", "Somebody <x@maxos.invalid>", "ed25519", "sign", "never"], check=True, env=other)
        os.environ["MAXOS_SIGNING_KEY"] = subprocess.run(["gpg", "--armor", "--export-secret-keys"], check=True, env=other, capture_output=True, text=True).stdout
        write(source + "/packages/maxos-one/file", "third\n")
        run("look", "--build", "20270114.1")
        build("20270114.1")
        code = run("publish", work, "--build", "20270114.1")["code"]
        # Each step runs in a container, and sudo may clear the environment
        stand_in = folder + "/bin"
        os.makedirs(stand_in)
        for name, text in (("sudo", 'exec env -i PATH="$PATH" "$@"'), ("docker", 'printf "%s\\n" "$@"; env')):
            write(f"{stand_in}/{name}", f"#!/bin/sh\n{text}\n")
            os.chmod(f"{stand_in}/{name}", 0o755)
        with open(source + "/tools/ci.sh", encoding="utf-8") as f:
            text = f.read()
        write(source + "/tools/ci-test.sh", text.replace("export PATH=", f"export PATH={stand_in}:", 1))
        words = subprocess.run(["bash", source + "/tools/ci-test.sh", "outside", "measure"], capture_output=True, text=True, check=False,
                               env={**os.environ, "MAXOS_BUILD": "20270120.1", "MAXOS_SLOW": "3", "MAXOS_DISK": folder}).stdout.splitlines()
        check("A step in its container knows what the workflow said, but no secrets", {"MAXOS_BUILD=20270120.1", "MAXOS_SLOW=3", "GITHUB_REPOSITORY=maker/maxos", "measure"} <= set(words)
              and not any("TOKEN" in w or "SIGNING" in w for w in words), words)
        check("Another key is refused, and nothing changes", "does not belong" in str(code) and offered("testing") == now["testing"], code)
        run("alive")
    finally:
        server.kill()
        for home in ("key", "other"):
            subprocess.run(["gpgconf", "--kill", "all"], env={**env, "GNUPGHOME": f"{folder}/{home}"}, check=False)
        shutil.rmtree(folder, ignore_errors=True)
    print(f"\n{'FAILED: ' + '; '.join(bad) if bad else 'All passed'}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    main()
