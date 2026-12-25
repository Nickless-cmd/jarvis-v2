#!/usr/bin/env python3
"""Afgrænset credential-binding for den hermetiske evaluering — kun DeepSeek.

Proxyen kører på værten, UDEN for bwrap. Sandboxen får en base_url der peger
hertil og en pladsholder-nøgle; den rigtige nøgle lægges på vej ud af proxyen.
Den rigtige nøgle findes derfor aldrig i sandboxen — ikke i filer, miljø,
prompt eller log.

Afgrænsning: ét upstream-host (api.deepseek.com) og én rute
(POST /v1/chat/completions). Nøglen læses gennem den eksisterende
auth-profil-mekanisme og logges aldrig.

Budget: antal kald, request-størrelse, samlet svarvolumen og loft over
``max_tokens`` pr. kald. Budgettet er hårdt: over grænsen afvises kaldet (429/413/400)
før noget sendes til upstream.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM_HOST = "api.deepseek.com"
ALLOWED_PATH = "/v1/chat/completions"

# Målt 25/12-2026: én tur brugte ~40 modelkald (costs-rækker for m01), så otte
# ture pr. arm ligger omkring 320. 1000 giver margin til én afgrænset smoke-kørsel.
MAX_REQUESTS = 1000
MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
# Runtime'ens eget loft for deepseek er DEEPSEEK_FOLLOWUP_MAX_TOKENS = 32 768.
# Et lavere eval-loft afviste hvert synligt kald med HTTP 400 (målt 25/12-2026).
MAX_OUTPUT_TOKENS = 32_768
MAX_TOTAL_TOKENS = 400_000

_USAGE_RE = re.compile(rb'"total_tokens"\s*:\s*(\d+)')


def _rigtig_noegle() -> str:
    """Læs den eksisterende DeepSeek-credential fra auth-profilen «default».

    Samme fillayout som ``get_provider_credentials`` bruger; læses fra
    værtskontoens hjem (pwd), ikke fra miljøets HOME.
    """
    import pwd

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    profil = home / ".jarvis-v2" / "auth" / "profiles" / "default" / "providers" / "deepseek"
    state = json.loads((profil / "state.json").read_text(encoding="utf-8"))
    cred_path = Path(str(state.get("credentials_path") or ""))
    if not cred_path.is_file():
        cred_path = profil / "credentials.json"
    creds = json.loads(cred_path.read_text(encoding="utf-8"))
    return str(creds.get("api_key") or "").strip()


class _Handler(BaseHTTPRequestHandler):
    server_version = "EvalProviderProxy/1"
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):  # noqa: A003 — kun metode, sti og status
        sys.stderr.write("eval-proxy: " + (fmt % args) + "\n")
        sys.stderr.flush()

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 — HTTP-metodenavn
        if self.path == "/_proxy/ready":
            self._json(
                200,
                {
                    "ready": bool(self.server.api_key),
                    "provider": "deepseek",
                    "upstream_host": UPSTREAM_HOST,
                    "port": self.server.server_address[1],
                    "attempt_id": self.server.attempt_id,
                    "budget": {
                        "requests": self.server.requests,
                        "max_requests": self.server.max_requests,
                        "total_tokens": self.server.total_tokens,
                        "max_total_tokens": MAX_TOTAL_TOKENS,
                        "max_output_tokens": MAX_OUTPUT_TOKENS,
                    },
                },
            )
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802 — HTTP-metodenavn
        if self.path.split("?")[0] != ALLOWED_PATH:
            self._json(404, {"error": "path not allowed"})
            return
        if not self.server.api_key:
            self._json(503, {"error": "upstream credential unavailable"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            self._json(413, {"error": "request body above eval budget"})
            return
        body = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):  # ugyldig JSON afvises før upstream
            self._json(400, {"error": "request body is not JSON"})
            return
        if isinstance(parsed, dict):
            mt = parsed.get("max_tokens")
            if isinstance(mt, int) and mt > MAX_OUTPUT_TOKENS:
                self._json(400, {"error": "max_tokens above eval budget"})
                return
        with self.server.budget_lock:
            if self.server.requests >= self.server.max_requests:
                self._json(429, {"error": "request budget exhausted"})
                return
            if self.server.total_tokens >= MAX_TOTAL_TOKENS:
                self._json(429, {"error": "token budget exhausted"})
                return
            self.server.requests += 1
        headers = {
            "Authorization": f"Bearer {self.server.api_key}",
            "Content-Type": self.headers.get("Content-Type") or "application/json",
            "Accept": self.headers.get("Accept") or "text/event-stream",
        }
        conn = http.client.HTTPSConnection(
            UPSTREAM_HOST, timeout=180, context=ssl.create_default_context()
        )
        try:
            conn.request("POST", ALLOWED_PATH, body=body, headers=headers)
            resp = conn.getresponse()
            self.send_response(resp.status)
            self.send_header("Content-Type", resp.getheader("Content-Type") or "text/event-stream")
            self.end_headers()
            sent = 0
            while True:
                # read1 returnerer så snart der er bytes — read(4096) ville vente
                # på 4096 bytes og dermed forvrænge TTFT-målingen gennem proxyen.
                chunk = resp.read1(4096)
                if not chunk:
                    break
                sent += len(chunk)
                if sent > MAX_RESPONSE_BYTES:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
                for m in _USAGE_RE.finditer(chunk):
                    with self.server.budget_lock:
                        self.server.total_tokens = max(
                            self.server.total_tokens, int(m.group(1))
                        )
        except Exception as exc:  # upstream-fejl returneres som 502 — nøglen nævnes aldrig
            self._json(502, {"error": f"upstream error: {type(exc).__name__}"})
        finally:
            conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--attempt-id", required=True)
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS)
    a = ap.parse_args(argv)
    key = _rigtig_noegle()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), _Handler)
    srv.api_key = key
    srv.attempt_id = a.attempt_id
    srv.max_requests = max(1, int(a.max_requests))
    srv.requests = 0
    srv.total_tokens = 0
    srv.budget_lock = threading.Lock()
    print(
        f"eval-provider-proxy: port={a.port} upstream={UPSTREAM_HOST} key_loaded={bool(key)} "
        f"max_requests={srv.max_requests}",
        file=sys.stderr,
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:  # normal stop — ingen fejl at skjule
        pass
    finally:
        srv.server_close()
    return 0 if key else 2


if __name__ == "__main__":
    raise SystemExit(main())
