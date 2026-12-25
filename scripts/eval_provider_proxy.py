#!/usr/bin/env python3
"""Afgrænset credential-binding for den hermetiske evaluering — kun DeepSeek.

Proxyen kører på værten, UDEN for bwrap. Sandboxen får en base_url der peger
hertil og en pladsholder-nøgle; den rigtige nøgle lægges på vej ud af proxyen.
Den rigtige nøgle findes derfor aldrig i sandboxen — ikke i filer, miljø,
prompt eller log.

Afgrænsning: ét upstream-host (api.deepseek.com) og én rute
(POST /v1/chat/completions). Nøglen læses gennem den eksisterende
auth-profil-mekanisme og logges aldrig.

Budget (målt 25/12-2026): en fuld smoke-kørsel på otte ture brugte 65 kald og
2,86 mio. tokens (baseline) samt 47 kald og 1,66 mio. tokens (behandling) —
i alt 112 kald, 4,46 mio. tokens og ca. 0,12 USD. Budgettet er derfor et
SAMLET loft pr. proxy: antal kald, summeret tokenforbrug (prompt+completion),
estimeret omkostning i USD samt loft over body-størrelse og max_tokens pr. kald.
Over grænsen afvises kaldet (429/413/400) før noget sendes til upstream.
"""
from __future__ import annotations

import argparse
import http.client
import json
import re
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM_HOST = "api.deepseek.com"
ALLOWED_PATH = "/v1/chat/completions"

# Samlet budget pr. proxy (én arm, otte ture): målt forbrug var 65/47 kald og
# 2,86/1,66 mio. tokens. Loftet er sat til ~4x kald og ~2x tokens.
MAX_REQUESTS = 250
MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_TOKENS = 32_768  # runtime'ens eget loft for deepseek (DEEPSEEK_FOLLOWUP_MAX_TOKENS)
MAX_TOTAL_TOKENS = 6_000_000  # SUM over kald (prompt + completion)
MAX_COST_USD = 0.30  # estimeret omkostning, målt forbrug var 0,069/0,049 USD pr. arm

# DeepSeek v4-flash priser pr. 1M tokens (samme tabel som
# core/services/cheap_provider_runtime_adapters._DEEPSEEK_PRICES_PER_M).
_PRICING = {"cache_hit": 0.0028, "cache_miss": 0.14, "output": 0.28}

_USAGE_FELTER = (
    "total_tokens",
    "prompt_tokens",
    "completion_tokens",
    "prompt_cache_hit_tokens",
    "prompt_cache_miss_tokens",
)


def _udtraek_usage(buf: bytes) -> dict[str, int]:
    """Læs usage-felter fra SSE-buffer; den sidste chunk bærer usage."""
    out: dict[str, int] = {}
    for felt in _USAGE_FELTER:
        m = re.search(rb'"' + felt.encode() + rb'"\s*:\s*(\d+)', buf)
        if m:
            out[felt] = int(m.group(1))
    return out


def _beregn_omkostning(usage: dict[str, int]) -> float:
    prompt = usage.get("prompt_tokens") or usage.get("total_tokens") or 0
    completion = usage.get("completion_tokens") or 0
    hit = usage.get("prompt_cache_hit_tokens") or 0
    miss = usage.get("prompt_cache_miss_tokens") or 0
    if hit == 0 and miss == 0:
        miss = prompt  # uden cache-split regnes al input som cache-miss
    return (
        hit * _PRICING["cache_hit"]
        + miss * _PRICING["cache_miss"]
        + completion * _PRICING["output"]
    ) / 1_000_000


def _rigtig_noegle() -> str:
    """Læs den eksisterende DeepSeek-credential fra auth-profilen «default».

    Samme fillayout som ``get_provider_credentials`` bruger; læses fra
    værtskontoens hjem (pwd), ikke fra miljøets HOME.
    """
    import os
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
                        "cost_usd": round(self.server.cost_usd, 6),
                        "max_cost_usd": MAX_COST_USD,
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
            if self.server.cost_usd >= MAX_COST_USD:
                self._json(429, {"error": "cost budget exhausted"})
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
        kald_usage: dict[str, int] = {}
        tail = b""
        # Fase-timing (monotone ure, ingen adfærdsændring): modtagelse →
        # upstream første byte → første SSE-delta → terminal. Korrelations-id
        # er proxyens eget kald-nummer, så en fasefordeling kan bindes til
        # præcis det kald der blev langsomt.
        t_modtag = time.monotonic()
        t_upstream = None
        t_foerste_delta = None
        kald_nr = self.server.requests
        try:
            conn.request("POST", ALLOWED_PATH, body=body, headers=headers)
            resp = conn.getresponse()
            t_upstream = time.monotonic()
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
                if t_foerste_delta is None:
                    t_foerste_delta = time.monotonic()
                sent += len(chunk)
                if sent > MAX_RESPONSE_BYTES:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
                # usage kan være delt over chunk-grænser: søg i et rullende vindue.
                tail = (tail + chunk)[-2048:]
                for felt, værdi in _udtraek_usage(tail).items():
                    kald_usage[felt] = max(kald_usage.get(felt, 0), værdi)
        except Exception as exc:  # upstream-fejl returneres som 502 — nøglen nævnes aldrig
            self._json(502, {"error": f"upstream error: {type(exc).__name__}"})
        finally:
            conn.close()
            t_slut = time.monotonic()
            if kald_usage:
                prompt = kald_usage.get("prompt_tokens") or kald_usage.get("total_tokens") or 0
                completion = kald_usage.get("completion_tokens") or 0
                with self.server.budget_lock:
                    self.server.total_tokens += prompt + completion
                    self.server.cost_usd += _beregn_omkostning(kald_usage)
            # Én linje pr. kald med fasefordelingen — kun tal, aldrig nøglen.
            sys.stderr.write(
                "eval-proxy-timing: "
                + json.dumps(
                    {
                        "kald": kald_nr,
                        "attempt_id": self.server.attempt_id,
                        "model": str(parsed.get("model") or "") if isinstance(parsed, dict) else "",
                        "t_wall": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "modtagelse_til_upstream_ms": round(
                            ((t_upstream or t_slut) - t_modtag) * 1000.0, 1
                        ),
                        "upstream_til_foerste_delta_ms": (
                            round((t_foerste_delta - t_upstream) * 1000.0, 1)
                            if t_upstream is not None and t_foerste_delta is not None
                            else None
                        ),
                        "foerste_delta_til_slut_ms": (
                            round((t_slut - t_foerste_delta) * 1000.0, 1)
                            if t_foerste_delta is not None
                            else None
                        ),
                        "total_ms": round((t_slut - t_modtag) * 1000.0, 1),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            sys.stderr.flush()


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
    srv.cost_usd = 0.0
    srv.budget_lock = threading.Lock()
    print(
        f"eval-provider-proxy: port={a.port} upstream={UPSTREAM_HOST} key_loaded={bool(key)} "
        f"max_requests={srv.max_requests} max_total_tokens={MAX_TOTAL_TOKENS} "
        f"max_cost_usd={MAX_COST_USD}",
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
