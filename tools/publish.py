#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Publishes MaxOS packages as a signed apt repository in the releases of a GitHub repository.

    publish.py PACKAGES --channel testing|stable [--build NUMBER] [--iso FILE] [--extra FILE...] [--dry-run]
    publish.py --promote [--days N]      what has been in the testing channel for N days becomes stable

Every computer with MaxOS reads  releases/latest/download/InRelease  (stable) or
releases/download/testing/InRelease (testing). The list names each package in the release in
which it changed last, so an update only downloads what is really new. A stable release starts
as a draft and becomes "latest" in one step; nobody ever sees half of one. The files for people,
the USB Maker and latest.json with the address of the newest ISO, are in every stable release.

Environment, as GitHub Actions sets it: GITHUB_REPOSITORY, GITHUB_TOKEN, GITHUB_API_URL, and
MAXOS_SIGNING_KEY with the private key (ASCII). MAXOS_COMMIT is the commit the packages were
built from; the tag of the release points to it. It needs python3, dpkg-deb and gpg."""
import argparse
import email.utils
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")
WEB = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "")
LISTS = ("Packages", "Packages.xz", "InRelease")
KEYRING = os.path.abspath(os.path.join(os.environ.get("MAXOS_RELEASE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "../release"), "maxos.gpg"))


def say(text):
    print(text, file=sys.stderr, flush=True)


def ask(method, address, body=None, kind="application/json", tries=5):
    """One request to GitHub. What fails for a moment is tried again."""
    size = None
    for attempt in range(tries):
        data = body
        if hasattr(body, "seek"):
            body.seek(0)
            size = os.fstat(body.fileno()).st_size
        elif isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
        request = urllib.request.Request(address if "://" in address else f"{API}/repos/{REPOSITORY}{address}", data=data, method=method)
        request.add_header("Authorization", "Bearer " + os.environ.get("GITHUB_TOKEN", ""))
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("User-Agent", "maxos-publish")
        if data is not None:
            request.add_header("Content-Type", kind)
        if size is not None:
            request.add_header("Content-Length", str(size))
        try:
            with urllib.request.urlopen(request, timeout=60 if size is None else 900) as answer:
                text = answer.read()
                return json.loads(text) if text else {}
        except urllib.error.HTTPError as error:
            if error.code == 404 and method in ("GET", "DELETE"):
                return None
            said = error.read().decode(errors="replace")[:400]
            if error.code < 500 and error.code not in (408, 429) or attempt == tries - 1:
                raise SystemExit(f"GitHub refused {method} {address}: {error.code} {said}") from error
        except OSError as error:
            if attempt == tries - 1:
                raise SystemExit(f"GitHub can't be reached: {error}") from error
        time.sleep(3 * 2 ** attempt)
    return None


def load(path):
    """A published file, or nothing. Computers get it from the same place."""
    try:
        request = urllib.request.Request(f"{WEB}/{REPOSITORY}/releases/{path}", headers={"User-Agent": "maxos-publish"})
        with urllib.request.urlopen(request, timeout=120) as answer:
            return answer.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


# ---------------------------------------------------------------- The list of packages

def paragraphs(text):
    found = []
    for block in re.split(r"\n\s*\n", text.strip()):
        fields = {}
        for line in block.splitlines():
            if line[:1] in " \t" and fields:
                fields[name] += "\n" + line
            elif ":" in line:
                name, _, value = line.partition(":")
                fields[name] = value.strip()
        if fields:
            found.append(fields)
    return found


def published(channel):
    """What the channel offers now. It has to carry our own signature, or somebody else wrote it."""
    folder = "latest/download" if channel == "stable" else "download/testing"
    signed = load(folder + "/InRelease")
    if not signed:
        return {}, {}
    with tempfile.NamedTemporaryFile() as f:
        f.write(signed)
        f.flush()
        said = subprocess.run(["gpgv", "--keyring", KEYRING, "--output", "-", f.name], capture_output=True, check=False)
    if said.returncode:
        raise SystemExit(f"The published {channel} channel is not signed with the key of MaxOS: {said.stderr.decode()[-300:]}")
    release = paragraphs(said.stdout.decode())[0]
    data = lzma.decompress(load(folder + "/Packages.xz"))
    if hashlib.sha256(data).hexdigest() not in release["SHA256"]:
        raise SystemExit(f"The list of the {channel} channel does not match its signature.")
    return release, {(p["Package"], major(p["Version"])): p for p in paragraphs(data.decode())}


def major(version):
    """Packages end in +maxosMAJOR.BUILD. While two major versions are supported, one list holds both."""
    found = re.search(r"\+maxos(\d+)\.", version)
    return int(found[1]) if found else 1


def asset_name(name):
    """GitHub changes unusual characters in file names, so there are none"""
    return re.sub(r"[^A-Za-z0-9_.-]", ".", name.replace("~", "-"))


def digest(path):
    sha256, md5, size = hashlib.sha256(), hashlib.md5(usedforsecurity=False), 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            sha256.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return size, md5.hexdigest(), sha256.hexdigest()


def newer(a, b):
    return subprocess.run(["dpkg", "--compare-versions", a, "gt", b], check=False).returncode == 0


def collect(folder, tag, old):
    """The new list: unchanged packages stay in the release where they are"""
    entries, uploads = [], []
    for file in sorted(os.listdir(folder)):
        if not file.endswith(".deb"):
            continue
        path = os.path.join(folder, file)
        fields = paragraphs(subprocess.run(["dpkg-deb", "-f", path], capture_output=True, text=True, check=True).stdout)[0]
        before = old.get((fields["Package"], major(fields["Version"])))
        if before and before.get("MaxOS-Source") and before.get("MaxOS-Source") == fields.get("MaxOS-Source"):
            entries.append(before)
            continue
        if before and not newer(fields["Version"], before["Version"]):
            raise SystemExit(f"{fields['Package']} {fields['Version']} is not newer than the published {before['Version']}.")
        size, md5, sha256 = digest(path)
        name = asset_name(file)
        description = fields.pop("Description", "")
        entries.append({**fields, "Filename": f"download/{tag}/{name}", "Size": str(size), "MD5sum": md5, "SHA256": sha256, "Description": description})
        uploads.append((path, name))
    return entries, uploads


def index(entries, channel, folder, note=None):
    """Writes Packages, Packages.xz, Release and the signed InRelease."""
    text = "\n".join("".join(f"{k}: {v}\n" for k, v in e.items()) for e in sorted(entries, key=lambda e: (e["Package"], major(e["Version"])))).encode()
    files = {"Packages": text, "Packages.xz": lzma.compress(text, preset=6)}
    head = {"Origin": "MaxOS", "Label": "MaxOS", "Suite": "latest/download/" if channel == "stable" else "download/testing/", "Date": email.utils.formatdate(usegmt=True).replace("GMT", "UTC"), "Architectures": "amd64 all", **(note or {})}
    release = "".join(f"{k}: {v}\n" for k, v in head.items()) + "SHA256:\n" + "".join(f" {hashlib.sha256(d).hexdigest()} {len(d)} {n}\n" for n, d in files.items())
    files["Release"] = release.encode()
    for name, data in files.items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
    sign(os.path.join(folder, "Release"), os.path.join(folder, "InRelease"))
    return LISTS


def sign(path, target):
    key = os.environ.get("MAXOS_SIGNING_KEY", "")
    if not key:
        raise SystemExit("MAXOS_SIGNING_KEY is missing.")
    with tempfile.TemporaryDirectory(prefix="maxos-key-") as home:
        env = {**os.environ, "GNUPGHOME": home}
        subprocess.run(["gpg", "--batch", "--quiet", "--import"], input=key.encode(), env=env, check=True)
        subprocess.run(["gpg", "--batch", "--yes", "--quiet", "--digest-algo", "SHA512", "--output", target, "--clearsign", path], env=env, check=True)
        subprocess.run(["gpgconf", "--kill", "all"], env=env, check=False)
    checked = subprocess.run(["gpgv", "--keyring", KEYRING, target], capture_output=True, check=False)
    if checked.returncode:
        raise SystemExit("The signing key does not belong to release/maxos.gpg. Computers would refuse this release.")


# ---------------------------------------------------------------- Releases

def upload(release, path, name):
    say(f"  {name}  {os.path.getsize(path) >> 10} KB")
    address = release["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(name)
    for attempt in range(5):
        # What broke off halfway stays at GitHub under the same name, and a second file with that name would be refused
        there = release if not attempt else ask("GET", f"/releases/{release['id']}") or {}
        for asset in there.get("assets", []):
            if asset["name"] == name:
                ask("DELETE", f"/releases/assets/{asset['id']}")
        try:
            with open(path, "rb") as f:
                answer = ask("POST", address, f, "application/octet-stream", tries=1)
            break
        except SystemExit as error:
            if attempt == 4:
                raise
            say(f"  {error}. Once more")
            time.sleep(3 * 2 ** attempt)
    if answer["name"] != name or answer["size"] != os.path.getsize(path):
        raise SystemExit(f"GitHub stored {name} differently: {answer['name']}, {answer['size']} bytes")


def source(tag):
    """The tag shows the source that belongs to the packages, as their licences ask for. A stable
    release that was in the testing channel before has the source of that one."""
    commit = os.environ.get("MAXOS_COMMIT", "")
    if tag.startswith("v") and not commit:
        found = ask("GET", "/git/ref/tags/t" + tag[1:]) or {}
        commit = found.get("object", {}).get("sha", "")
    return {"target_commitish": commit} if commit else {}


def carry(address, folder, extra):
    """Takes the files for people along from an earlier release"""
    release = ask("GET", address) or {}
    for name in [a["name"] for a in release.get("assets", [])]:
        if name not in LISTS and not name.endswith((".deb", ".iso")):
            extra[name] = os.path.join(folder, name)
            with open(extra[name], "wb") as f:
                f.write(load(f"download/{release['tag_name']}/{name}"))


def about_iso(path, version, tag):
    """What the USB Maker reads"""
    size, _, sha256 = digest(path)
    if size >= 2 << 30:
        raise SystemExit("The ISO is too big: a file in a release on GitHub has to be smaller than 2 GiB.")
    return {"version": version, "file": f"{WEB}/{REPOSITORY}/releases/download/{tag}/{asset_name(os.path.basename(path))}", "size": size, "sha256": sha256, "date": time.strftime("%Y-%m-%d", time.gmtime())}


def stable(entries, uploads, extra, tag, text, folder):
    """All files go into a draft, which then becomes the latest release in one step."""
    names = index(entries, "stable", folder)
    release = ask("POST", "/releases", {"tag_name": tag, "name": "MaxOS " + tag.removeprefix("v"), "body": text, "draft": True, **source(tag)})
    for path, name in [*uploads, *((p, n) for n, p in extra.items()), *((os.path.join(folder, n), n) for n in names)]:
        upload(release, path, name)
    ask("PATCH", f"/releases/{release['id']}", {"draft": False, "prerelease": False, "make_latest": "true"})


def testing(entries, uploads, extra, tag, text, folder):
    """The packages get a release of their own. The list goes to the release "testing", which stays."""
    if uploads:
        release = ask("POST", "/releases", {"tag_name": tag, "name": "MaxOS " + tag.removeprefix("t") + " (testing)", "body": text, "draft": True, "prerelease": True, "make_latest": "false", **source(tag)})
        for path, name in uploads:
            upload(release, path, name)
        ask("PATCH", f"/releases/{release['id']}", {"draft": False, "prerelease": True, "make_latest": "false"})
    names = index(entries, "testing", folder, {"MaxOS-Tag": tag})
    release = ask("GET", "/releases/tags/testing") or ask("POST", "/releases", {"tag_name": "testing", "name": "The testing channel", "body": "The list of packages of the testing channel. Computers read it by themselves.", "prerelease": True, "make_latest": "false"})
    for name, path in [*extra.items(), *((n, os.path.join(folder, n)) for n in names)]:
        upload(release, path, name)


def waiting():
    """For how many days the testing channel has had something that not everybody has yet"""
    release, entries = published("testing")
    if not entries or {n: e["SHA256"] for n, e in entries.items()} == {n: e["SHA256"] for n, e in published("stable")[1].items()}:
        return None
    return (time.time() - email.utils.parsedate_to_datetime(release["Date"].replace("UTC", "GMT")).timestamp()) / 86400


def main(words=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("packages", nargs="?")
    p.add_argument("--channel", choices=["stable", "testing"], default="testing")
    p.add_argument("--build", default=time.strftime("%Y%m%d.1", time.gmtime()))
    p.add_argument("--version", default="")
    p.add_argument("--iso", help="for new computers")
    p.add_argument("--extra", nargs="*", default=[], help="more files for people, such as the USB Maker")
    p.add_argument("--text", default="", help="what people read on the page of the release")
    p.add_argument("--beside", action="store_true", help="keep the packages of other major versions in the list")
    p.add_argument("--part", action="store_true", help="keep everything in the list that is not in the folder")
    p.add_argument("--promote", action="store_true")
    p.add_argument("--days", type=float, default=3)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(words)
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", REPOSITORY):
        p.error("GITHUB_REPOSITORY must be OWNER/NAME")

    with tempfile.TemporaryDirectory(prefix="maxos-publish-") as folder:
        extra = {}
        _, now = published("stable")
        if args.promote:
            release, entries = published("testing")
            age = waiting()
            if age is None:
                say("The testing channel has nothing new.")
                return None
            if age < args.days:
                say(f"The testing channel is {age:.1f} days old and becomes stable after {args.days:g} days.")
                return None
            entries, uploads, tag = list(entries.values()), [], "v" + release.get("MaxOS-Tag", "t" + args.build).removeprefix("t")
        else:
            tag = ("v" if args.channel == "stable" else "t") + (args.version + "-" if args.version else "") + args.build
            known = now if args.channel == "stable" else {**now, **published("testing")[1]}
            entries, uploads = collect(args.packages, tag, known)
            here, majors = {(e["Package"], major(e["Version"])) for e in entries}, {major(e["Version"]) for e in entries}
            if args.part or args.beside:
                entries += [e for (name, number), e in known.items() if (name, number) not in here and (args.part or number not in majors)]
            if not uploads and not args.extra and not args.iso:
                say("No package changed. There is nothing to publish.")
                return None
        say(f"{'Stable' if args.promote or args.channel == 'stable' else 'Testing'} release {tag}: {len(uploads)} of {len(entries)} packages are new")
        if args.dry_run:
            for path, name in uploads:
                say(f"  {name}")
            return None
        to_stable = args.promote or args.channel == "stable"
        if to_stable:
            carry("/releases/latest", folder, extra)
            if args.promote:
                carry("/releases/tags/testing", folder, extra)
        extra |= {asset_name(os.path.basename(path)): path for path in args.extra}
        if args.iso:
            extra["latest.json"] = os.path.join(folder, "latest.json")
            with open(extra["latest.json"], "w", encoding="utf-8") as f:
                json.dump(about_iso(args.iso, args.version, tag), f, indent=1)
            uploads.append((args.iso, asset_name(os.path.basename(args.iso))))
        (stable if to_stable else testing)(entries, uploads, extra, tag, args.text, folder)
    return tag


if __name__ == "__main__":
    if done := main():
        print(done)
