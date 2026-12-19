"""E2E-scenariet ``e2e`` — den autentificerede kæde gennem backend, model, SSE og klient.

Chat Mode og Code Mode i den RIGTIGE web-app (vite med proxy til den isolerede
API), med en falsk ollama-udbyder som model. Udbyderen er en HTTP-server, ikke
en monkeypatch: adapterne parser rigtig NDJSON, og hvert modelkald kan tælles
udefra uden at kende den interne kode.

Forløbet pr. mode: klienten sender en besked med markøren ``E2EPROBE`` →
API'et kalder udbyderen → svaret strømmer tilbage over SSE → klienten tegner
det → genindlæsning viser det gemte. Video og screenshots gemmes i
artefakt-mappen. Skriptet måler kun; dommen fældes i ``vurder``.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODEL = "probe-model:latest"
MARKOER = "E2EPROBE"
SVAR = "E2E-kæden virker: svaret kom gennem backend, model og SSE."


class FalskUdbyder:
    """Ollama-kompatibel udbyder: ét fast, streamet tekstsvar til markøren."""

    def __init__(self) -> None:
        self.kald: list[dict[str, Any]] = []
        self._laas = threading.Lock()
        udbyder = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: object) -> None:
                pass

            def _send(self, ctype: str, linjer: list[dict]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                for obj in linjer:
                    self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
                    self.wfile.flush()
                    time.sleep(0.02)

            def do_GET(self) -> None:
                self._send("application/json", [{"models": [{"name": MODEL, "model": MODEL}]}])

            def do_POST(self) -> None:
                raa = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path != "/api/chat":
                    self.send_response(404)
                    self.end_headers()
                    return
                try:
                    self._send("application/x-ndjson", udbyder.manuskript(json.loads(raa)))
                except (BrokenPipeError, ConnectionResetError):  # klienten lukkede selv
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def luk(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def manuskript(self, krop: dict[str, Any]) -> list[dict]:
        beskeder = krop.get("messages") or []
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        markeret = MARKOER in "\n".join(brugere)
        with self._laas:
            self.kald.append({"markeret": markeret,
                              "uddrag": (brugere[-1] if brugere else "")[-200:]})
        stykker = [SVAR[i:i + 7] for i in range(0, len(SVAR), 7)] if markeret else ["ok"]
        linjer = [{"model": MODEL, "done": False,
                   "message": {"role": "assistant", "content": s}} for s in stykker]
        linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "prompt_eval_count": 10, "eval_count": 10})
        return linjer

    def antal(self) -> int:
        """Hvor mange markerede modelkald udbyderen fik — én pr. tur."""
        return sum(1 for k in self.kald if k["markeret"])


def koer_browser(desk: Path, env: dict[str, str], log: Path) -> dict[str, Any]:
    res = subprocess.run(["node", str(desk / "proeve-e2e-browser.mjs")], cwd=str(desk),
                         env=env, capture_output=True, text=True, timeout=300)
    log.write_text((res.stdout or "") + "\n--- stderr ---\n" + (res.stderr or ""), encoding="utf-8")
    for linje in reversed((res.stdout or "").splitlines()):
        if linje.startswith("MAALING "):
            return json.loads(linje[len("MAALING "):])
    raise RuntimeError(f"browseren gav ingen måling (exit={res.returncode}): {res.stderr[-900:]}")


def vurder(maaling: dict[str, Any], db_tekst: dict[str, str], kald: int) -> list[tuple[bool, str, str]]:
    """Ren dom over begge modes: (ok, navn, detalje)."""
    ud: list[tuple[bool, str, str]] = []
    for navn in ("chat", "kode"):
        fase = maaling.get(navn) or {}
        live = str((fase.get("live") or {}).get("tekst") or "")
        reload_ = str((fase.get("reload") or {}).get("tekst") or "")
        ud.append((SVAR in live, f"e2e[{navn}]: svaret fra udbyderen står på skærmen (live)", live[-160:]))
        ud.append((SVAR in reload_, f"e2e[{navn}]: svaret står der efter genindlæsning", reload_[-160:]))
        ud.append((SVAR in db_tekst.get(navn, ""),
                   f"e2e[{navn}]: svaret er gemt i databasen", db_tekst.get(navn, "")[-160:]))
        sse = fase.get("sse") or []
        ud.append((200 in sse, f"e2e[{navn}]: SSE-strømmen svarede 200", str(sse)))
        ud.append((not fase.get("fejl") and not fase.get("fejlLog"),
                   f"e2e[{navn}]: ingen side-/konsolfejl", str(fase.get("fejl") or fase.get("fejlLog"))[:200]))
    kode = maaling.get("kode") or {}
    ud.append((int((kode.get("live") or {}).get("kodeflade") or 0) > 0,
               "e2e[kode]: Code Mode-fladen er den aktive",
               str((kode.get("live") or {}).get("kodeflade"))))
    ud.append((kald >= 2, "e2e: udbyderen fik mindst ét markøret kald pr. mode", f"{kald} kald"))
    return ud
