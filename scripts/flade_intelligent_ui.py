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


#: Svaret den lokale hjælpermodel (`local_small_model.spoerg_et_ord`) får: ét ord.
HJAELPER_SVAR = "NEJ"


class FalskIntelligentUdbyder:
    """Ollama-kompatibel udbyder med et fast manuskript pr. forløb.

    To slags kald går gennem samme endpoint og tælles HVER FOR SIG:
    hovedmodellen (``MODEL``, streamet NDJSON medmindre ``stream`` er False) og
    den lokale hjælpermodel (``local_small_model``: ``stream=False``, ét
    JSON-objekt, ét ord tilbage). At lægge hjælperens kald i hovedmodellens
    optælling gjorde målingen af «ét modelkald pr. tryk» forkert.
    """

    def __init__(self) -> None:
        self.kald: list[dict[str, Any]] = []
        self.hjaelper_kald: list[dict[str, Any]] = []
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

            def _send_json(self, obj: dict) -> None:
                raa = (json.dumps(obj, ensure_ascii=False) + "\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raa)))
                self.end_headers()
                self.wfile.write(raa)
                self.wfile.flush()

            def do_GET(self) -> None:
                self._send("application/json", [{"models": [{"name": MODEL, "model": MODEL}]}])

            def do_POST(self) -> None:
                raa = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path != "/api/chat":
                    self.send_response(404)
                    self.end_headers()
                    return
                try:
                    krop = json.loads(raa)
                    if udbyder.er_hjaelper(krop):
                        udbyder.noter_hjaelper(krop)
                        self._send_json({
                            "model": str(krop.get("model") or ""), "done": True,
                            "done_reason": "stop",
                            "message": {"role": "assistant", "content": HJAELPER_SVAR},
                            "prompt_eval_count": 10, "eval_count": 1,
                        })
                        return
                    tekst, forsink = udbyder.manuskript(krop)
                    if krop.get("stream") is False:
                        self._send_json({
                            "model": MODEL, "done": True, "done_reason": "stop",
                            "message": {"role": "assistant", "content": tekst},
                            "prompt_eval_count": 10, "eval_count": 10,
                        })
                        return
                    linjer = [{"model": MODEL, "done": False,
                               "message": {"role": "assistant", "content": tekst}}]
                    linjer.append({"model": MODEL, "done": True, "done_reason": "stop",
                                   "message": {"role": "assistant", "content": ""},
                                   "prompt_eval_count": 10, "eval_count": 10})
                    self._send("application/x-ndjson", linjer, forsink)
                except (BrokenPipeError, ConnectionResetError):  # klienten lukkede selv
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def luk(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def er_hjaelper(self, krop: dict[str, Any]) -> bool:
        """Ethvert andet modelnavn end probe-modellen er den lokale hjælpermodel."""
        return str(krop.get("model") or "") != MODEL

    def noter_hjaelper(self, krop: dict[str, Any]) -> None:
        beskeder = krop.get("messages") or []
        brugere = [str(m.get("content") or "") for m in beskeder if m.get("role") == "user"]
        with self._laas:
            self.hjaelper_kald.append({
                "model": str(krop.get("model") or ""),
                "stream": krop.get("stream"),
                "format": "json",
                "svar": HJAELPER_SVAR,
                "uddrag": (brugere[-1] if brugere else "")[-200:],
                "ts": time.time(),
            })

    def manuskript(self, krop: dict[str, Any]) -> tuple[str, float]:
        """Svar-teksten for hovedmodellen — afgjort udelukkende ud fra beskeden."""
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
                              "uddrag": sidste[-200:], "ts": time.time(),
                              "model": str(krop.get("model") or ""),
                              "stream": krop.get("stream"),
                              "format": "json" if krop.get("stream") is False else "ndjson"})
        return tekst, forsink

    def antal(self, rolle: str, mode: str) -> int:
        return sum(1 for k in self.kald if k["rolle"] == rolle and k["mode"] == mode)

    def antal_hjaelper(self) -> int:
        return len(self.hjaelper_kald)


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


