#!/usr/bin/env python3
"""Stands in for llama.cpp's server: takes the same options and requests, and answers with a hum."""

import http.server
import json
import math
import os
import struct
import sys
import time

options = dict(zip(sys.argv[1::1], sys.argv[2::1]))
started = time.monotonic()


class Handler(http.server.BaseHTTPRequestHandler):
    takes = 0

    def answer(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def error(self, code, message):
        self.answer(code, "application/json", json.dumps({"error": {"message": message}}).encode())

    def do_GET(self):
        ready = self.path == "/health" and time.monotonic() - started > 0.3
        self.answer(200 if ready else 503, "application/json", b"{}")

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers["Authorization"] != f"Bearer {os.environ['LLAMA_API_KEY']}":
            return self.error(401, "wrong password")
        if "error" in request["input"]:
            return self.error(400, "this text cannot be spoken")
        with open(options["-m"] + ".requests", "a", encoding="utf-8") as log:
            log.write(json.dumps({**request, "options": sys.argv[1:], "pid": os.getpid()}) + "\n")
        Handler.takes += 1
        hum = [0.25 * math.sin(i / 9) for i in range(48_000)]
        if "pause" in request["input"] and Handler.takes == 1:
            hum = hum + [0.0] * 96_000 + hum
        if "endless" in request["input"]:
            hum = hum * (9 - Handler.takes)
        body = struct.pack(f"<{len(hum)}f", *hum)
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        for start in range(0, len(body), 48_000):
            if "crash" in request["input"] and start:
                os._exit(9)
            self.wfile.write(body[start : start + 48_000])
            self.wfile.flush()
            time.sleep(0.02)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not os.path.isfile(options["-m"]):
        sys.exit("no such model")
    http.server.ThreadingHTTPServer((options["--host"], int(options["--port"])), Handler).serve_forever()
