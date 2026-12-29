#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keeps MaxOS going by itself. GitHub runs this on its own machines (.github/workflows), and it
works the same on any Linux.

    pipeline.py look [--force]          is there something to build? New versions of what MaxOS builds
                                        itself go into build/sources.list
    pipeline.py reuse                   takes packages that did not change from the last release
    pipeline.py compare OLD NEW         two results of tests/idle.py: refuses a clear step back and
                                        writes down what got better
    pipeline.py publish --build N       puts a tested build into the testing channel
    pipeline.py promote [--days N]      what was there for some days without trouble goes to everybody
    pipeline.py hold FILE               keeps everybody from a broken update of Debian for two weeks.
                                        FILE is what "tests/update.py ISO watch" found out
    pipeline.py debian                  is there a new version of Debian?
    pipeline.py alive                   GitHub stops timed jobs after 60 days without activity; this
                                        starts the count again
    pipeline.py issue TITLE [TEXT]      tells the maintainers something that needs a person

The environment is that of publish.py. What changes in the source (versions, notes, holds) is
written into the files of the checkout; the workflow commits it before the build is published."""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import publish  # noqa: E402
import upstream  # noqa: E402

REPO = os.environ.get("MAXOS_REPO", "/var/tmp/maxos-build/repo")
RELEASE = os.path.join(SOURCE, "release")
ISO_DAYS = 27  # new computers get a fresh ISO about once a month; between that they update after the installation
# What people read about a new version of a part, without knowing what it is
WORDS = {"wine": "Windows programs run with Wine {}", "dxvk": "Games with DirectX 8 to 11 run with DXVK {}", "vkd3d": "Games with DirectX 12 run with VKD3D-Proton {}", "powershell": "PowerShell {}",
         "labwc": "A newer window manager ({})", "wlroots": "Better support for displays and input devices ({})", "scenefx": "Improved glass effects ({})", "winetricks": "More fixes for Windows programs ({})",
         "uosc": "A newer video player surface ({})", "adwgtk3": "A newer look for GTK apps ({})",
         "nvidia580": "NVIDIA's driver for older cards {}"}


def read(path, otherwise=""):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return otherwise


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)


def about(name):
    return json.loads(read(f"{RELEASE}/{name}.json", "{}") or "{}")


def keep(name, value):
    write(f"{RELEASE}/{name}.json", json.dumps(value, ensure_ascii=False, indent=1) + "\n")


def tell(**values):
    """For the next steps of the workflow, and for people"""
    for name, value in values.items():
        print(f"{name}={value}")
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as f:
            f.writelines(f"{name}={value}\n" for name, value in values.items())


def summary(text):
    print(text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def issue(title, text=""):
    """Something only a person can do. One issue for one matter, however often it is found."""
    known = publish.ask("GET", "/issues?state=open&per_page=100") or []
    if not any(i["title"] == title for i in known):
        publish.ask("POST", "/issues", {"title": title, "body": text})
        summary(f"Opened an issue: {title}")


# ---------------------------------------------------------------- What is published

def parts(version):
    """1.0.1+maxos1.20270108.7 is version 1.0.1, build 20270108.7"""
    main, _, rest = version.partition("+maxos")
    return main, rest.partition(".")[2]


def offered():
    """What computers get now: the packages of the stable channel, and those of both together"""
    stable = publish.published("stable")[1]
    testing = publish.published("testing")[1]
    return stable, {**stable, **testing}


def newest(entries, major):
    entry = entries.get(("maxos-release", major))
    return parts(entry["Version"]) if entry else ("", "")


def hashes(version, build):
    """What every package would be built from. The same value means the same package."""
    said = subprocess.run(["bash", f"{SOURCE}/build/mkpkg.sh", "--hashes"], capture_output=True, text=True, check=True, env={**os.environ, "MAXOS_VERSION": version, "MAXOS_BUILD": build}).stdout
    return dict(line.split() for line in said.splitlines() if line.strip())


def following(version):
    head, _, last = version.rpartition(".")
    return f"{head}.{int(last) + 1}"


# ---------------------------------------------------------------- Is there something to do?

def address():
    """Somebody may give their account or the repository another name. GitHub leads computers from the old address to the
    new one, but only until another person takes the old name. So the new one goes out with the next version."""
    here, path = os.environ.get("GITHUB_REPOSITORY", ""), f"{RELEASE}/distribution.conf"
    text = read(path)
    known = re.search(r"(?m)^Repository=(.*)$", text)
    if here and known and known[1].strip() not in ("", here):
        write(path, text.replace(known[0], f"Repository={here}", 1))
        summary(f"MaxOS moved from {known[1].strip()} to {here}. The next version knows the new address.")


def look(args):
    address()
    entries, everything = offered()
    file_version = read(f"{SOURCE}/VERSION").strip()
    major = int(file_version.split(".")[0])
    stable_version = newest(entries, major)[0]
    version, build = newest(everything, major)

    # Newer parts from others wait while a version is on its way to everybody. Each of them would start
    # its three days anew, and in busy weeks nothing would ever arrive. When it still isn't there a day
    # later, something is wrong with it, and a newer one may be the cure.
    age = publish.waiting()
    patient = age is not None and age < args.patience
    if patient:
        summary(f"MaxOS {version} has been in the testing channel for {age:.1f} days. Newer parts from others come after it is with everybody.")
    changes = []
    if not args.no_upstream and not patient:
        new, ahead, failed = upstream.look(days=args.days)
        for one in new:
            try:
                upstream.write([one])
                changes.append(one)
            except (SystemExit, OSError) as error:  # a wrong checksum or signature, or the file is not there: this one stays as it is
                issue(f"{one['name']} {one['new']} could not be verified", str(error))
        for one in ahead:
            issue(f"{one['name']} {one['new']} needs the changes of MaxOS", f"MaxOS uses {one['name']} {one['old']} with changes of its own (packages/maxos-wm/patches). {one['new']} is a new series, so somebody has to carry the changes over. Until then MaxOS stays with {one['old']}.")
        for one in failed:
            summary(f"{one['name']} could not be asked for a new version: {one['problem']}")

    raised = upstream.numbers(file_version) > upstream.numbers(version or "0")
    now = hashes(version or file_version, build)
    changed = sorted(n for n, h in now.items() if everything.get((n, major), {}).get("MaxOS-Source") != h)
    if not changed and not raised and not args.force:
        summary(f"MaxOS {version} is current. There is nothing to build.")
        return tell(build="no")

    version = file_version if upstream.numbers(file_version) > upstream.numbers(stable_version or "0") else following(stable_version)
    write(f"{SOURCE}/VERSION", version + "\n")
    news = about("news")
    if news.get("since") and news["since"] != (stable_version or "0"):
        # What everybody has read by now goes. What a person added since then stays.
        had = json.loads(entries.get(("maxos-release", major), {}).get("MaxOS-News") or "{}").get("notes", [])
        news = {"notes": [n for n in news.get("notes", []) if n not in had]}
    notes = [n for n in news.get("notes", []) if not any(n.startswith(WORDS[c["name"]].split("{")[0]) for c in changes if c["name"] in WORDS)]
    notes += [WORDS[c["name"]].format(c["new"]) for c in changes if c["name"] in WORDS]
    keep("news", {"since": stable_version or "0", "notes": notes, "performance": news.get("performance", [])})
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if (holds := about("holds")) and (good := {k: v for k, v in holds.items() if v.get("until", "9999") >= today}) != holds:
        keep("holds", good)
    number = args.build or time.strftime("%Y%m%d.", time.gmtime()) + os.environ.get("GITHUB_RUN_NUMBER", "1")
    summary(f"Building MaxOS {version}, build {number}: {', '.join(changed) or 'everything is asked for'}")
    return tell(build="yes", number=number, version=version, iso="yes" if iso_due(version, changed) else "no", last=stable_version)


def iso_due(version, changed):
    """The ISO is 1.5 GB, and an older one updates itself after the installation"""
    known = json.loads(publish.load("download/testing/latest.json") or publish.load("latest/download/latest.json") or b"{}")
    if not known or known["version"].split(".")[:2] != version.split(".")[:2] or {"maxos-installer", "maxos-live"} & set(changed):
        return True
    return (datetime.date.today() - datetime.date.fromisoformat(known["date"])).days >= ISO_DAYS


def reuse(_):
    """What did not change is not built again, so that nobody downloads the same thing twice"""
    everything = offered()[1]
    major = int(read(f"{SOURCE}/VERSION").split(".")[0])
    os.makedirs(REPO + "/.stamps", exist_ok=True)
    taken = []
    for name, wanted in hashes(read(f"{SOURCE}/VERSION").strip(), os.environ.get("MAXOS_BUILD", "")).items():
        entry = everything.get((name, major))
        if not entry or entry.get("MaxOS-Source") != wanted:
            continue
        data = publish.load(entry["Filename"])
        if not data or hashlib.sha256(data).hexdigest() != entry["SHA256"]:
            print(f"{name}: the published file can't be used, so it is built again")
            continue
        for old in os.listdir(REPO):
            if old.startswith(name + "_") and old.endswith(".deb"):
                os.remove(f"{REPO}/{old}")
        write_bytes(f"{REPO}/{name}_{entry['Version']}_{entry['Architecture']}.deb", data)
        write(f"{REPO}/.stamps/{name}", wanted + "\n")
        taken.append(name)
    print(f"{len(taken)} packages are taken from the last release: {' '.join(taken)}")


# ---------------------------------------------------------------- Is it better or worse?

def seconds(text):
    """ "Startup finished in 1.9s (kernel) + 2.3s (userspace) = 4.2s", also with minutes"""
    total = re.search(r"= (?:(\d+)min )?([\d.]+)(ms|s)", text or "")
    return (int(total[1] or 0) * 60 + float(total[2]) / (1000 if total[3] == "ms" else 1)) if total else 0.0


# what, how to find it, unit, a step back that is too big (in units and as a part of the old value), what counts as better
START = "Start of the system"
MEASURES = (("Memory at rest", "full", lambda r: r["memory"]["used"], "MB", 15, 0.04, 5), ("Memory at rest with the Lite profile", "lite", lambda r: r["memory"]["used"], "MB", 12, 0.04, 5),
            (START, "full", lambda r: seconds(r.get("start")), "s", 1.5, 0.3, 0.5), ("Space on the disk", "full", lambda r: r["disk used"], "MB", 250, 0.08, 60),
            ("Programs that run at rest", "full", lambda r: r["processes"], "", 4, 0.1, 2))


def compare(args):
    """Memory, space and processes are the same on every machine. Times only say something when both were measured on the same kind."""
    before, now = (json.loads(read(p)) for p in (args.old, args.new))
    old, new, same = before["profiles"], now["profiles"], before.get("machine") == now.get("machine")
    lines, better, worse = ["| | last version | this one |", "|---|---|---|"], [], []
    for what, profile, find, unit, much, part, enough in MEASURES:
        if profile not in old or profile not in new:
            continue
        a, b = find(old[profile]), find(new[profile])
        if not a or not b:
            continue
        if what == START and not same:
            much, part, enough = 5, 1, 1000  # another processor: only something that waits for a timeout stands out
        shown = [f"{v:.1f} {unit}".strip() if isinstance(v, float) else f"{v} {unit}".strip() for v in (a, b)]
        lines.append(f"| {what} | {shown[0]} | {shown[1]} |")
        if b - a > much and b - a > a * part:
            worse.append(f"{what}: {shown[0]} → {shown[1]}")
        elif a - b >= enough:
            better.append({"what": what, "before": shown[0], "after": shown[1]})
    summary("\n".join(lines))
    keep("news", {**about("news"), "performance": better})
    if worse:
        summary("This is a step back, so it is not published: " + "; ".join(worse))
        sys.exit(1)


# ---------------------------------------------------------------- Out to the computers

def page(version, news):
    """What people read on the page of a release"""
    lines = [f"MaxOS {version}", "", *(f"- {n}" for n in news.get("notes", [])), *(f"- {p['what']}: {p['before']} → {p['after']}" for p in news.get("performance", []))]
    if len(lines) == 2:
        lines.append("Repairs and newer parts.")
    return "\n".join([*lines, "", "Computers with MaxOS install this by themselves. Nobody has to download anything here."])


def visible(tag):
    """It can take a moment until GitHub shows everybody what was just published"""
    for attempt in range(16):
        with contextlib.suppress(OSError, TypeError, SystemExit):
            if publish.published("testing")[0].get("MaxOS-Tag") == tag:
                return
        time.sleep(min(2 ** attempt, 20))
    raise SystemExit(f"GitHub does not show {tag} in the testing channel. The daily run gives it to everybody in three days.")


def do_publish(args):
    version = read(f"{SOURCE}/VERSION").strip()
    if args.since:  # a commit of the workflow: the tag has to show exactly what it was built from
        os.environ["MAXOS_COMMIT"] = args.since
    words = [args.packages or REPO, "--channel", args.channel, "--build", args.build, "--version", version, "--text", page(version, about("news")), *(["--iso", args.iso] if args.iso else []), *(["--part"] if args.part else []), "--extra", *args.extra]
    tag = publish.main(words)
    summary(f"Published {tag} in the {args.channel} channel" if tag else "There was nothing to publish.")
    if tag and args.channel == "testing" and not publish.published("stable")[1]:
        visible(tag)
        args.days = 0  # the first version of all: nobody has an older one that could be protected
        promote(args)


def promote(args):
    entry = publish.published("testing")[1]
    major = max((m for name, m in entry if name == "maxos-release"), default=0)
    if not major:
        return summary("There is nothing in the testing channel.")
    news = json.loads(entry[("maxos-release", major)].get("MaxOS-News", "{}"))
    tag = publish.main(["--promote", "--days", str(args.days), "--text", page(news.get("version", ""), news)])
    return summary(f"{tag} goes to everybody now." if tag else "Nothing goes from testing to stable today.")


def hold(args):
    """The computer of the daily test had to go back, and found out which packages were the reason.
    Everybody else skips them for two weeks: only maxos-release is published anew, with that rule."""
    until = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 14 * 86400))
    today = time.strftime("%Y-%m-%d", time.gmtime())
    found = json.loads(read(args.state)).get("skip") or {}
    rules = {n: {"from": r["from"], "until": until} for n, r in found.items() if not n.startswith("src:maxos-")}
    known = {n: r for n, r in about("holds").items() if r.get("until", "9999") >= today}
    if ours := [n.removeprefix("src:") for n in found if n.startswith("src:maxos-")]:
        issue(f"{', '.join(sorted(ours))} of MaxOS does not work on the last published version", "The daily test had to go back to the version before. Computers do the same by themselves. The repair has to come with the next version.")
    soon = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3 * 86400))  # the daily test lives two days ahead, so a rule is renewed before it ends
    if not rules or all(known.get(n, {}).get("from") == r["from"] and known[n].get("until", "9999") > soon for n, r in rules.items()):
        return summary("There is nothing new to hold back.")
    keep("holds", {**known, **rules})
    number = args.build or time.strftime("%Y%m%d.", time.gmtime()) + os.environ.get("GITHUB_RUN_NUMBER", "1")
    names = ", ".join(f"{n.removeprefix('src:')} {r['from']}" for n, r in rules.items())
    for channel in ("stable", "testing"):
        entries = publish.published(channel)[1]
        with tempfile.TemporaryDirectory(prefix="maxos-hold-") as folder:
            for (name, _), entry in entries.items():
                if name == "maxos-release":
                    again(entry, number, {**known, **rules}, folder)
            if os.listdir(folder):
                version = max((parts(e["Version"])[0] for (n, _), e in entries.items() if n == "maxos-release"), key=upstream.numbers)
                publish.main([folder, "--channel", channel, "--part", "--build", number, "--version", version, "--text", f"MaxOS {version}\n\nComputers keep the version before of {names} until {until}, because the new one did not work in the daily test."])
    summary(f"Everybody keeps the version before until {until}: {names}")
    return tell(hold="yes")


def again(entry, number, rules, folder):
    """The published package maxos-release with another number and other rules"""
    data = publish.load(entry["Filename"])
    if hashlib.sha256(data).hexdigest() != entry["SHA256"]:
        raise SystemExit("The published package maxos-release is not what its list says.")
    version, build = parts(entry["Version"])
    new = entry["Version"].removesuffix(build) + number
    with tempfile.TemporaryDirectory(prefix="maxos-release-") as work:
        write_bytes(work + "/old.deb", data)
        subprocess.run(["dpkg-deb", "-R", work + "/old.deb", work + "/package"], check=True)
        control = read(work + "/package/DEBIAN/control")
        news = {**json.loads(re.search(r"(?m)^MaxOS-News: (.*)$", control)[1]), "hold": rules}
        for key, value in {"Version": new, "MaxOS-News": json.dumps(news, separators=(",", ":")), "MaxOS-Source": hashes(version, number)["maxos-release"]}.items():
            control = re.sub(rf"(?m)^{key}: .*$", lambda _, k=key, v=value: f"{k}: {v}", control)
        write(work + "/package/DEBIAN/control", control)
        for file in ("usr/lib/os-release", "usr/share/maxos/release.json"):
            write(f"{work}/package/{file}", read(f"{work}/package/{file}").replace(build, number))
        subprocess.run(["dpkg-deb", "--root-owner-group", "-b", work + "/package", f"{folder}/maxos-release_{new}_all.deb"], check=True, stdout=subprocess.DEVNULL)


def debian(_):
    """A new Debian comes about every two years, and MaxOS follows with its next major version"""
    names = {}
    for suite in ("stable", "testing"):
        said = upstream.get(f"https://deb.debian.org/debian/dists/{suite}/InRelease")
        names[suite] = re.search(r"(?m)^Codename: (\S+)", said)[1]
    ours = re.search(r"(?m)^Debian=(\S+)", read(f"{RELEASE}/distribution.conf"))[1]
    summary(f"MaxOS is built on {ours}. Debian's stable version is {names['stable']}, and {names['testing']} is in the making.")
    return tell(codename=names["stable"] if names["stable"] != ours else names["testing"], released="yes" if names["stable"] != ours else "no")


def due(_):
    """GitHub's clock leaves out some times, so it starts the daily test four times a day. Once is enough,
    except when a version has had its three days: then nobody has to wait for it until the next day."""
    age = publish.waiting()
    past = publish.ask("GET", "/actions/artifacts?name=stable&per_page=1")["artifacts"]  # only a test that ran leaves one
    hours = (time.time() - datetime.datetime.fromisoformat(past[0]["created_at"].replace("Z", "+00:00")).timestamp()) / 3600 if past else None
    now = os.environ.get("GITHUB_EVENT_NAME") != "schedule" or hours is None or hours > 20 or age is not None and age >= 3
    summary(f"The last daily test: {f'{hours:.0f} hours ago' if past else 'never'}. The testing channel: {'nothing new' if age is None else f'{age:.1f} days old'}. {'It runs now.' if now else 'It is not time yet.'}")
    return tell(due="yes" if now else "no")


def alive(_):
    """One line in the log per workflow; nothing else changes"""
    for name in sorted(os.listdir(f"{SOURCE}/.github/workflows")):
        publish.ask("PUT", f"/actions/workflows/{name}/enable")
        print(f"{name} goes on")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("look")
    s.add_argument("--force", action="store_true")
    s.add_argument("--no-upstream", action="store_true")
    s.add_argument("--patience", type=float, default=4, help="for how many days a version in the testing channel is not replaced by one that only has newer parts from others")
    s.add_argument("--days", type=float, default=5)
    s.add_argument("--build")
    s.set_defaults(run=look)
    sub.add_parser("reuse").set_defaults(run=reuse)
    s = sub.add_parser("compare")
    s.add_argument("old")
    s.add_argument("new")
    s.set_defaults(run=compare)
    s = sub.add_parser("publish")
    s.add_argument("packages", nargs="?")
    s.add_argument("--build", required=True)
    s.add_argument("--channel", default="testing")
    s.add_argument("--iso")
    s.add_argument("--part", action="store_true", help="only these packages are new, all others stay as published")
    s.add_argument("--since", help="the commit it was built from")
    s.add_argument("--extra", nargs="*", default=[])
    s.set_defaults(run=do_publish)
    s = sub.add_parser("promote")
    s.add_argument("--days", type=float, default=3)
    s.set_defaults(run=promote)
    s = sub.add_parser("hold")
    s.add_argument("state")
    s.add_argument("--build")
    s.set_defaults(run=hold)
    sub.add_parser("debian").set_defaults(run=debian)
    sub.add_parser("due").set_defaults(run=due)
    sub.add_parser("alive").set_defaults(run=alive)
    s = sub.add_parser("issue")
    s.add_argument("title")
    s.add_argument("text", nargs="?", default="")
    s.set_defaults(run=lambda a: issue(a.title, a.text))
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
