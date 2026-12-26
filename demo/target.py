"""A service you can break on purpose.

Switch it with POST /mode/healthy, /mode/error or /mode/slow. /flaky ignores the mode and fails
for two minutes out of every ten. POST /webhook prints what it receives.
"""

import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODES = ("healthy", "error", "slow")
mode = "healthy"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/flaky":
            failing = time.time() % 600 < 120
            return self.reply(503 if failing else 200, "flaky")
        if mode == "slow":
            time.sleep(10)
        self.reply(500 if mode == "error" else 200, mode)

    def do_POST(self) -> None:
        global mode
        if self.path == "/webhook":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            print("webhook", self.headers.get("Idempotency-Key"), body.decode())
            return self.reply(200, "received")
        requested = self.path.removeprefix("/mode/")
        if requested not in MODES:
            return self.reply(404, f"Use POST /mode/ followed by one of {MODES}")
        mode = requested
        self.reply(200, mode)

    def reply(self, status: int, text: str) -> None:
        body = f"{text}\n".encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
