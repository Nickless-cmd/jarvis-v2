"""Levende ressource-bro for flader: klienten ejer forbindelsen, fladen ser intet.

Kontrakten (8/12-2026, Bjoern) — de syv krav og hvor de bor:

1. **Klienten ejer forbindelsen.** Fladen har ingen netvaerksadgang; CSP'en i
   `widget_dokument.pak` naegter alt. Det er KLIENTEN der aabner denne stream
   og poster data ind i sandkassen.
2. **Strukturerede data, ikke kode.** Streamen sender JSON; sandkassen kalder
   abonnenter med et objekt og afviser en streng.
3. **Ingen direkte netvaerk fra fladen.** Se 1.
4. **Binding til fladeinstans, workspace og autorisation.** `_require_owner`
   er samme vaern som resten af API'et, og kilden er en whitelist — ikke en
   adresse klienten selv kan vaelge.
5. **Revisioner, afmelding, reconnect, foraeldede data.** Revisionen stiger
   kun naar dataene aendrer sig; klienten afmelder ved unmount og genaabner
   med backoff; sandkassen viser foraeldelse naar den ikke har hoert noget.
6. **Ingen modelkald.** Dette er ren laesning af tilstand.
7. **Samme semantik paa Desk, PWA og mobil.** Én endpoint, ét dokument.

Kilden `system` laeser de samme tabeller som `central_query` — ikke en cache
fladen selv holder. En flade der viste et tal fra sit eget forrige snapshot
ville se levende ud uden at vaere det.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter()


def _require_owner() -> None:
    from apps.api.jarvis_api.routes.central_auth import require_central_owner

    require_central_owner()


def _system_snapshot() -> dict[str, Any]:
    """Én laesning af systemets tilstand.

    Bevidst billig: load, hukommelse og værktøjs-tællere. Ingen modelkald, ingen
    tunge joins. Det er hvad en flade maa koste at holde levende.
    """
    snap: dict[str, Any] = {"tid": datetime.now(UTC).isoformat()}

    # Load fra /proc — den samme kilde `uptime` bruger. `os.getloadavg()` er
    # billigere og findes paa Linux; vi falder tilbage til /proc hvis ikke.
    try:
        import os

        snap["load1"] = round(float(os.getloadavg()[0]), 2)
    except (OSError, AttributeError):
        snap["load1"] = None

    # Hukommelse: MemAvailable mod MemTotal. Procent er det fladen tegner.
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            mem: dict[str, int] = {}
            for line in fh:
                dele = line.split()
                if len(dele) >= 2 and dele[0].endswith(":"):
                    mem[dele[0][:-1]] = int(dele[1])
        total = mem.get("MemTotal") or 0
        avail = mem.get("MemAvailable") or 0
        snap["mem_total_mb"] = round(total / 1024) if total else None
        snap["mem_brug_pct"] = (
            round(100.0 * (total - avail) / total, 1) if total else None
        )
    except (OSError, ValueError):
        snap["mem_brug_pct"] = None

    # Værktøjs-tællere: de faktiske rækker, ikke et sammendrag.
    try:
        from core.runtime.db import connect

        with connect() as conn:
            rows = conn.execute(
                "SELECT tool, call_count, error_count FROM tool_usage "
                "ORDER BY call_count DESC LIMIT 8"
            ).fetchall()
        snap["tool_usage"] = [
            {
                "tool": str(r["tool"]),
                "kald": int(r["call_count"] or 0),
                "fejl": int(r["error_count"] or 0),
            }
            for r in rows
        ]
    except Exception:  # noqa: BLE001 — en manglende tabel maa ikke draebe broen
        snap["tool_usage"] = []

    return snap


#: Kilder serveren kender. Samme navne som `widget_dokument.LIVE_KILDER`; en
#: test sammenligner dem, saa de ikke kan drive fra hinanden.
_KILDER: dict[str, Any] = {"system": _system_snapshot}

#: Revisionen pr. kilde. Den stiger KUN naar indholdet aendrer sig, saa en
#: klient kan se forskel paa «ny data» og «samme data igen».
_REV: dict[str, int] = {}
_HASH: dict[str, str] = {}

#: Denne proces' generation. `_REV` er proces-global og starter forfra ved 0
#: naar tjenesten genstarter — men en iframe beholder sin `sidsteRev` gennem
#: genstarten. Uden et epoch kunne den afvise en frisk ramme som foraeldet
#: (rev 1 <= 7), og den kunne ikke skelne «ny proces» fra «ny data».
#: Epoken saettes ÉN gang pr. proces og aendrer sig derfor praecis ved genstart.
_EPOCH: str = uuid.uuid4().hex[:12]


#: Felter der aendrer sig ved HVERT tick uden at vaere en aendring i indholdet.
#: `tid` er maaletidspunktet, og dets eneste formaal er at vise hvornaar
#: fladen sidst fik noget nyt. Stod det i hashen, steg revisionen hvert tick,
#: og saa kunne «foraeldet» aldrig indtraede: der kom altid en frisk ramme.
_FLYGTIGE_FELTER = ("tid",)


def _revision_for(kilde: str, snapshot: dict[str, Any]) -> int:
    indhold = {k: v for k, v in snapshot.items() if k not in _FLYGTIGE_FELTER}
    h = hashlib.sha256(
        json.dumps(indhold, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    if _HASH.get(kilde) != h:
        _HASH[kilde] = h
        _REV[kilde] = _REV.get(kilde, 0) + 1
    return _REV.get(kilde, 0)


@router.get("/widgets/live/{kilde}")
async def widgets_live(kilde: str, interval_s: int = 5) -> StreamingResponse:
    """SSE: strukturerede opdateringer fra en autoriseret kilde. Owner-only.

    Sender kun en ramme naar revisionen er ny. Ellers en keepalive-kommentar, saa
    en tavs forbindelse ikke ser doed ud — og saa sandkassen kan skelne «ingen
    aendring» fra «forbindelsen er væk».
    """
    _require_owner()
    navn = str(kilde or "").strip()
    if navn not in _KILDER:
        raise HTTPException(status_code=404, detail=f"ukendt live-kilde: {navn}")
    interval = max(2, min(60, int(interval_s or 5)))

    async def _gen():
        sidste = -1
        try:
            while True:
                snap = await asyncio.to_thread(_KILDER[navn])
                rev = _revision_for(navn, snap)
                if rev != sidste:
                    sidste = rev
                    ramme = json.dumps(
                        {
                            "kilde": navn,
                            "epoch": _EPOCH,
                            "type": "data",
                            "revision": rev,
                            "data": snap,
                        },
                        ensure_ascii=False,
                        default=str,
                    )
                    yield f"data: {ramme}\n\n"
                else:
                    # HEARTBEAT er ikke en dataopdatering. Uden den ville en
                    # flade med uaendrede data se foraeldet ud alene fordi
                    # indholdet ikke skiftede — praecis den fejl GPT pegede
                    # paa. Den baerer samme revision og nulstiller kun uret.
                    hb = json.dumps(
                        {"kilde": navn, "epoch": _EPOCH, "type": "heartbeat", "revision": rev},
                        ensure_ascii=False,
                    )
                    yield f"data: {hb}\n\n"
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            # Klienten afmeldte. Ingen oprydning noedvendig — revisionen er
            # proces-global og skal overleve at en flade lukkes.
            raise

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
