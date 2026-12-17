"""E2E-scenariet ``intelligent_ui`` — de fire Intelligent UI-forløb gennem den ægte kæde.

Isoleret API + falsk ollama-udbyder over HTTP + vite-webappen + rigtig Chromium.
Udbyderen er en HTTP-server, ikke en monkeypatch: hvert modelkald kan tælles
udefra, og manuskriptet afgør udelukkende ud fra beskeden den fik.

Fire forløb, hvert i Chat Mode og Code Mode:

1. **Flade med data og handling.** Modellen svarer med en ``jarvis-ui``-blok:
   en ``box`` med ``stats`` (data) og ``choices`` (handlinger). Fladen tegnes,
   data og knap er synlige.
2. **Handlingen når modellen.** Brugeren trykker på valget; klienten sender
   prompten som en ny besked, og udbyderen ser den i den næste modeltur.
3. **Renderfejl → korrektion inden turens afslutning.** Klienten afviser
   fladen (browseren efterligner en ældre renderer), sender ``render_failed``
   til ``/chat/render-ack``; serveren lægger ``render_feedback`` i den AKTIVE
   turs hale, modellen får den og leverer en rettet flade — stadig i samme tur.
4. **Genindlæsning og reconnect.** Efter reload og i en frisk browser-kontekst
   (ny forbindelse) står samme flade med samme identitet og samme svar; et nyt
   tryk giver præcis ét nyt modelkald.

Skriptet måler kun; dommen fældes i :func:`vurder`.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODEL = "probe-model:latest"
MARKOER = "UIPROBE"
FEJL_MARKOER = "UIPROBE-FEJL"
TOTAL = "UIPROBE-total"
VALG_SVAR = "Valget nåede modellen"
KORRIGERET = "Korrigeret flade"
_NOTAT = "Fladen kunne ikke tegnes"
_RAW_JSON = '"type":"stats"'


def _hegn(node: dict[str, Any]) -> str:
    return "```jarvis-ui\n" + json.dumps(node, ensure_ascii=False, separators=(",", ":")) + "\n```"


def _flade(mode: str) -> str:
    """Interaktiv flade: data (stats) + handling (choices)."""
    return _hegn({
        "type": "box",
        "title": f"{MARKOER} flade",
        "children": [
            {"type": "stats", "title": f"{MARKOER} data",
             "items": [{"label": TOTAL, "value": "42"}]},
            {"type": "choices", "title": f"{MARKOER} valg",
             "options": [{"label": "Vælg rød", "prompt": f"{MARKOER}-VALG {mode} rød"}]},
        ],
    })


def _defekt_flade() -> str:
    """Den flade browseren med vilje afviser (ældre renderer)."""
    return _hegn({"type": "stats", "title": f"{MARKOER} data",
                  "items": [{"label": TOTAL, "value": "42"}]})


def _korrektion() -> str:
    """Den rettede flade: samme fakta, en node rendereren accepterer."""
    return _hegn({"type": "callout", "title": KORRIGERET,
                  "body": f"{TOTAL}: 42", "tone": "success"})


def _mode_af(tekst: str) -> str:
    if f"{FEJL_MARKOER} kode" in tekst or f"{MARKOER} kode" in tekst or f"{MARKOER}-VALG kode" in tekst:
        return "kode"
    if f"{FEJL_MARKOER} chat" in tekst or f"{MARKOER} chat" in tekst or f"{MARKOER}-VALG chat" in tekst:
        return "chat"
    return ""


class FalskIntelligentUdbyder:
    """Ollama-kompatibel udbyder med et fast manuskript pr. forløb."""

    def __init__(self) -> None:
        self.kald: list[dict[str, Any]] = []
        self._laas = threading.Lock()
        udbyder = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a: object) -> None:
                pass

            def _send(self, ctype: str, linjer: list[dict], forsink: float = 0.0) -> None:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                for indeks, obj in enumerate(linjer):
                    if indeks == len(linjer) - 1 and forsink:
                        time.sleep(forsink)
                    self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
                    self.wfile.flush()
                    if indeks < len(linjer) - 1:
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
                    linjer, forsink = udbyder.manuskript(json.loads(raa))
                    self._send("application/x-ndjson", linjer, forsink)
                except (BrokenPipeError, ConnectionResetError):  # klienten lukkede selv
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def luk(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def manuskript(self, krop: dict[str, Any]) -> tuple[list[dict], float]:
        beskeder = krop.get("messages") or []
        alt = "\n".join(str(m.get("content") or "") for m in beskeder)
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        sidste = brugere[-1] if brugere else ""
        mode = _mode_af(sidste)
        rolle, tekst, forsink = "baggrund", "ok", 0.0
        if "render_feedback" in alt:
            rolle, tekst = "korrektion", "Jeg har rettet fladen.\n\n" + _korrektion()
        elif "[fra valgkort]" in sidste:
            rolle = "valg"
            valg = sidste.split("[fra valgkort]", 1)[1].strip()
            tekst = f"{VALG_SVAR}: {valg}."
        elif FEJL_MARKOER in sidste:
            rolle, tekst, forsink = "fejlflade", "Her er tallene.\n\n" + _defekt_flade(), 3.0
        elif MARKOER in sidste:
            rolle, tekst = "flade", "Her er fladen.\n\n" + _flade(mode or "chat")
        with self._laas:
            self.kald.append({"rolle": rolle, "mode": mode,
                              "uddrag": sidste[-200:], "ts": time.time()})
        linjer = [{"model": MODEL, "done": False,
                   "message": {"role": "assistant", "content": tekst}}]
        linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                       "message": {"role": "assistant", "content": ""},
                       "prompt_eval_count": 10, "eval_count": 10})
        return linjer, forsink

    def antal(self, rolle: str, mode: str) -> int:
        return sum(1 for k in self.kald if k["rolle"] == rolle and k["mode"] == mode)


def seed_render_ack_pilot(db: Path) -> None:
    """Tænd render-ack-piloten i den ISOLEREDE db (efter API'et har lavet skemaet).

    Uden flaget sender serveren ingen ``flade_ack_offer``, og så findes der
    ingen kvitteringsvej at måle. Flaget sættes kun her — aldrig i produktionen.
    """
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        con.execute(
            "INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
            ("flade_render_ack_pilot", "true", datetime.now(timezone.utc).isoformat()),
        )
        con.commit()
    finally:
        con.close()


def seed_probe_account(db: Path) -> None:
    """Opret konto-raekken bag tokenets principal i den ISOLEREDE db.

    ``capture_generation`` joiner chat_sessions mod users paa owner_user_id og
    workspace. Harnessen skriver users.json (legacy-identitet), men den
    kanoniske konto bor i users-tabellen — uden raekken findes ingen ejer at
    binde til, og render-ack-gaten afviser med grunden «generation».
    """
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        now = datetime.now(timezone.utc).isoformat()
        con.execute(
            "INSERT OR IGNORE INTO users (user_id, email_hash, email_enc, name, role, workspace, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("probe-owner", "probe-owner@probe.local", b"", "Probe Owner", "owner", "bjorn", now, now),
        )
        con.commit()
    finally:
        con.close()


def probe_enabled(api: str, token: str) -> tuple[int, str]:
    """Mål enabled() i den KØRENDE API-proces gennem den offentlige rute.

    POST /chat/render-ack med en tom krop: ruten svarer 404 når piloten er
    slukket, og 400 når den er tændt (kroppen er ugyldig). Det måler flaget i
    API-processen — adskilt fra klientens header og fra browserens request.
    """
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        f"{api}/chat/render-ack",
        data=b"{}",
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as svar:
            return svar.status, svar.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # 404/400 er målingen af flaget, ikke en fejl
        return exc.code, exc.read().decode("utf-8", "replace")
    except OSError as exc:  # ingen forbindelse: meld 0 så kaldet kan skelnes fra et HTTP-svar
        return 0, f"{type(exc).__name__}: {exc}"


def koer_browser(desk: Path, env: dict[str, str], log: Path) -> dict[str, Any]:
    res = subprocess.run(["node", str(desk / "proeve-intelligent-ui-browser.mjs")],
                         cwd=str(desk), env=env, capture_output=True, text=True, timeout=600)
    log.write_text((res.stdout or "") + "\n--- stderr ---\n" + (res.stderr or ""), encoding="utf-8")
    for linje in reversed((res.stdout or "").splitlines()):
        if linje.startswith("MAALING "):
            return json.loads(linje[len("MAALING "):])
    raise RuntimeError(f"browseren gav ingen måling (exit={res.returncode}): {res.stderr[-900:]}")


def vurder(maaling: dict[str, Any], db_tekst: dict[str, str],
           udbyder: FalskIntelligentUdbyder) -> list[tuple[bool, str, str]]:
    """Ren dom over de fire forløb i begge modes: (ok, navn, detalje)."""
    ud: list[tuple[bool, str, str]] = []
    for mode in ("chat", "kode"):
        f = maaling.get(mode) or {}
        live = f.get("live") or {}
        efter_valg = f.get("efterValg") or {}
        reload_ = f.get("reload") or {}
        reconnect = f.get("reconnect") or {}
        nyt_tryk = f.get("nytTryk") or {}
        pre = f"ui[{mode}]"
        tekst_live = str(live.get("tekst") or "")
        ud.append((TOTAL in tekst_live and int(live.get("flader") or 0) >= 1,
                   f"{pre}: fladen er tegnet med data",
                   f"flader={live.get('flader')}"))
        ud.append((int(live.get("knap") or 0) >= 1, f"{pre}: handlingen (knappen) er synlig",
                   str(live.get("knap"))))
        ud.append((VALG_SVAR in str(efter_valg.get("tekst") or "")
                   and udbyder.antal("valg", mode) >= 1,
                   f"{pre}: valget nåede modellen og svaret kom tilbage",
                   f"kald={udbyder.antal('valg', mode)}"))
        ud.append((VALG_SVAR in str(reload_.get("tekst") or "")
                   and TOTAL in str(reload_.get("tekst") or ""),
                   f"{pre}: svaret og fladen står der efter genindlæsning", ""))
        ud.append((bool(live.get("noder")) and reload_.get("noder") == live.get("noder"),
                   f"{pre}: fladen har samme identitet efter genindlæsning",
                   str(reload_.get("noder"))[:160]))
        ud.append((TOTAL in str(reconnect.get("tekst") or "")
                   and VALG_SVAR in str(reconnect.get("tekst") or ""),
                   f"{pre}: reconnect (ny forbindelse) viser samme flade og svar", ""))
        ud.append((udbyder.antal("valg", mode) == 2,
                   f"{pre}: præcis ét nyt modelkald pr. tryk (2 i alt)",
                   f"{udbyder.antal('valg', mode)} kald"))
        ud.append((VALG_SVAR in str(nyt_tryk.get("tekst") or ""),
                   f"{pre}: svaret efter nyt tryk er vist", ""))
        ud.append((not f.get("fejlLog"), f"{pre}: ingen side-/konsolfejl",
                   str(f.get("fejlLog"))[:200]))

        ff = maaling.get(f"{mode}-fejl") or {}
        ack = ff.get("ack") or []
        fejl_live = ff.get("live") or {}
        fejl_reload = ff.get("reload") or {}
        pfe = f"ui[{mode}] renderfejl"
        ud.append((204 in ack, f"{pfe}: render_failed-kvitteringen blev accepteret (204)",
                   str(ack)))
        ud.append((udbyder.antal("korrektion", mode) >= 1,
                   f"{pfe}: modellen fik render_feedback inden turens afslutning",
                   f"{udbyder.antal('korrektion', mode)} korrektioner"))
        ud.append((KORRIGERET in str(fejl_live.get("tekst") or ""),
                   f"{pfe}: den korrigerede flade blev tegnet",
                   str(fejl_live.get("tekst") or "")[-160:]))
        ud.append((_NOTAT in str(fejl_live.get("tekst") or ""),
                   f"{pfe}: brugeren så den aktive fejlnotits", ""))
        ud.append((_RAW_JSON not in str(fejl_live.get("tekst") or "")
                   and "```jarvis-ui" not in str(fejl_live.get("tekst") or ""),
                   f"{pfe}: ingen rå JSON vist", ""))
        ud.append((KORRIGERET in str(fejl_reload.get("tekst") or ""),
                   f"{pfe}: den korrigerede flade står der efter genindlæsning", ""))
        ud.append((not ff.get("fejlLog"), f"{pfe}: ingen side-/konsolfejl",
                   str(ff.get("fejlLog"))[:200]))

    for mode in ("chat", "kode"):
        ud.append((db_tekst.get(mode) is not None and TOTAL in str(db_tekst.get(mode) or ""),
                   f"ui[{mode}]: fladen er gemt i databasen",
                   str(db_tekst.get(mode) or "")[-160:]))
    return ud
