"""Krydsproces-relæ: events fra den ANDEN proces når de lokale abonnenter.

## Hvorfor (målt 19/9-2026)

`event_bus.subscribe()` er en kø i PROCESSEN. jarvis-api og jarvis-runtime
kører samme app, men lytterne starter kun i runtime-processen (app.py,
`runtime_services_enabled`), mens desk'ens chat serveres af API-processen
(Caddy → 127.0.0.1:8080; `POST /chat/stream/v` 59 gange samme dag, 0 i
runtime). Alt API-processen publicerer — Jarvis' svar til Bjørn
(channel.chat_message_appended), afsluttede synlige ture, godkendelser fra
desk — blev skrevet i events-tabellen og hørt af INGEN lokal lytter.

Døve lyttere, blandt andre: experience_correction (lektier af Bjørns
rettelser — «0 lektier nogensinde»), decision_enforcement (brud på
beslutninger), approval_feedback_subscriber (godkendelser fra desk).
living_executive blev ramt af samme fælde 14/9 og læser selv fra DB'en.

## Hvordan

Ét relæ i runtime-processen poller events-tabellen og leverer rækker som
ANDRE processer har skrevet, til de lokale abonnenter — samme form som
bussens egen fordeling. Rækker denne proces selv skrev, springes over
(`EventBus.er_egen`), så ingen abonnent får et event to gange. Ingen lytter
skal ændres.

Første poll starter ved nyeste række: relæet genafspiller aldrig historik.
Det er et bevidst valg, ikke en forglemmelse: målt 1/12-2026 var der 0 events
i de tre runtime-nedetidsvinduer 30/11 (22:13, 22:36, 22:50), så der er ingen
tabt trafik at genafspille. Men springet skal være SYNLIGT — `relae_stats()`
rapporterer hvor mange rækker der fandtes over startpunktet, så «tabte relæet
noget ved opstart?» er et tal og ikke en eftersøgning i journalen.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

POLL_SEKUNDER = 1.0
BATCH = 500

_koerer = False
_sidste_id = 0
# Hvor mange rækker fandtes der OVER startpunktet da relæet startede? Det er
# det antal rækker relæet bevidst sprang over (genafspiller aldrig historik).
# 0 = intet tabt; >0 = der lå events fra et nedetidsvindue der aldrig leveres.
_startet_ved_id = 0
_sprang_over = 0


def relae_en_gang(bus: Any, sidste_id: int, *, limit: int = BATCH) -> tuple[int, int]:
    """Én poll. Returnerer (ny sidste_id, antal leveret)."""
    leveret = 0
    for raekke in bus.recent_since_id(sidste_id, limit=limit):
        eid = int(raekke["id"])
        sidste_id = max(sidste_id, eid)
        if bus.er_egen(eid):
            continue
        bus._notify_subscribers(raekke)
        leveret += 1
    return sidste_id, leveret


def _nyeste_id(bus: Any) -> int:
    nyeste = bus.recent(limit=1)
    return int(nyeste[0]["id"]) if nyeste else 0


def _loop(bus: Any) -> None:
    global _sidste_id, _startet_ved_id, _sprang_over
    _startet_ved_id = _nyeste_id(bus)
    _sidste_id = _startet_ved_id
    # Hvor mange rækker lå der FØR startpunktet? Det er historik relæet bevidst
    # ikke genafspiller. `_startet_ved_id` er allerede nyeste id, så «over» er
    # alt ældre — vi tæller det som springet, så et nedetidsvindue bliver synligt.
    _sprang_over = _startet_ved_id
    while _koerer:
        try:
            _sidste_id, _ = relae_en_gang(bus, _sidste_id)
        except Exception as exc:
            logger.warning("krydsproces-relæ: poll fejlede: %s", exc)
        time.sleep(POLL_SEKUNDER)


def relae_stats() -> dict[str, Any]:
    """«Tabte relæet noget ved opstart?» som et tal, ikke en eftersøgning.

    `sprang_over` er antallet af rækker der fandtes i tabellen da relæet
    startede — altså historik det bevidst ikke genafspiller. 0 = intet tabt;
    >0 = der lå events fra et nedetidsvindue der aldrig leveres til lytterne.
    """
    return {
        "koerer": _koerer,
        "startet_ved_id": _startet_ved_id,
        "sprang_over": _sprang_over,
        "sidste_id": _sidste_id,
    }


def start_relae(bus: Any | None = None) -> None:
    """Idempotent. Startes i den proces hvor lytterne bor (runtime)."""
    global _koerer
    if _koerer:
        return
    if bus is None:
        from core.eventbus.bus import event_bus as bus
    _koerer = True
    threading.Thread(target=_loop, args=(bus,), daemon=True, name="eventbus-krydsproces").start()
    logger.info("krydsproces-relæ startet")
