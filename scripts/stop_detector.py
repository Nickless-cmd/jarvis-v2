#!/usr/bin/env python3
"""Detektor for ture der slutter med et spørgsmål i stedet for et værktøjskald.

Baggrund (23/12-2026): Bjørn spurgte hvorfor jeg «stopper hele tiden».
Målt i chat-63e67f8c samme dag: 83 ture, 18 sluttede med et «?» uden at et
værktøjskald fulgte efter. Centralen kunne ikke se dem — `cutoff_detector`
leder efter ture UDEN assistent-svar, og springer enhver tur over der svarede
(`if last["role"] == "assistant": continue`). En tur der svarede med et
spørgsmål i stedet for at handle har et svar og er derfor usynlig.

Denne detektor skriver dem til `central_incidents` som en EGEN nerve
(`stopped_with_question`), så mønstret bliver synligt i Centralen.

Betingelsen er præcis og smal (Bjørns ord):
  1. Den SIDSTE assistent-besked i turen slutter med «?» (efter trim).
  2. Intet værktøjskald fulgte efter den besked i samme tur.
  3. Turen er lukket: enten er der kommet en ny user-besked efter den, eller
     der er gået STALE_SECONDS siden svaret (så et værktøjskald der er på vej
     ikke fanges som et stop).

Den brede heuristik («sig til», «næste skridt», «skal jeg») ville fange 65 af
83 ture i dag — for meget støj til at være en vagt. Spørgsmålstegnet er det
Bjørn spurgte om.

Brug:
    python scripts/stop_detector.py
    JARVIS_STOP_DB=/tmp/kopi.db python scripts/stop_detector.py
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from scripts.cutoff_detector import _Seen, til_utc

DB = os.environ.get("JARVIS_STOP_DB") or os.path.expanduser("~/.jarvis-v2/state/jarvis.db")
STATE = os.environ.get("JARVIS_STOP_STATE") or os.path.expanduser(
    "~/.jarvis-v2/state/stop-detector-seen.json")
LOG = os.environ.get("JARVIS_STOP_LOG") or os.path.expanduser(
    "~/.jarvis-v2/logs/stop-detector.log")

# Turen skal vaere lukket foer vi dommer: en ny user-besked efter den beviser det,
# ellers venter vi STALE_SECONDS (samme graense som cutoff-detector) saa et
# værktøjskald der er på vej ikke fanges som et stop.
STALE_SECONDS = 180
LOOKBACK_HOURS = 24
SEEN_CAP = 500

NERVE = "stopped_with_question"
KIND = "turn_ended_with_question"


def log(msg: str) -> None:
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as fh:
        fh.write(f"{datetime.now(UTC).isoformat()} {msg}\n")


def load_seen() -> set[str]:
    try:
        return _Seen(json.load(open(STATE)))
    except Exception:  # state-filen kan mangle eller vaere halvskrevet
        return _Seen()


def save_seen(seen: set[str]) -> None:
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = STATE + ".tmp"
        keep = seen.newest(SEEN_CAP) if isinstance(seen, _Seen) else sorted(seen)[-SEEN_CAP:]
        with open(tmp, "w") as fh:
            json.dump(keep, fh)
        os.replace(tmp, STATE)
    except Exception:  # best-effort: uskrivbar state maa ikke vaelte detektoren
        pass


def er_semantisk_kandidat(tools: int) -> bool:
    """0 værktøjskald beviser ikke alene at et afsluttende spørgsmål er legitimt.

    De tre ture 23/12-2026 med 0 værktøjskald er kandidater til semantisk
    vurdering — ikke en konklusion om at spørgsmålet var reelt.
    """
    return int(tools or 0) == 0


def slutter_med_spoergsmaal(tekst: object) -> bool:
    """True hvis assistent-svaret (efter trim) slutter med et spørgsmålstegn.

    Maalt 23/12-2026: 18 af 83 ture i chat-63e67f8c sluttede med «?» og intet
    værktøjskald efter. Tegnet er valgt frem for en bred heuristik fordi det er
    det Bjørn spurgte om, og fordi en bred heuristik ville fange 65 af 83.
    """
    return str(tekst or "").strip().endswith("?")


def _ture(rows: list) -> list[dict]:
    """Split en sessions raekker (ASC) i ture: user -> naeste user."""
    ture: list[dict] = []
    cur: dict | None = None
    for r in rows:
        if r["role"] == "user":
            if cur is not None:
                ture.append(cur)
            cur = {"start": r, "rows": []}
        elif cur is not None:
            cur["rows"].append(r)
    if cur is not None:
        ture.append(cur)
    return ture


def scan(con, cutoff_ts: str, seen: set[str]) -> int:
    """Scan chat_messages for ture der sluttede med et spørgsmål uden værktøjskald efter."""
    found = 0
    sessions = [r[0] for r in con.execute(
        "SELECT DISTINCT session_id FROM chat_messages WHERE created_at > ?",
        (cutoff_ts,)).fetchall()]

    for sid in sessions:
        rows = con.execute(
            "SELECT message_id, role, content, created_at FROM chat_messages "
            "WHERE session_id = ? AND created_at > ? "
            "ORDER BY created_at ASC, rowid ASC",
            (sid, cutoff_ts)).fetchall()
        ture = _ture(rows)

        for i, t in enumerate(ture):
            rs = t["rows"]
            asst = [r for r in rs if r["role"] == "assistant"]
            if not asst:
                continue
            last_a = asst[-1]

            # 2. Intet værktøjskald fulgte efter det afsluttende svar
            idx = rs.index(last_a)
            if any(r["role"] == "tool" for r in rs[idx + 1:]):
                continue

            # 1. Svaret slutter med et spørgsmål
            if not slutter_med_spoergsmaal(last_a["content"]):
                continue

            # 3. Turen skal vaere lukket
            ts = til_utc(last_a["created_at"])
            if ts is None:
                continue
            er_sidste = i == len(ture) - 1
            age = (datetime.now(UTC) - ts).total_seconds()
            if er_sidste and age < STALE_SECONDS:
                continue

            key = f"sq:{sid}:{last_a['message_id']}"
            if key in seen:
                continue
            seen.add(key)
            found += 1

            tools = sum(1 for r in rs if r["role"] == "tool")
            start_ts = til_utc(t["start"]["created_at"])
            dur = int((ts - start_ts).total_seconds()) if start_ts else 0
            tekst = " ".join(str(last_a["content"] or "").split())[:200]
            msg = (f"stop med spørgsmål: turen sluttede med et spørgsmål i stedet for "
                   f"et værktøjskald efter {tools} værktøjskald ({dur}s) — «{tekst}»")
            if er_semantisk_kandidat(tools):
                msg += (" — kandidat til semantisk vurdering "
                        "(0 værktøjskald beviser ikke legitimt spørgsmål)")
            msg = " ".join(msg.split())
            log(f"{sid} :: {msg}")

            try:
                from core.runtime.db_central_incidents import record_central_incident
                record_central_incident(
                    cluster="runtime", nerve=NERVE, kind=KIND,
                    severity="warning", message=msg, session_id=sid,
                    ts=last_a["created_at"], dedup=False)
            except Exception as e:  # aldrig lade detektoren vaelte noget
                log(f"kunne ikke skrive central incident: {e}")

    return found


def main() -> int:
    if not os.path.exists(DB):
        return 0
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    cutoff_ts = (datetime.now(UTC) - timedelta(hours=LOOKBACK_HOURS)).isoformat()
    seen = load_seen()
    found = scan(con, cutoff_ts, seen)
    save_seen(seen)
    if found:
        print(f"registreret {found} stop med spørgsmål")
    return 0


if __name__ == "__main__":
    sys.exit(main())
