#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal read-only live server for the project board.

`--serve` binds 127.0.0.1 only, answers `GET /` (the board page) and
`GET /api/board` (a fresh snapshot rebuilt from disk on every request), and
refuses every other method with 405. Nothing is written to disk: no PID
file, no temp HTML, no cache — Ctrl+C (or SIGTERM) closes the socket in a
`finally`, so exit leaves zero residue.
"""

from __future__ import annotations

import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import FrameType
from typing import Any, Callable
from urllib.parse import urlsplit

from adapters.cli.board_html import render_board_html
from infra.paths import get_repo_root
from services.project_board import build_project_board

SnapshotBuilder = Callable[[], dict[str, Any]]


def _default_snapshot_builder(repo_root: Path) -> SnapshotBuilder:
    return lambda: build_project_board(repo_root)


class _ReadOnlyBoardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _make_handler(build_snapshot: SnapshotBuilder) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "cowork-flow-board/1"

        # Request logging would flood the foreground terminal the user is
        # watching; failures still surface through the response codes.
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send(self, status: int, content_type: str, body: bytes, *, allow: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if allow:
                self.send_header("Allow", allow)
            self.end_headers()
            self.wfile.write(body)

        def _forbidden_method(self) -> None:
            self._send(
                405,
                "text/plain; charset=utf-8",
                "405 只读看板：仅支持 GET\n".encode("utf-8"),
                allow="GET",
            )

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path in ("/", "/index.html"):
                html = render_board_html(build_snapshot(), live=True)
                self._send(200, "text/html; charset=utf-8", html.encode("utf-8"))
            elif path == "/api/board":
                payload = json.dumps(build_snapshot(), ensure_ascii=False, indent=2) + "\n"
                self._send(200, "application/json; charset=utf-8", payload.encode("utf-8"))
            else:
                self._send(404, "text/plain; charset=utf-8", b"404 not found")

        do_POST = _forbidden_method
        do_PUT = _forbidden_method
        do_DELETE = _forbidden_method
        do_PATCH = _forbidden_method

    return Handler


def create_board_server(
    repo_root: Path,
    *,
    port: int = 0,
    build_snapshot: SnapshotBuilder | None = None,
) -> ThreadingHTTPServer:
    """Create (but do not start) the read-only board server on 127.0.0.1."""
    root = Path(repo_root)
    builder = build_snapshot or _default_snapshot_builder(root)
    handler = _make_handler(builder)
    return _ReadOnlyBoardServer(("127.0.0.1", port), handler)


def serve_board(
    repo_root: Path,
    *,
    port: int = 0,
    open_browser: bool = True,
    opener: Callable[[str], Any] | None = None,
    stdout: Any = None,
    serve_forever: Callable[[ThreadingHTTPServer], None] | None = None,
) -> int:
    """Run the board server in the foreground until interrupted.

    `serve_forever` is injectable so tests can drive one or two requests
    and return without threads or signals. The `finally` closes the socket
    whether serving ends by interrupt, injected return, or error.
    """
    out = stdout if stdout is not None else sys.stdout
    server = create_board_server(repo_root, port=port)
    bound_host, bound_port = server.server_address[:2]
    url = f"http://{bound_host}:{bound_port}/"
    # flush=True keeps the URL visible immediately when stdout is a pipe.
    print(f"cowork-flow 看板: {url}", file=out, flush=True)
    print("按 Ctrl+C 停止。", file=out, flush=True)
    if open_browser:
        (opener or webbrowser.open)(url)
    try:
        if serve_forever is not None:
            serve_forever(server)
        else:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve_board(get_repo_root()))
