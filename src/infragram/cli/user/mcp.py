"""``infragram-azure mcp``: Infragram Azure's commands served to an MCP client.

The client starts it (the plugin's ``.mcp.json`` does, through ``uvx``); it
answers on stdout until the client closes stdin (:mod:`infragram.mcp`).
``--http`` serves the same over Streamable HTTP instead, for a client that
reaches a server by URL.
"""

from __future__ import annotations

import argparse
import os
import sys

__all__ = ["main"]


def main(argv: list[str] | None = None) -> int:
    from ...mcp.http_server import DEFAULT_PORT

    parser = argparse.ArgumentParser(
        prog="infragram-azure mcp",
        description="Serve Infragram Azure's commands to an MCP client: over stdio (JSON-RPC, one "
        "message a line), which the client starts, or over HTTP with --http. Run from a "
        "terminal without --http it waits for input.",
    )
    parser.add_argument(
        "--workdir",
        metavar="PATH",
        default=os.environ.get("INFRAGRAM_WORKDIR") or None,
        help="the folder relative paths are read against and files are written in (made when "
        "missing; default INFRAGRAM_WORKDIR, else the folder the server starts in)",
    )
    parser.add_argument(
        "--http",
        action="store_true",
        help="serve Streamable HTTP at http://HOST:PORT/mcp instead of stdio",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="with --http: the address to listen on (default 127.0.0.1, this machine only; any "
        "other needs INFRAGRAM_MCP_TOKEN)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"with --http: the port (default {DEFAULT_PORT})",
    )
    options = parser.parse_args(argv)
    from ...mcp import serve
    from ...mcp.workdir import set_workdir

    try:
        set_workdir(options.workdir)
    except OSError as error:
        print(f"ERROR: --workdir {options.workdir}: {error}", file=sys.stderr)
        return 2
    if options.http:
        from ...mcp.http_server import serve_http

        return serve_http(options.host, options.port)
    return serve()
