"""Tiny HTTP API on the stdlib (no framework): the hook n8n, Zapier or a web form calls.

    GET  /health                       -> {"ok": true, "client": ...}
    POST /lead {email, name, company_domain?, message?}  -> triage result JSON
    POST /run  {client?, dry_run?, limit?, use_llm?}     -> batch summary JSON
    POST /outcome {domain, stage, note?, client?}        -> {"ok": true, "domain", "stage"}

Binds 127.0.0.1 only. Safety: requests can only go live if the server was started with --live;
otherwise dry_run is forced to true whatever the body says. One batch runs at a time (409 if busy).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from gtm_kit.core import db
from gtm_kit.core.config import load_client
from gtm_kit.feedback import outcomes
from gtm_kit.inbound.triage import process_lead
from gtm_kit.pipeline import run_batch

log = logging.getLogger("server")
_run_lock = threading.Lock()


def _pick(body: dict, default_client: str) -> str:
    """The client named in a request body: a plain config name only (never a file path over HTTP)."""
    if not body.get("client"):
        return default_client
    name = str(body["client"])
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError(f"invalid client name {name!r}")
    return name


def make_handler(default_client: str, allow_live: bool, root=None, data_root=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

        def _send(self, code: int, body: dict) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n == 0:
                return {}
            obj = json.loads(self.rfile.read(n).decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("body must be a JSON object")
            return obj

        def _dry(self, body: dict) -> bool:
            return True if not allow_live else bool(body.get("dry_run", True))

        def _outcome(self, body: dict) -> None:
            """Log one outcome (a CRM deal-stage webhook or n8n can call this). 400 on a bad stage."""
            cfg = load_client(_pick(body, default_client), root=root, data_root=data_root)
            conn = db.connect(cfg.db_path)
            try:
                row = outcomes.log_outcome(conn, str(body.get("domain") or ""), str(body.get("stage") or ""),
                                           str(body.get("note") or ""), source=str(body.get("source") or "http"))
            except ValueError as e:
                return self._send(400, {"ok": False, "error": str(e)})
            finally:
                conn.close()
            self._send(200, {"ok": True, "domain": row["domain"], "stage": row["stage"]})

        def do_GET(self):
            if self.path.rstrip("/") == "/health":
                return self._send(200, {"ok": True, "client": default_client, "live_allowed": allow_live})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            try:
                body = self._body()
            except (ValueError, UnicodeDecodeError) as e:
                return self._send(400, {"error": f"invalid JSON body: {e}"})
            path = self.path.rstrip("/")
            try:
                if path == "/lead":
                    res = process_lead(_pick(body, default_client), body, dry_run=self._dry(body),
                                       use_llm=bool(body.get("use_llm", True)), root=root, data_root=data_root)
                    return self._send(200, res)
                if path == "/outcome":
                    return self._outcome(body)
                if path == "/run":
                    if not _run_lock.acquire(blocking=False):
                        return self._send(409, {"error": "a batch run is already in progress"})
                    try:
                        limit = body.get("limit")
                        res = run_batch(_pick(body, default_client), dry_run=self._dry(body),
                                        limit=int(limit) if limit else None,
                                        use_llm=bool(body.get("use_llm", True)), root=root, data_root=data_root)
                    finally:
                        _run_lock.release()
                    return self._send(200, res)
            except Exception as e:  # config errors, bad client name, anything else: report, keep serving
                log.exception("request failed")
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})
            self._send(404, {"error": "not found"})

    return Handler


def serve(client: str, allow_live: bool = False, port: int | None = None, root=None, data_root=None) -> None:
    port = port or int(os.environ.get("PORT", "8787"))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(client, allow_live, root, data_root))
    log.info("serving client=%s on http://127.0.0.1:%d (live allowed: %s)", client, port, allow_live)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
