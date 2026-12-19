"""Levende ressource-bro for flader: klienten ejer forbindelsen, fladen ser intet.

Kontrakten (8/12-2026, Bjoern) — de syv krav og hvor de bor:

1. **Klienten ejer forbindelsen.** Fladen har ingen netvaerksadgang; CSP'en i
   `widget_dokument.pak` naegter alt. Det er KLIENTEN der aabner denne stream
   og poster data ind i sandkassen.
2. **Strukturerede data, ikke kode.** Streamen sender JSON; sandkassen kalder
   abonnenter med et objekt og afviser en streng.
3. **Ingen direkte netvaerk fra fladen.** Se 1.
4. **Autorisation og kildevalg.** `_require_owner` kraever en bundet identitet
   og den faelles strenge owner-gate. Kilden er en whitelist, ikke en adresse.
   Instans-id'et valideres altid. Er pilot-flaget `widget_live_scope_pilot`
   slaaet til (`widget_live_authority.enabled()`), er det desuden bundet til
   attachment + workspace: `authority.authorize` kontrolleres ved aabning og
   i hvert loop, og lease'en frigives i `_gen`s finally. Uden flaget (default)
   er der INGEN attachment/workspace-binding og ingen revoke midt i strømmen.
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
import re
import time
import uuid
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

router = APIRouter()


def _require_owner() -> None:
    from apps.api.jarvis_api.routes.central_auth import require_central_owner_strict
    from core.identity.workspace_context import current_user_id

    # A live data stream requires a concrete identity, including in dev mode.
    # The shared legacy gate treats an unbound context as owner; that is not
    # sufficient authorization for a widget to subscribe to runtime state.
    if not str(current_user_id() or "").strip():
        raise HTTPException(status_code=403, detail="Live-flader kraever en bekraeftet owner-identitet")
    require_central_owner_strict()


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


def _pilot_system_snapshot() -> dict[str, Any]:
    """Fixed host metrics only; no unscoped tool or user-derived text."""
    import os
    snap: dict[str, Any] = {"tid": datetime.now(UTC).isoformat()}
    try:
        snap["load1"] = round(float(os.getloadavg()[0]), 2)
    except (OSError, AttributeError):
        snap["load1"] = None
    try:
        with open('/proc/meminfo', encoding='utf-8') as fh:
            mem = {}
            for line in fh:
                parts = line.split()
                if len(parts) >= 2 and parts[0] in ('MemTotal:', 'MemAvailable:'):
                    mem[parts[0]] = int(parts[1])
        total, available = mem.get('MemTotal:', 0), mem.get('MemAvailable:', 0)
        snap['mem_total_mb'] = round(total / 1024) if total else None
        snap['mem_brug_pct'] = round(100.0 * (total - available) / total, 2) if total else None
    except (OSError, ValueError):
        snap['mem_total_mb'] = snap['mem_brug_pct'] = None
    return snap


def _visible_runs_snapshot() -> dict[str, Any]:
    """Seneste synlige runs fra runtime-DB'en, inklusive igangvaerende."""
    from core.runtime.db import recent_visible_runs

    return {
        "tid": datetime.now(UTC).isoformat(),
        "runs": recent_visible_runs(limit=5, include_running=True),
    }


def _heartbeat_snapshot() -> dict[str, Any]:
    """Den persistente heartbeat-tilstand uden at udloese et tick."""
    from core.runtime.db import get_heartbeat_runtime_state

    return {
        "tid": datetime.now(UTC).isoformat(),
        "state": get_heartbeat_runtime_state(),
    }


def _agents_snapshot() -> dict[str, Any]:
    """Ejerens agentstatus fra DB-projektionen. Ren laesning — ingen modelkald.

    Kun faste, afgraensede felter (id, rolle, bucket, status); intet frit
    resume. Kilden er owner-scoped via den bundne identitet og er IKKE
    tilgaengelig i pilot-scope (`authorize` afviser alt andet end `system`).
    """
    from core.identity.workspace_context import current_user_id
    from core.services import agent_contract_projection as proj

    owner = str(current_user_id() or "").strip()
    out = proj.overview(owner, scope="all") if owner else {"status": "error", "agents": [], "counts": {}}
    rows = [
        {k: r.get(k) for k in ("agent_id", "role", "bucket", "assignment_status", "attention")}
        for r in (out.get("agents") or [])
    ][:50]
    return {"tid": datetime.now(UTC).isoformat(), "status": out.get("status"),
            "counts": out.get("counts") or {}, "agents": rows}