def seed_token_pilot(db: Path) -> None:
    """Tænd canonical_token_generation_pilot i den ISOLEREDE db (aldrig produktionen): legacy-tokens afvises, stemplede virker."""
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        con.execute(
            "INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
            ("canonical_token_generation_pilot", "true", datetime.now(timezone.utc).isoformat()),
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


#: Den server-skrevne fejlnotits. En vellykket korrektion må ikke efterlade
#: den. Klientens egen «Fladen kunne ikke tegnes» for den afviste FØRSTE blok
#: er ikke denne notits og må gerne stå.
_FORAELDET = (
    "Fladens visning kan ikke bekræftes",
    "Fladen kunne ikke tegnes i den tilsluttede klient",
)


def _epoch(iso: Any) -> float | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:  # Ugyldigt tidspunkt er manglende maaleevidens, aldrig et godt tidspunkt.
        return None


def seneste_run(db: Path, session_id: str) -> dict[str, Any] | None:
    """Den seneste visible_run for sessionen — til at måle kvitteringens timing."""
    con = sqlite3.connect(str(db), timeout=20)
    con.row_factory = sqlite3.Row
    try:
        rad = con.execute(
            "SELECT run_id, status, started_at, finished_at FROM visible_runs "
            "WHERE session_id = ? ORDER BY started_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        return dict(rad) if rad is not None else None
    except sqlite3.Error:  # En aeldre/ufuldstaendig maaledatabase kan ikke bevise run-timing.
        return None
    finally:
        con.close()


def vurder(maaling: dict[str, Any], db_tekst: dict[str, str],
           udbyder: FalskIntelligentUdbyder,
           run_info: dict[str, dict[str, Any] | None] | None = None,
           modes: tuple[str, ...] = ("chat", "kode"),
           ) -> list[tuple[bool, str, str]]:
    """Ren dom over de fire forløb i de valgte modes: (ok, navn, detalje)."""
    ud: list[tuple[bool, str, str]] = []
    for mode in modes:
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
        ud.append((udbyder.antal("flade", mode) == 1,
                   f"{pre}: præcis ét hovedmodelkald for fladen",
                   f"{udbyder.antal('flade', mode)} kald"))
        ud.append((udbyder.antal("valg", mode) == 2,
                   f"{pre}: præcis ét nyt modelkald pr. tryk (2 i alt)",
                   f"{udbyder.antal('valg', mode)} kald"))
        ud.append((VALG_SVAR in str(nyt_tryk.get("tekst") or ""),
                   f"{pre}: svaret efter nyt tryk er vist", ""))
        ud.append((not f.get("fejlLog"), f"{pre}: ingen side-/konsolfejl",
                   str(f.get("fejlLog"))[:200]))

        ff = maaling.get(f"{mode}-fejl") or {}
        ack = [a for a in (ff.get("ack") or []) if isinstance(a, dict)]
        fejl_live = ff.get("live") or {}
        fejl_reload = ff.get("reload") or {}
        tekst_fejl = str(fejl_live.get("tekst") or "")
        tekst_reload = str(fejl_reload.get("tekst") or "")
        pfe = f"ui[{mode}] renderfejl"
        ud.append((any(a.get("status") == 204 and a.get("outcome") == "render_failed" for a in ack),
                   f"{pfe}: render_failed-kvitteringen blev accepteret (204)", str(ack)[:240]))
        ud.append((udbyder.antal("fejlflade", mode) == 1,
                   f"{pfe}: præcis ét hovedmodelkald for den defekte flade",
                   f"{udbyder.antal('fejlflade', mode)} kald"))
        ud.append((udbyder.antal("korrektion", mode) == 1,
                   f"{pfe}: præcis én korrektionsrunde (ét hovedmodelkald)",
                   f"{udbyder.antal('korrektion', mode)} korrektioner"))
        ud.append((KORRIGERET in tekst_fejl and TOTAL in tekst_fejl,
                   f"{pfe}: den korrigerede flade blev tegnet med sine data",
                   tekst_fejl[-200:]))
        positiv = [a for a in ack if a.get("status") == 204 and a.get("outcome") == "rendered"]
        ud.append((bool(positiv), f"{pfe}: den positive render-kvittering blev accepteret (204)",
                   str(positiv)[:200]))
        run = (run_info or {}).get(f"{mode}-fejl") or {}
        finished = _epoch(run.get("finished_at"))
        foerste_positiv = min((float(a.get("ts") or 0.0) for a in positiv), default=None)
        ud.append((foerste_positiv is not None and finished is not None
                   and foerste_positiv < finished,
                   f"{pfe}: positiv kvittering accepteret før terminal levering",
                   f"ack={foerste_positiv} finished_at={finished}"))
        ud.append((not any(s in tekst_fejl or s in tekst_reload for s in _FORAELDET),
                   f"{pfe}: ingen forældet fejlnotits efter vellykket korrektion",
                   f"live={'ja' if any(s in tekst_fejl for s in _FORAELDET) else 'nej'} "
                   f"reload={'ja' if any(s in tekst_reload for s in _FORAELDET) else 'nej'}"))
        ud.append((_RAW_JSON not in tekst_fejl
                   and "```jarvis-ui" not in tekst_fejl,
                   f"{pfe}: ingen rå JSON vist", ""))
        ud.append((KORRIGERET in tekst_reload,
                   f"{pfe}: den korrigerede flade står der efter genindlæsning", ""))
        ud.append((not ff.get("fejlLog"), f"{pfe}: ingen side-/konsolfejl",
                   str(ff.get("fejlLog"))[:200]))

    ud.append((all(k.get("model") == MODEL for k in udbyder.kald),
               "ui: hovedmodellens optælling indeholder kun hovedmodellen",
               f"{len(udbyder.kald)} hovedmodelkald, {udbyder.antal_hjaelper()} hjælperkald"))
    ud.append((all(k.get("format") == "json" and k.get("svar") == HJAELPER_SVAR
                   for k in udbyder.hjaelper_kald),
               "ui: lokale hjælperkald fik ét JSON-objekt med JA/NEJ-svar",
               f"{udbyder.antal_hjaelper()} hjælperkald"))
    for mode in modes:
        ud.append((db_tekst.get(mode) is not None and TOTAL in str(db_tekst.get(mode) or ""),
                   f"ui[{mode}]: fladen er gemt i databasen",
                   str(db_tekst.get(mode) or "")[-160:]))
    return ud


def vurder_sen_kvittering(k: Any, maaling: dict[str, Any], run_info: dict[str, dict[str, Any] | None], modes: tuple[str, ...]) -> None:
    """Sen positiv kvittering (Q): `rendered` holdt tilbage i browseren, saa den rammer serveren EFTER runtime-terminal.

    Dommen (pr. ticket i DB, ikke pr. seneste run): kvitteringen fik 204, den kom efter TICKETENS runs `finished_at`, tickets
    `observation` er `rendered`/`interactive_ready`, og runnen er stadig terminal (turen er ikke genaabnet)."""
    for navn in modes:
        out = maaling.get(navn) or {}
        acks = [a for a in (out.get("senAck") or []) if isinstance(a, dict)]
        positive = [a for a in acks if a.get("outcome") in ("rendered", "interactive_ready")]
        k.sig(bool(positive) and all(a.get("status") == 204 for a in positive),
              f"sen[{navn}]: den forsinkede positive kvittering fik 204", str(positive)[:200])
        sid = ((run_info or {}).get(navn) or {}).get("session_id")
        con = sqlite3.connect(str(k.db), timeout=20)
        try:
            rows = con.execute(
                "SELECT t.run_id, t.observation, t.terminal, v.status, v.finished_at FROM flade_late_tickets t "
                "JOIN visible_runs v ON v.run_id = t.run_id WHERE t.session_id = (SELECT session_id FROM visible_runs ORDER BY started_at LIMIT 1) "
                "ORDER BY v.started_at").fetchall()
        except sqlite3.Error as exc:  # tabellen mangler = intet bevis
            rows = [("FEJL", str(exc), 0, "", "")]
        finally:
            con.close()
        forste = rows[0] if rows else None
        finished = _epoch(forste[4]) if forste else None
        k.sig(bool(positive) and finished is not None and min(a["ts"] for a in positive) > finished + 1,
              f"sen[{navn}]: kvitteringen ramte serveren EFTER den foerste turs runtime-terminal",
              f"ack={[a['ts'] for a in positive][:2]} finished_at={finished}")
        k.sig(bool(forste) and forste[1] in ("rendered", "interactive_ready") and forste[2] == 1,
              f"sen[{navn}]: ticketens observation er registreret som positiv paa en terminal ticket", str(rows)[:240])
        k.sig(bool(forste) and forste[3] in ("completed", "done"), f"sen[{navn}]: turen er uaendret terminal (ikke genaabnet)", str(forste)[:160])
