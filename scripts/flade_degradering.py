"""E2E-scenariet ``degradering`` — hændelsen 16/12-2026 kl. 12:27.

En modelgenereret tabel-flade blev degraderet fordi blokken manglede ``type``.
Her afspilles forløbet gennem den rigtige kæde: en falsk ollama-udbyder →
den isolerede API → den rigtige klient i en browser → databasen → reload.

Udbyderen er en HTTP-server, ikke en monkeypatch: adapterne parser rigtig
NDJSON, og ETHVERT ekstra modelkald (reparationen) kan tælles udefra uden at
kende rettelsens interne navne.

Scenariet måler den nuværende kontrakt: en tabel der KUN mangler ``type``
repareres mekanisk uden modelkald. Kan den ikke det (her: forkert feltnavn),
sker der præcis ét reparationskald, og fejler det, vises en sandfærdig
fallback. Den historiske adfærd før reparationen er ikke en gyldig accept.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODEL = "probe-model:latest"
MARKOER = "en flade kunne ikke vises"
#: (nøgle, markør i brugerbeskeden, titel i tabellen)
TILFAELDE = (
    ("ok", "DEGPROBE-REPARERBAR", "Degraderingsprøve Alfa"),
    ("fejl", "DEGPROBE-UREPARERBAR", "Degraderingsprøve Beta"),
)
_INDLEDNING = "Her er tallene.\n\n"
_AFSLUTNING = "\n\nDet var oversigten."


def _tabel(titel: str, *, med_type: bool) -> str:
    data: dict[str, Any] = {"type": "table"} if med_type else {}
    # Beta-tabellen har desuden forkert feltnavn: den kan ikke repareres mekanisk.
    kolonner = "kolonner" if not med_type and titel == TILFAELDE[1][2] else "columns"
    data.update({"title": titel, kolonner: ["Navn", "Antal"],
                 "rows": [["Celle-æble", 41], ["Celle-pære", 17]]})
    return "```jarvis-ui\n" + json.dumps(data, ensure_ascii=False) + "\n```"


def _svar(titel: str, *, med_type: bool) -> str:
    return _INDLEDNING + _tabel(titel, med_type=med_type) + _AFSLUTNING


class FalskUdbyder:
    """Ollama-kompatibel udbyder med et fast manuskript pr. tilfælde."""

    def __init__(self, vaerktoejssti: str) -> None:
        self.vaerktoejssti = vaerktoejssti
        self.kald: list[dict[str, Any]] = []
        self._givet: dict[str, set[str]] = {k: set() for k, _, _ in TILFAELDE}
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
                    time.sleep(0.02)  # hver linje skal ankomme for sig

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
        alt = "\n".join(str(m.get("content") or "") for m in beskeder)
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        bruger_alt = "\n".join(brugere)
        # Hver sag har egen session; baggrundsprompter kan citere begge, så den
        # SENESTE omtale vinder.
        noegle, markoer, titel = max(
            TILFAELDE, key=lambda t: max(alt.rfind(t[1]), alt.rfind(t[2])))
        rolle, stykker, vaerktoej = "baggrund", ["ok"], None
        with self._laas:
            givet = self._givet[noegle]
            har_svar = any(m.get("role") == "tool" for m in beskeder)
            # Reparation = et kald EFTER den defekte tabel, som bærer den med sig.
            if "tabel" in givet and titel in alt and '"type": "table"' not in alt:
                rolle = "reparation"
                stykker = [_svar(titel, med_type=True) if noegle == "ok"
                           else "Det kan jeg ikke rette."]
            elif "vaerktoej" in givet and "tabel" not in givet and har_svar and markoer in alt:
                rolle = "followup"
                givet.add("tabel")
                tekst = _svar(titel, med_type=False)
                stykker = [tekst[i:i + 7] for i in range(0, len(tekst), 7)]
            elif "vaerktoej" not in givet and krop.get("tools") and markoer in bruger_alt:
                rolle = "foerste"
                givet.add("vaerktoej")
                stykker = []
                vaerktoej = [{"function": {"name": "read_file",
                                           "arguments": {"path": self.vaerktoejssti}}}]
            self.kald.append({
                "sag": noegle if markoer in alt or titel in alt else "",
                "rolle": rolle, "stykker": len(stykker),
                "vaerktoejer": len(krop.get("tools") or []),
                "uddrag": (brugere[-1] if brugere else "")[-200:]})
        linjer: list[dict] = [{"model": MODEL, "done": False,
                               "message": {"role": "assistant", "content": s}} for s in stykker]
        if vaerktoej:
            linjer.append({"model": MODEL, "done": False, "message": {
                "role": "assistant", "content": "", "tool_calls": vaerktoej}})
        linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "prompt_eval_count": 10, "eval_count": 10})
        return linjer

    def antal(self, sag: str, rolle: str) -> int:
        return sum(1 for k in self.kald if k["sag"] == sag and k["rolle"] == rolle)


def konfigurer_home(home: Path, udbyder_url: str) -> None:
    """Peg den ISOLEREDE runtime på den falske udbyder."""
    cfg = home / ".jarvis-v2" / "config"
    sti = cfg / "runtime.json"
    data = json.loads(sti.read_text(encoding="utf-8"))
    data.update(visible_model_provider="ollama", visible_model_name=MODEL, visible_auth_profile="")
    sti.write_text(json.dumps(data, indent=2), encoding="utf-8")
    (cfg / "provider_router.json").write_text(json.dumps({
        "providers": [{"provider": "ollama", "base_url": udbyder_url, "auth_mode": "none",
                       "enabled": True}],
        "models": [],
    }, indent=2), encoding="utf-8")


def gemte_svar(db: Path, session_id: str) -> str:
    """Assistent-beskederne (tekst og tekstblokke) direkte fra den isolerede db."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=15)
    try:
        raekker = con.execute(
            "SELECT content, content_json FROM chat_messages "
            "WHERE session_id = ? AND role = 'assistant' ORDER BY id", (session_id,),
        ).fetchall()
    finally:
        con.close()
    ud: list[str] = []
    for content, blokke in raekker:
        ud.append(str(content or ""))
        ud += [str(b.get("text") or "") for b in json.loads(blokke or "[]")
               if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(ud)


def vurder(noegle: str, maaling: dict[str, Any], db_tekst: str,
           reparationer: int) -> list[tuple[bool, str, str]]:
    """Ren dom over ét tilfælde: (ok, navn, detalje)."""
    tabel_ventet = noegle == "ok"
    ud: list[tuple[bool, str, str]] = []
    for fase_navn, fase_noegle in (("skærm", "live"), ("reload", "reload")):
        fase = maaling.get(fase_noegle) or {}
        tekst, tabeller = str(fase.get("tekst") or ""), fase.get("tabeller")
        if tabel_ventet:
            ud.append((tabeller == 1 and "Celle-æble" in tekst,
                       f"{fase_navn}: præcis én gyldig tabel", f"tabeller={tabeller}"))
            ud.append((MARKOER not in tekst, f"{fase_navn}: ingen degraderingsmarkør", ""))
        else:
            ud.append((MARKOER in tekst, f"{fase_navn}: markøren vises", tekst[-160:]))
            ud.append((tabeller == 0, f"{fase_navn}: ingen tabel", f"tabeller={tabeller}"))
        ud.append(('"columns"' not in tekst and "```jarvis-ui" not in tekst,
                   f"{fase_navn}: ingen rå JSON", ""))
        ud.append(("Det var oversigten." in tekst, f"{fase_navn}: prosaen er bevaret", ""))
    ud.append((not maaling.get("raa_undervejs"), "streaming: rå JSON aldrig synlig",
               str(maaling.get("raa_undervejs") or "")[:120]))
    if tabel_ventet:
        ud.append(('"type":"table"' in db_tekst.replace(" ", "") and MARKOER not in db_tekst,
                   "database: den reparerede tabel er gemt", db_tekst[:200]))
    else:
        ud.append((MARKOER in db_tekst and '"columns"' not in db_tekst,
                   "database: markøren er gemt, ingen rå JSON", db_tekst[:200]))
    ventet = 0 if tabel_ventet else 1
    ud.append((reparationer == ventet, f"præcis {ventet} reparationskald", f"{reparationer} kald"))
    return ud


def koer_browser(desk: Path, env: dict[str, str], log: Path) -> dict[str, Any]:
    res = subprocess.run(["node", str(desk / "proeve-degradering-browser.mjs")], cwd=str(desk),
                         env=env, capture_output=True, text=True, timeout=240)
    log.write_text((res.stdout or "") + "\n--- stderr ---\n" + (res.stderr or ""), encoding="utf-8")
    for linje in reversed((res.stdout or "").splitlines()):
        if linje.startswith("MAALING "):
            return json.loads(linje[len("MAALING "):])
    raise RuntimeError(f"browseren gav ingen måling (exit={res.returncode}): {res.stderr[-900:]}")
