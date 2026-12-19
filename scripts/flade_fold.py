"""E2E-scenariet ``fold`` — Unified Round, Synthesis and Fold gennem den ægte kæde.

Måler det ejeren godkendte visuelle forløb (46-sekunders prototypen, seks
runder): arbejdsrunder før svaret, synteser mellem runderne, hovedfoldningen
når svaret leveres, flere sene runder EFTER hovedfoldningen, manuel udfoldning
og genindlæsning — i Chat Mode og Code Mode.

Udbyderen er en HTTP-server, ikke en monkeypatch: adapterne parser rigtig
NDJSON, og hvert modelkald kan tælles udefra. Skriptet måler kun; dommen
fældes i :func:`vurder`.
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
MARKOER = "FOLDPROBE"

#: Synteserne — de mellemregninger der skal være synlige i arbejdsgruppen.
SYNTESE_1 = "FOLDPROBE-syntese-et: jeg læser filen først."
SYNTESE_2 = "FOLDPROBE-syntese-to: nu har jeg tallene."
#: Det leverede svar — hovedfoldningen sker når dette er på skærmen.
SVAR = "FOLDPROBE-svar: her er resultatet af arbejdet."
#: Den sene runde EFTER hovedfoldningen.
SEN_RUNDE = "FOLDPROBE-sen-runde: jeg tjekker lige én ting mere."
SEN_SYNTESE = "FOLDPROBE-sen-syntese: det holdt."
SEN_SVAR = "FOLDPROBE-sen-svar: og det var alt."


def _stykker(tekst: str) -> list[str]:
    return [tekst[i:i + 7] for i in range(0, len(tekst), 7)]


class FalskFoldUdbyder:
    """Ollama-kompatibel udbyder: seks runder med værktøjskald og synteser.

    Runde 1: syntese + værktøjskald (read_file)
    Runde 2: syntese + værktøjskald (read_file)
    Runde 3: det leverede svar (hovedfoldningen)
    Runde 4: sen runde — syntese + værktøjskald EFTER hovedfoldningen
    Runde 5: sen syntese + værktøjskald
    Runde 6: sen afsluttende svar
    """

    def __init__(self, vaerktoejssti: str) -> None:
        self.vaerktoejssti = vaerktoejssti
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
                if self.path in ("/api/embeddings", "/api/embed"):
                    # Adapteren varmer værktøjs-embeddings op; uden svar 404'er den.
                    raa_j = json.dumps({"embedding": [0.0] * 8, "embeddings": [[0.0] * 8]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raa_j)))
                    self.end_headers()
                    self.wfile.write(raa_j)
                    return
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
        alt = "\n".join(str(m.get("content") or "") for m in beskeder)
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        sidste = brugere[-1] if brugere else ""
        har_svar = any(m.get("role") == "tool" for m in beskeder)
        antal_svar = sum(1 for m in beskeder if m.get("role") == "tool")

        rolle, stykker, vaerktoej = "baggrund", ["ok"], None
        if MARKOER in alt:
            if antal_svar == 0:
                rolle = "runde-1"
                stykker = _stykker(SYNTESE_1)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif antal_svar == 1:
                rolle = "runde-2"
                stykker = _stykker(SYNTESE_2)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif antal_svar == 2:
                rolle = "svar"
                stykker = _stykker(SVAR)
                # Svaret leveres MED et værktøjskald: ellers slutter turen her og de
                # sene runder (4-6) kan aldrig nås i samme tur.
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif antal_svar == 3:
                rolle = "sen-runde-1"
                stykker = _stykker(SEN_RUNDE)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            elif antal_svar == 4:
                rolle = "sen-runde-2"
                stykker = _stykker(SEN_SYNTESE)
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            else:
                rolle = "sen-svar"
                stykker = _stykker(SEN_SVAR)

        with self._laas:
            self.kald.append({"rolle": rolle, "uddrag": sidste[-200:],
                              "vaerktoejer": len(krop.get("tools") or []),
                              "ts": time.time()})

        linjer: list[dict] = [{"model": MODEL, "done": False,
                               "message": {"role": "assistant", "content": s}} for s in stykker]
        if vaerktoej:
            linjer.append({"model": MODEL, "done": False, "message": {
                "role": "assistant", "content": "", "tool_calls": vaerktoej}})
        linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "prompt_eval_count": 10, "eval_count": 10})
        return linjer

    def antal(self, rolle: str | None = None) -> int:
        """Antal modelkald — samlet, eller kun for én rolle."""
        return sum(1 for k in self.kald if rolle is None or k["rolle"] == rolle)


def koer_browser(desk: Path, env: dict[str, str], log: Path) -> dict[str, Any]:
    res = subprocess.run(["node", str(desk / "proeve-fold-browser.mjs")],
                         cwd=str(desk), env=env, capture_output=True, text=True, timeout=600)
    log.write_text((res.stdout or "") + "\n--- stderr ---\n" + (res.stderr or ""), encoding="utf-8")
    for linje in reversed((res.stdout or "").splitlines()):
        if linje.startswith("MAALING "):
            return json.loads(linje[len("MAALING "):])
    raise RuntimeError(f"browseren gav ingen måling (exit={res.returncode}): {res.stderr[-900:]}")


def vurder(maaling: dict[str, Any], kald: int) -> list[tuple[bool, str, str]]:
    """Ren dom over begge modes: (ok, navn, detalje)."""
    ud: list[tuple[bool, str, str]] = []
    for navn in ("chat", "kode"):
        fase = maaling.get(navn) or {}
        live = fase.get("live") or {}
        tekst = str(live.get("tekst") or "")
        ud.append((SVAR in tekst, f"fold[{navn}]: det leverede svar står på skærmen", tekst[-160:]))
        ud.append((SEN_SVAR in tekst, f"fold[{navn}]: den sene runde er også på skærmen", tekst[-160:]))
        ud.append((SYNTESE_1 in tekst or SYNTESE_2 in tekst,
                   f"fold[{navn}]: syntesen er synlig i arbejdsgruppen", tekst[-160:]))
        ud.append((int(live.get("foldGrupper") or 0) >= 1,
                   f"fold[{navn}]: der findes en foldet arbejdsgruppe", str(live.get("foldGrupper"))))
        ud.append((live.get("foldet") is True,
                   f"fold[{navn}]: hovedfoldningen er sket (data-aaben=false)", str(live.get("foldet"))))
        ud.append((int(live.get("aabneGrupper") or 0) >= 1,
                   f"fold[{navn}]: den sene runde står åben efter hovedfoldningen",
                   str(live.get("aabneGrupper"))))
        ud.append((not fase.get("fejl") and not fase.get("fejlLog"),
                   f"fold[{navn}]: ingen side-/konsolfejl",
                   str(fase.get("fejl") or fase.get("fejlLog"))[:200]))
        udfold = fase.get("udfold") or {}
        ud.append((udfold.get("aabenEfter") is True,
                   f"fold[{navn}]: manuel udfoldning åbner gruppen", str(udfold.get("aabenEfter"))))
        reload_ = fase.get("reload") or {}
        ud.append((SVAR in str(reload_.get("tekst") or ""),
                   f"fold[{navn}]: svaret står der efter genindlæsning",
                   str(reload_.get("tekst") or "")[-160:]))
        ud.append((SEN_SVAR in str(reload_.get("tekst") or ""),
                   f"fold[{navn}]: den sene runde står der efter genindlæsning",
                   str(reload_.get("tekst") or "")[-160:]))
    ud.append((kald >= 12, "fold: udbyderen fik seks runder pr. mode", f"{kald} kald"))
    return ud