#: Kilder serveren kender. Samme navne som `widget_dokument.LIVE_KILDER`; en
#: test sammenligner dem, saa de ikke kan drive fra hinanden.
_KILDER: dict[str, Any] = {
    "system": _system_snapshot,
    "visible_runs": _visible_runs_snapshot,
    "heartbeat": _heartbeat_snapshot,
    "agents": _agents_snapshot,
}

#: Revisionen pr. kilde. Den stiger KUN naar indholdet aendrer sig, saa en
#: klient kan se forskel paa «ny data» og «samme data igen».
_REV: dict[str, int] = {}
_HASH: dict[str, str] = {}
_PILOT_REVISIONS: OrderedDict[tuple[str, str, str], tuple[str, int, str]] = OrderedDict()
_MAX_PILOT_REVISIONS = 256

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

_INSTANS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_MAX_STREAMS = 32
_MAX_FRAME_BYTES = 65536
_MAX_PER_PRINCIPAL = 4


def _revision_for(kilde: str, snapshot: dict[str, Any]) -> int:
    indhold = {k: v for k, v in snapshot.items() if k not in _FLYGTIGE_FELTER}
    h = hashlib.sha256(
        json.dumps(indhold, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    if _HASH.get(kilde) != h:
        _HASH[kilde] = h
        _REV[kilde] = _REV.get(kilde, 0) + 1
    return _REV.get(kilde, 0)


def _pilot_revision_for(principal: str, workspace: str, source: str,
                        snapshot: dict[str, Any]) -> tuple[str, int]:
    key = (principal, workspace, source)
    payload = {k: v for k, v in snapshot.items() if k not in _FLYGTIGE_FELTER}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    entry = _PILOT_REVISIONS.pop(key, None)
    epoch, rev, old_digest = entry if entry else (uuid.uuid4().hex[:12], 0, '')
    if digest != old_digest:
        rev += 1
    _PILOT_REVISIONS[key] = (epoch, rev, digest)
    if len(_PILOT_REVISIONS) > _MAX_PILOT_REVISIONS:
        _PILOT_REVISIONS.popitem(last=False)
    return epoch, rev


@router.get("/widgets/live/{kilde}")
async def widgets_live(
    kilde: str,
    interval_s: int = 5,
    instans: str = "",
    attachment: str = "",
    epoch: str = "",
    siden_revision: int | None = None,
    request: Request = None,
) -> StreamingResponse:
    """SSE: strukturerede opdateringer fra en autoriseret kilde. Owner-only.

    Sender kun en ramme naar revisionen er ny. Ellers en keepalive-kommentar, saa
    en tavs forbindelse ikke ser doed ud — og saa sandkassen kan skelne «ingen
    aendring» fra «forbindelsen er væk».
    """
    _require_owner()
    instans_id = str(instans or "").strip()
    # Uden instansbinding kan to flader i samme session blande rammer, og en
    # genbrugt stream kan levere data til den forkerte flade.
    if not _INSTANS_RE.fullmatch(instans_id):
        raise HTTPException(status_code=400, detail="ugyldigt eller tomt instans-id")
    if siden_revision is not None and siden_revision < -1:
        raise HTTPException(status_code=400, detail="siden_revision skal vaere mindst -1")
    navn = str(kilde or "").strip()
    if navn not in _KILDER:
        raise HTTPException(status_code=404, detail=f"ukendt live-kilde: {navn}")
    from core.services import widget_live_authority as authority
    pilot = authority.enabled()
    credential = principal = workspace = ""
    if pilot:
        from core.services.attachment_authorization import verified_principal
        from core.identity.workspace_context import current_workspace_name
        principal = verified_principal(request)
        workspace = str(current_workspace_name() or "").strip()
        credential = str(request.headers.get("authorization") or "")
        authority.authorize(credential, principal, workspace, instans_id, navn, attachment)
    interval = max(2, min(60, int(interval_s or 5)))
    ticket = authority.acquire(principal, capacity=_MAX_STREAMS, per_principal=_MAX_PER_PRINCIPAL) if pilot else ""
    frame_epoch = _EPOCH

    def _still_authorized() -> bool:
        if authority.enabled() != pilot:
            return False
        if pilot:
            try:
                renewed = authority.renew(ticket)
            except HTTPException:  # renew afviser naar lease er udloebet eller ukendt
                return False
            if not renewed:
                return False
            try:
                authority.authorize(credential, principal, workspace, instans_id, navn, attachment)
            except HTTPException:  # authorize afviste — ikke laengere autoriseret, luk stroemmen
                return False
        return True

    def _ramme(*, rammetype: str, revision: int, data: dict[str, Any] | None = None) -> str:
        indhold: dict[str, Any] = {
            "kilde": navn,
            "instans": instans_id,
            "epoch": frame_epoch,
            "type": rammetype,
            "revision": revision,
        }
        if rammetype == "data":
            indhold["data"] = data
        frame = f"data: {json.dumps(indhold, ensure_ascii=False, default=str)}\n\n"
        if pilot and len(frame.encode('utf-8')) > _MAX_FRAME_BYTES:
            indhold["data"] = {"error": "Live-data er for store til at blive vist."}
            frame = f"data: {json.dumps(indhold, ensure_ascii=False, default=str)}\n\n"
        return frame

    async def _gen():
        nonlocal frame_epoch
        try:
            if not _still_authorized():
                yield _ramme(rammetype="revoked", revision=0)
                return
            snap = await asyncio.to_thread(_pilot_system_snapshot if pilot else _KILDER[navn])
            if not _still_authorized():
                yield _ramme(rammetype="revoked", revision=0)
                return
            if pilot:
                frame_epoch, rev = _pilot_revision_for(principal, workspace, navn, snap)
            else:
                rev = _revision_for(navn, snap)
            gammel_epoch = bool(epoch) and epoch != frame_epoch
            if gammel_epoch:
                # Ny generation nulstiller klientens revisionsrum, men serveren
                # kan allerede have observeret flere ændringer i generationen.
                yield _ramme(rammetype="data", revision=rev, data=snap)
            elif siden_revision is not None and siden_revision == rev:
                yield _ramme(rammetype="heartbeat", revision=rev)
            else:
                # Foerste forbindelse, stale klient og inkonsistent fremtidig
                # revision heler alle med serverens aktuelle snapshot.
                yield _ramme(rammetype="data", revision=rev, data=snap)
            sidste = rev
            while True:
                # Authorization is checked independently of the source poll.
                remaining = interval
                while remaining > 0:
                    step = min(2, remaining) if pilot else remaining
                    await asyncio.sleep(step)
                    remaining -= step
                    if not _still_authorized():
                        yield _ramme(rammetype="revoked", revision=0)
                        return
                if not _still_authorized():
                    yield _ramme(rammetype="revoked", revision=0)
                    return
                snap = await asyncio.to_thread(_pilot_system_snapshot if pilot else _KILDER[navn])
                if not _still_authorized():
                    yield _ramme(rammetype="revoked", revision=0)
                    return
                if pilot:
                    next_epoch, rev = _pilot_revision_for(principal, workspace, navn, snap)
                    if next_epoch != frame_epoch:
                        frame_epoch, sidste = next_epoch, -1
                else:
                    rev = _revision_for(navn, snap)
                if rev != sidste:
                    sidste = rev
                    yield _ramme(rammetype="data", revision=rev, data=snap)
                else:
                    # HEARTBEAT er ikke en dataopdatering. Uden den ville en
                    # flade med uaendrede data se foraeldet ud alene fordi
                    # indholdet ikke skiftede — praecis den fejl GPT pegede
                    # paa. Den baerer samme revision og nulstiller kun uret.
                    yield _ramme(rammetype="heartbeat", revision=rev)
        except asyncio.CancelledError:
            # Klienten afmeldte. Ingen oprydning noedvendig — revisionen er
            # proces-global og skal overleve at en flade lukkes.
            raise
        finally:
            if ticket:
                authority.release(ticket)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
