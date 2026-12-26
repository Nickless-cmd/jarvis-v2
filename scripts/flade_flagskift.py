"""Scenariet ``flagskift``: aktive koersler mens canonical_token_generation_pilot og legacy-iat-graensen skifter (isoleret API + falsk udbyder).

Ingen browser: selve kaeden maales paa HTTP-niveau med de samme headers/bodies som desk sender. For hver tokenklasse (stemplet, legacy) startes
en tur der producerer en flade; naar tilbuddet (`flade_ack_offer`) ankommer midt i turen, skifter flagene, og `rendered` sendes med SAMME token.
Skriptet maaler; dommen faeldes i :func:`vurder`.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PILOT = "canonical_token_generation_pilot"


def saet_pilot(db: Path, til: bool) -> None:
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        con.execute("INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    (PILOT, "true" if til else "false", datetime.now(timezone.utc).isoformat()))
        con.commit()
    finally:
        con.close()


def saet_flag(db: Path, noegle: str, til: bool = True) -> None:
    """Saet et runtime_state_kv-flag i den ISOLEREDE db (produktionen har fx flade_delivery_projection_v1 = true; harnessen skal ligne den)."""
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        con.execute("INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    (noegle, "true" if til else "false", datetime.now(timezone.utc).isoformat()))
        con.commit()
    finally:
        con.close()


def saet_graense(db: Path, epoch: int) -> None:
    """Hæv legacy-iat-graensen i den ISOLEREDE db (samme tabel/noegle som legacy_token_floor; raa SQL: harnessen importerer ikke runtimen)."""
    con = sqlite3.connect(str(db), timeout=20)
    try:
        con.execute("PRAGMA busy_timeout = 20000")
        con.execute("INSERT INTO runtime_state_kv (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    ("legacy_token_iat_floor", str(int(epoch)), datetime.now(timezone.utc).isoformat()))
        con.commit()
    finally:
        con.close()


def _post(url: str, token: str, krop: dict, timeout: float = 20.0) -> tuple[int, str]:
    req = urllib.request.Request(url, data=json.dumps(krop).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # 401/403/404 er MAALINGEN
        return exc.code, exc.read().decode("utf-8", "replace")
    except OSError as exc:  # ingen forbindelse er et maalbart udfald (status 0), ikke en fejl der skal kastes
        return 0, f"{type(exc).__name__}: {exc}"


def tur(api: str, token: str, session_id: str, besked: str, *, ved_tilbud: Callable[[dict], None], model: str) -> dict[str, Any]:
    """Aabn en tur og laes SSE til ende; kald ``ved_tilbud(offer)`` ved foerste flade_ack_offer (i laeserens traad)."""
    req = urllib.request.Request(
        f"{api}/chat/stream/v2", method="POST",
        data=json.dumps({"session_id": session_id, "message": besked, "selected_surface": None, "attachment_ids": [], "file_refs": [],
                         "project_id": None, "approval_mode": "ask", "surface": "desk", "thinking_mode": "think", "mode": "chat",
                         "workspace_kind": "", "workspace_root": "", "model": model, "provider_choice": "ollama", "plan_mode": False}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "text/event-stream",
                 "X-Jarvis-Render-Ack": "v1", "X-Jarvis-UI-Catalog": "1"})
    ud: dict[str, Any] = {"status": 0, "haendelser": [], "tilbud": None, "run_id": None, "fejl": None}
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            ud["status"] = r.status
            hn = None
            for raa in r:
                linje = raa.decode("utf-8", "replace").rstrip("\r\n")
                if linje.startswith("event:"):
                    hn = linje[6:].strip()
                elif linje.startswith("data:") and hn:
                    ud["haendelser"].append(hn)
                    if hn == "flade_ack_offer" and ud["tilbud"] is None:
                        try:
                            ud["tilbud"] = json.loads(linje[5:].strip())
                        except ValueError:
                            ud["tilbud"] = {}
                        ved_tilbud(ud["tilbud"])
    except urllib.error.HTTPError as exc:
        ud["status"], ud["fejl"] = exc.code, exc.read().decode("utf-8", "replace")[:200]
    except OSError as exc:
        ud["fejl"] = f"{type(exc).__name__}: {exc}"
    return ud


def ack_body(offer: dict, outcome: str) -> dict:
    return {k: offer.get(k) for k in ("session_id", "run_id", "connection_id", "surface_id", "revision", "nonce")} | {"outcome": outcome}


def maal(api: str, db: Path, token: str, session_id: str, *, besked: str, model: str, skift: Callable[[], None],
         tilbage: Callable[[], None]) -> dict[str, Any]:
    """Foer/efter-maaling for ét token: ack midt i turen med flagskift, og igen efter rollback."""
    m: dict[str, Any] = {}

    def ved_tilbud(offer: dict) -> None:
        skift()
        time.sleep(0.2)
        m["ack_midt_i_turen"] = _post(f"{api}/chat/render-ack", token, ack_body(offer, "rendered"))[0]
        m["ny_tur_naegtet_midt_i"] = _post(f"{api}/chat/sessions", token, {"title": "efter skift"})[0]

    ud = tur(api, token, session_id, besked, ved_tilbud=ved_tilbud, model=model)
    m["tur_status"], m["haendelser"], m["fejl"] = ud["status"], sorted(set(ud["haendelser"])), ud["fejl"]
    m["tilbud_modtaget"] = bool(ud["tilbud"])
    tilbage()
    time.sleep(0.2)
    if ud["tilbud"]:
        m["ack_efter_rollback"] = _post(f"{api}/chat/render-ack", token, ack_body(ud["tilbud"], "interactive_ready"))[0]
    m["sessionsliste_efter_rollback"] = _post(f"{api}/chat/sessions", token, {"title": "efter rollback"})[0]
    con = sqlite3.connect(str(db), timeout=20)
    try:
        rad = con.execute("SELECT status FROM visible_runs WHERE session_id = ? ORDER BY started_at DESC LIMIT 1", (session_id,)).fetchone()
        m["run_status"] = rad[0] if rad else None
        t = con.execute("SELECT observation FROM flade_late_tickets WHERE session_id = ?", (session_id,)).fetchall()
        m["ticket_observation"] = [x[0] for x in t]
    except sqlite3.Error as exc:
        m["db_fejl"] = str(exc)
    finally:
        con.close()
    return m


def vurder(m: dict[str, dict[str, Any]], *, graense_sat: bool) -> list[tuple[bool, str, str]]:
    """Forventningen følger arkitekturen: en allerede aabnet tur afsluttes; hvert NYT kald bedoemmes friskt mod flagene."""
    ud: list[tuple[bool, str, str]] = []
    for navn in ("stemplet", "legacy"):
        r = m.get(navn) or {}
        ud.append((r.get("tur_status") == 200 and r.get("tilbud_modtaget") is True, f"flagskift[{navn}]: turen startede og tilbuddet ankom", str(r)[:200]))
        ud.append((r.get("run_status") in ("completed", "done"), f"flagskift[{navn}]: turen blev afsluttet trods flagskift midt i", str(r.get("run_status"))))
    s, l = m.get("stemplet") or {}, m.get("legacy") or {}
    ud.append((s.get("ack_midt_i_turen") == 204 and s.get("ack_efter_rollback") in (200, 204, None),
               "flagskift[stemplet]: kvittering accepteres midt i turen med piloten TIL og efter rollback", f"{s.get('ack_midt_i_turen')}/{s.get('ack_efter_rollback')}"))
    ud.append((l.get("ack_midt_i_turen") == 401, "flagskift[legacy]: kvittering med legacy-token afvises (401) naar piloten taendes midt i turen",
               str(l.get("ack_midt_i_turen"))))
    ud.append((l.get("sessionsliste_efter_rollback") in ((401,) if graense_sat else (200, 201)),
               f"flagskift[legacy]: efter rollback er legacy-tokenet {'stadig doedt (graense sat)' if graense_sat else 'gyldigt igen (ingen graense)'}",
               str(l.get("sessionsliste_efter_rollback"))))
    ud.append((s.get("sessionsliste_efter_rollback") in (200, 201), "flagskift[stemplet]: nye kald virker efter rollback", str(s.get("sessionsliste_efter_rollback"))))
    return ud
