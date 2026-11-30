"""Local egress gate: the only proxy an emulator run uses (DESIGN §11).

OpenTofu's AWS provider and boto3 send every request whose host is not a loopback
literal through HTTP(S)_PROXY. The gate is that proxy. It forwards plain-http
requests whose host is the emulator (`127.0.0.1:<port>`, optionally with a 12-digit
account prefix that S3 Control adds, `123456789012.127.0.0.1:<port>`) to the emulator,
and refuses everything else with 403, including every CONNECT tunnel (https). Each
refused request is recorded so a run can report how many requests tried to leave.

Requests the gate forwards never leave loopback: the target address is always the
emulator's, whatever the Host header says.
"""

from __future__ import annotations

import http.client
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .guard import check_loopback

_HOP_HEADERS = {"proxy-connection", "proxy-authorization", "connection", "keep-alive",
                "transfer-encoding", "te", "trailer", "upgrade"}


class EgressGate:
    def __init__(self, emulator: str):
        target = urlsplit(check_loopback(emulator))
        self.target_host, self.target_port = target.hostname, target.port
        port = re.escape(str(self.target_port))
        self._allowed = re.compile(rf"^(?:\d{{12}}\.)?(?:127\.0\.0\.1|localhost):{port}$")
        self.refused: list[dict] = []
        self.forwarded = 0
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # -------------------------------------------------------------- lifecycle
    @property
    def url(self) -> str:
        assert self._server is not None, "gate not started"
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> EgressGate:
        gate = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):  # keep test and run output quiet
                pass

            def do_CONNECT(self):  # noqa: N802 - https tunnel: never allowed
                gate._refuse(self, "CONNECT", self.path)

            def _forward(self):
                gate._handle(self)

            do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_PATCH = do_OPTIONS = _forward

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self) -> EgressGate:
        return self.start()

    def __exit__(self, *_exc) -> None:
        self.stop()

    # -------------------------------------------------------------- handling
    def _refuse(self, handler: BaseHTTPRequestHandler, method: str, target: str) -> None:
        with self._lock:
            self.refused.append({"method": method, "target": target[:200]})
        body = b"abt egress gate: request refused (only the local emulator is reachable)\n"
        handler.send_response(403)
        handler.send_header("Content-Type", "text/plain")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Connection", "close")
        handler.end_headers()
        if method != "HEAD":
            handler.wfile.write(body)
        handler.close_connection = True

    def _handle(self, handler: BaseHTTPRequestHandler) -> None:
        parts = urlsplit(handler.path)
        host = parts.netloc if parts.scheme == "http" else ""
        if not host or not self._allowed.match(host):
            self._refuse(handler, handler.command, handler.path)
            return
        length = int(handler.headers.get("Content-Length") or 0)
        body = handler.rfile.read(length) if length else None
        headers = {k: v for k, v in handler.headers.items() if k.lower() not in _HOP_HEADERS}
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        conn = http.client.HTTPConnection(self.target_host, self.target_port, timeout=120)
        try:
            conn.request(handler.command, path or "/", body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
        except OSError as exc:
            handler.send_error(502, f"emulator unreachable: {exc.__class__.__name__}")
            return
        finally:
            conn.close()
        with self._lock:
            self.forwarded += 1
        handler.send_response(resp.status, resp.reason)
        for k, v in resp.getheaders():
            if k.lower() not in _HOP_HEADERS and k.lower() != "content-length":
                handler.send_header(k, v)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        if handler.command != "HEAD":
            handler.wfile.write(data)
