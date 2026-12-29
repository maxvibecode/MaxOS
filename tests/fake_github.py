#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Imitates the releases of GitHub on this computer, for tests: the part of its interface that
tools/publish.py uses, and downloads with the same redirects as the real one.

    fake_github.py FOLDER [PORT]

Files in FOLDER change how it behaves:  slow  (KB per second),  cut  (after how many KB a
connection ends, once per file),  off  (nothing answers)."""
import http.server
import json
import os
import re
import sys
import threading
import time
import urllib.parse

FOLDER, PORT = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8099
LOCK = threading.Lock()
CUT = set()


def data():
    try:
        with open(FOLDER + "/releases.json", encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {"next": 1, "releases": []}


def keep(d):
    with open(FOLDER + "/releases.json.new", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(FOLDER + "/releases.json.new", FOLDER + "/releases.json")


def knob(name):
    try:
        with open(f"{FOLDER}/{name}", encoding="ascii") as f:
            return int(f.read() or 1)
    except (OSError, ValueError):
        return 0


class GitHub(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *words):
        with open(FOLDER + "/log", "a", encoding="utf-8") as f:
            f.write(f"{time.time():.2f} {words[0] % words[1:]} range={self.headers.get('Range', '')}\n")

    def answer(self, value, code=200):
        text = json.dumps(value).encode() if value is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)

    def away(self, address):
        self.send_response(302)
        self.send_header("Location", address)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def about(self, release):
        return {**release, "upload_url": f"http://{self.headers['Host']}/uploads/{release['id']}{{?name,label}}"}

    def do_GET(self):
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        if knob("off"):
            self.close_connection = True
            self.connection.close()
            return None
        d = data()
        if re.fullmatch(r"/repos/[^/]+/[^/]+/issues", path):
            return self.answer(d.get("issues", []))
        if re.fullmatch(r"/repos/[^/]+/[^/]+/actions/artifacts", path):
            if not os.path.exists(FOLDER + "/tested"):
                return self.answer({"artifacts": []})
            with open(FOLDER + "/tested", encoding="utf-8") as f:  # when the daily test ran
                return self.answer({"artifacts": [{"created_at": f.read()}]})
        if m := re.fullmatch(r"/repos/[^/]+/[^/]+/git/ref/tags/(.+)", path):
            r = next((r for r in d["releases"] if r["tag_name"] == m[1] and not r["draft"]), None)
            return self.answer({"object": {"sha": r["target_commitish"]}} if r else {"message": "Not Found"}, 200 if r else 404)
        if m := re.fullmatch(r"/repos/[^/]+/[^/]+/releases/tags/(.+)", path):
            r = next((r for r in d["releases"] if r["tag_name"] == m[1] and not r["draft"]), None)
            return self.answer(self.about(r) if r else {"message": "Not Found"}, 200 if r else 404)
        if m := re.fullmatch(r"/repos/[^/]+/[^/]+/releases/(\d+)", path):
            r = next((r for r in d["releases"] if r["id"] == int(m[1])), None)
            return self.answer(self.about(r) if r else {"message": "Not Found"}, 200 if r else 404)
        if re.fullmatch(r"/repos/[^/]+/[^/]+/releases/latest", path):
            r = next((r for r in d["releases"] if r.get("latest")), None)
            return self.answer(self.about(r) if r else {"message": "Not Found"}, 200 if r else 404)
        if re.fullmatch(r"/repos/[^/]+/[^/]+/releases", path):
            return self.answer([self.about(r) for r in reversed(d["releases"])])
        if m := re.fullmatch(r"(/[^/]+/[^/]+)/releases/latest/download/(.+)", path):
            r = next((r for r in reversed(d["releases"]) if r.get("latest")), None)
            return self.away(f"{m[1]}/releases/download/{r['tag_name']}/{m[2]}") if r else self.answer({}, 404)
        if path.endswith("/releases/download/testing/InRelease") and os.path.exists(FOLDER + "/late"):  # the first questions come too early
            with open(FOLDER + "/late", encoding="utf-8") as f:
                left = int(f.read()) - 1
            os.remove(FOLDER + "/late")
            if left:
                with open(FOLDER + "/late", "w", encoding="utf-8") as f:
                    f.write(str(left))
            return self.answer({}, 404)
        if m := re.fullmatch(r"/[^/]+/[^/]+/releases/download/([^/]+)/(.+)", path):
            r = next((r for r in d["releases"] if r["tag_name"] == m[1] and not r["draft"]), None)
            a = next((a for a in r["assets"] if a["name"] == m[2]), None) if r else None
            return self.away(f"/assets/{a['id']}?sp=r&sig=abc%2Bdef") if a else self.answer({}, 404)
        if m := re.fullmatch(r"/assets/(\d+)", path):
            return self.file(f"{FOLDER}/assets/{m[1]}")
        return self.answer({"message": "Not Found"}, 404)

    def file(self, path):
        size, start = os.path.getsize(path), 0
        if m := re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", "")):
            start = int(m[1])
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(206 if start else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size - start))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Last-Modified", self.date_time_string(int(os.path.getmtime(path))))
        if start:
            self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
        self.end_headers()
        sent = 0
        with open(path, "rb") as f:
            f.seek(start)
            while chunk := f.read(65536):
                self.wfile.write(chunk)
                sent += len(chunk)
                if (limit := knob("cut")) and sent > limit << 10 and path not in CUT:
                    CUT.add(path)
                    self.close_connection = True
                    self.wfile.flush()
                    self.connection.close()
                    return None
                if speed := knob("slow"):
                    time.sleep(len(chunk) / (speed << 10))
        return None

    def do_POST(self):
        path = urllib.parse.urlparse(self.path)
        if m := re.fullmatch(r"/uploads/(\d+)", path.path):
            name = urllib.parse.parse_qs(path.query)["name"][0]
            with LOCK:
                d = data()
                number, d["next"] = d["next"], d["next"] + 1
                keep(d)
            os.makedirs(FOLDER + "/assets", exist_ok=True)
            left = int(self.headers["Content-Length"])
            with open(f"{FOLDER}/assets/{number}", "wb") as f:
                while left > 0 and (chunk := self.rfile.read(min(left, 1 << 20))):
                    f.write(chunk)
                    left -= len(chunk)
            asset = {"id": number, "name": re.sub(r"[^A-Za-z0-9_.@-]", ".", name), "size": os.path.getsize(f"{FOLDER}/assets/{number}")}
            broken = os.path.exists(FOLDER + "/break")  # one upload breaks off, and as at GitHub an empty file stays
            if broken:
                os.remove(FOLDER + "/break")
                asset["size"] = 0
            with LOCK:
                d = data()
                there = next(r for r in d["releases"] if r["id"] == int(m[1]))["assets"]
                if any(a["name"] == asset["name"] for a in there):
                    return self.answer({"message": "Validation Failed", "errors": [{"code": "already_exists"}]}, 422)
                there.append(asset)
                keep(d)
            return self.answer({"message": "Bad Gateway"}, 502) if broken else self.answer(asset, 201)
        wish = json.loads(self.body() or b"{}")
        if re.fullmatch(r"/repos/[^/]+/[^/]+/issues", path.path):
            with LOCK:
                d = data()
                d.setdefault("issues", []).append(wish)
                keep(d)
            return self.answer(wish, 201)
        if re.fullmatch(r"/repos/[^/]+/[^/]+/releases", path.path):
            with LOCK:
                d = data()
                if any(r["tag_name"] == wish["tag_name"] and not r["draft"] for r in d["releases"]):
                    return self.answer({"message": "Validation Failed", "errors": [{"code": "already_exists"}]}, 422)
                r = {"id": d["next"], "tag_name": wish["tag_name"], "name": wish.get("name", ""), "body": wish.get("body", ""), "draft": wish.get("draft", False), "prerelease": wish.get("prerelease", False), "assets": [], "latest": False, "target_commitish": wish.get("target_commitish", "main")}
                d["next"] += 1
                d["releases"].append(r)
                keep(d)
            return self.answer(self.about(r), 201)
        return self.answer({}, 404)

    def do_PUT(self):
        self.body()
        self.answer(None, 204)

    def do_PATCH(self):
        wish = json.loads(self.body() or b"{}")
        if m := re.fullmatch(r"/repos/[^/]+/[^/]+/releases/(\d+)", self.path):
            with LOCK:
                d = data()
                r = next(r for r in d["releases"] if r["id"] == int(m[1]))
                r.update({k: v for k, v in wish.items() if k != "make_latest"})
                if wish.get("make_latest") == "true" and not r["prerelease"]:
                    for other in d["releases"]:
                        other["latest"] = other is r
                keep(d)
            return self.answer(self.about(r))
        return self.answer({}, 404)

    def do_DELETE(self):
        if m := re.fullmatch(r"/repos/[^/]+/[^/]+/releases/assets/(\d+)", self.path):
            with LOCK:
                d = data()
                for r in d["releases"]:
                    r["assets"] = [a for a in r["assets"] if a["id"] != int(m[1])]
                keep(d)
            self.send_response(204)
            self.send_header("Content-Length", "0")
            return self.end_headers()
        return self.answer({}, 404)


os.makedirs(FOLDER, exist_ok=True)
http.server.ThreadingHTTPServer(("0.0.0.0", PORT), GitHub).serve_forever()
