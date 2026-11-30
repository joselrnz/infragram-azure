"""The MCP server over HTTP: ``infragram-azure mcp --http``.

A client that cannot start a local process -- ChatGPT, a hosted agent --
reaches a server by URL. This is the protocol's Streamable HTTP transport in
its plain form: each JSON-RPC message is POSTed to one endpoint (``/mcp``)
and answered in the response body as ``application/json``; a notification
is answered ``202 Accepted``. The server opens no event stream of its own
(a GET is ``405``) and keeps no session: every message stands alone, as it
does over stdio.

It listens on 127.0.0.1 unless told otherwise, so only this machine reaches
it. Listening anywhere else needs a bearer token (``INFRAGRAM_MCP_TOKEN``),
and when one is set every request must carry it
(``Authorization: Bearer <token>``). A browser page on another site is
turned away by its ``Origin``, so a page the user visits cannot drive a
server listening on localhost. The tools write files and run diagram files
as Python in the work folder, so whoever can reach the URL can do that:
docs/install.md says what exposing it means.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

#: Where the server answers.
ENDPOINT = "/mcp"
#: The largest message taken: a diagram file's text fits many times over.
MAX_BODY = 16 * 1024 * 1024
#: The port it listens on unless told another.
DEFAULT_PORT = 8765

_calls = threading.Lock()


def is_loopback(host: str) -> bool:
    """Whether *host* names this machine only."""
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _origin_allowed(origin: str | None, token: str | None) -> bool:
    """A request with no Origin is not a browser page's; a page's is let in
    from this machine, or anywhere once a token guards the server (a page
    cannot send a token it does not know)."""
    if not origin or token:
        return True
    host = urlsplit(origin).hostname or ""
    return is_loopback(host)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "infragram-azure-mcp"
    token: str | None = None

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"{self.address_string()} {format % args}\n")

    def _send(self, status: int, body: Any = None, headers: dict[str, str] | None = None) -> None:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _refused(self) -> bool:
        """Answer and say so when the request is not to be served."""
        if urlsplit(self.path).path.rstrip("/") != ENDPOINT:
            self._send(404, {"error": f"not found; the MCP endpoint is {ENDPOINT}"})
            return True
        if not _origin_allowed(self.headers.get("Origin"), self.token):
            self._send(403, {"error": "this origin may not call the server"})
            return True
        if self.token:
            given = self.headers.get("Authorization", "")
            if not hmac.compare_digest(given.encode("utf-8"), f"Bearer {self.token}".encode()):
                self._send(
                    401, {"error": "a bearer token is needed"}, {"WWW-Authenticate": "Bearer"}
                )
                return True
        return False

    def do_POST(self) -> None:
        from .protocol import _answer, _error

        if self._refused():
            return
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            # each message is one JSON body of a known size; a streamed one
            # would otherwise read as empty and answer a misleading parse error
            # and close the connection: the chunks still on the way are not
            # a request of their own
            self.close_connection = True
            self._send(
                411,
                {"error": "send the message with a Content-Length, not chunked"},
                {"Connection": "close"},
            )
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self._send(413 if length > MAX_BODY else 400, {"error": "a message of a known size"})
            return
        raw = self.rfile.read(length)
        try:
            message = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._send(400, _error(None, -32700, "parse error"))
            return
        items = message if isinstance(message, list) else [message]
        if not items:
            self._send(400, _error(None, -32600, "an empty batch"))
            return
        answers = []
        for item in items:
            calls = isinstance(item, dict) and item.get("method") == "tools/call"
            # One tool call at a time: each runs a command in the work folder
            # and records what it wrote there.
            if calls:
                with _calls:
                    answer = _answer(item)
            else:
                answer = _answer(item)
            if answer is not None:
                answers.append(answer)
        if not answers:
            self._send(202)
        else:
            self._send(200, answers if isinstance(message, list) else answers[0])

    def do_GET(self) -> None:
        if not self._refused():
            self._send(
                405,
                {"error": "this server opens no event stream; POST messages"},
                {"Allow": "POST"},
            )

    def do_DELETE(self) -> None:
        if not self._refused():
            self._send(405, {"error": "this server keeps no session"}, {"Allow": "POST"})


class _Server(ThreadingHTTPServer):
    """The HTTP server, which fails on a port already taken. HTTPServer asks
    for SO_REUSEADDR, and on Windows that lets a second server bind a port
    another program listens on and never see a request: the client talks to
    the other program."""

    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(host: str, port: int, token: str | None) -> ThreadingHTTPServer:
    """The server, bound and not yet serving. Refuses a host other than this
    machine's without a token."""
    if not is_loopback(host) and not token:
        raise ValueError(
            f"listening on {host} lets other machines call the server, which writes files and "
            "runs diagram files as Python; set INFRAGRAM_MCP_TOKEN to a long random value "
            "first, or listen on 127.0.0.1"
        )
    handler = type("Handler", (_Handler,), {"token": token or None})
    server = _Server((host, port), handler)
    return server


def serve_http(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> int:
    """Serve over HTTP until interrupted."""
    from ..catalog.find import node_classes
    from .workdir import workdir

    token = os.environ.get("INFRAGRAM_MCP_TOKEN", "").strip() or None
    try:
        server = make_server(host, port, token)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(
            f"ERROR: cannot listen on {host}:{port}, which another program may hold ({error}); "
            "pass --port another",
            file=sys.stderr,
        )
        return 2
    threading.Thread(target=node_classes, name="infragram-find-index", daemon=True).start()
    bound_host, bound_port = str(server.server_address[0]), server.server_address[1]
    shown = f"[{bound_host}]" if ":" in str(bound_host) else bound_host
    print(
        f"SERVING  http://{shown}:{bound_port}{ENDPOINT} (Streamable HTTP"
        f"{', bearer token required' if token else ''}); work folder {workdir()}",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
