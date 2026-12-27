#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A small web server for tests: web.py FOLDER PORT [--cut BYTES]
Serves files with support for continuing downloads. --cut ends the first answer early."""
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

folder, port = sys.argv[1], int(sys.argv[2])
cut = int(sys.argv[sys.argv.index("--cut") + 1]) if "--cut" in sys.argv else 0


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        global cut
        path = os.path.join(folder, os.path.basename(self.path.split("?")[0]))
        if not os.path.isfile(path):
            self.send_error(404)
            return
        size, start = os.path.getsize(path), 0
        wanted = re.match(r"bytes=(\d+)-$", self.headers.get("Range", ""))
        if wanted:
            start = min(int(wanted[1]), size)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(size - start))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        left = size - start
        with open(path, "rb") as file:
            file.seek(start)
            while left:
                data = file.read(min(left, 1 << 20))
                if cut and size > 1 << 20:
                    cut -= len(data)
                    if cut <= 0:
                        cut = 0
                        self.close_connection = True
                        return
                self.wfile.write(data)
                left -= len(data)

    def log_message(self, text, *values):
        print(text % values, self.headers.get("Range", ""), flush=True)


ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
