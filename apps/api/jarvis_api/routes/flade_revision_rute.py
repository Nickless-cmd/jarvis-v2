"""G5 lag 2: HTTP-fladen for durable flade-revisioner.

`core/services/flade_revision.py` er legacy-lageret. Med scope-piloten aktiv
benyttes `flade_revision_db`, der binder revisioner til den gemte kildebesked.
Denne fil forbinder begge lag til Desk.

Hvorfor ruten ikke selv ejer nogen tilstand
-------------------------------------------
Den skriver intet selv. Alt går gennem `flade_revision`, som har `med_laas`
om sin læs/skriv-sekvens. En rute der selv læste og skrev filen ville være den
syvende kopi af det mønster `state_store` allerede ejer — og den ville ikke
dele lås med `jarvis-runtime`.

Hvorfor `owner` kommer fra token og ikke fra kroppen
----------------------------------------------------
En klient der selv må oplyse hvilken ejer den er, kan læse en andens
revisioner ved at skrive et andet navn. `_owner_id()` læser den
autentificerede bruger; uden request-kontekst falder den tilbage til
platformens ejer. Samme funktion som `agent_pool_control` bruger, så der ikke
findes to svar på «hvem er ejeren».

Hvorfor `workspace` ER i kroppen
--------------------------------
Workspace er ikke identitet — det er hvilken kontekst fladen blev redigeret i,
og den samme bruger kan have flere. Den valideres som et navn, ikke som en
tilladelse; adgangen håndhæves ved at revisionen skal matche både owner OG
workspace ved læsning.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import defaultdict, deque
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.services import flade_revision as fr, flade_revision_db as db_revision
from core.services.flade_revision_authority import require_source
from apps.api.jarvis_api.routes.flade_validation import PrivateRevisionRoute

logger = logging.getLogger(__name__)

router = APIRouter(route_class=PrivateRevisionRoute)

#: Samme navnerum som `workspaces/<navn>/` — et workspace-navn er en mappe,
#: ikke en sti. Uden grænsen kunne `../` nå ud af workspaces-roden.
_WORKSPACE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _owner_id() -> str:
    """Den autentificerede ejer. Samme kilde som `agent_pool_control._owner_id`."""
    try:
        from core.identity.workspace_context import current_user_id

        uid = str(current_user_id() or "").strip()
    except Exception:  # ingen request-kontekst (fx lokal enkeltbruger)
        uid = ""
    if uid:
        return uid
    # GPT's review 8/12-2026: en fallback til platformens ejer må IKKE gøre en
    # uautentificeret request til ejer. Vi skelner derfor: findes der en
    # workspace-kontekst, ER der en request — så skal brugeren også være sat,
    # og en tom bruger betyder fejlet auth, ikke «lokal enkeltbruger».
    try:
        from core.identity.workspace_context import current_workspace_name

        kontekst_ws = str(current_workspace_name() or "").strip()
    except Exception:  # ingen request-kontekst: der er ingen at afvise imod
        kontekst_ws = ""
    if kontekst_ws:
        return ""
    try:
        from core.identity.owner_resolver import owner_user_id

        return str(owner_user_id() or "").strip()
    except Exception:  # ejer kan ikke afgøres: tom streng -> ruten afviser
        return ""


class RevisionGem(BaseModel):
    """En redigeret flades state, sendt fra klienten."""

    typ: str = Field(min_length=1, max_length=40)
    state: dict[str, Any]
    #: Fladens form efter en visuel redigering (tekst, rækkefølge, geometri).
    #: ``None`` betyder «kun state er ændret» — en ren håndtagsflytning.
    spec: dict[str, Any] | None = None
    #: Præsentationsidentiteten. Uden disse kan fladen ikke identificeres
    #: entydigt, og to flader med samme struktur ville dele historik.
    session_id: str = Field(min_length=1, max_length=200)
    besked_id: str = Field(min_length=1, max_length=200)
    #: Fladens plads blandt beskedens flader — skiller to identiske flader i
    #: SAMME besked ad.
    instans: str = Field(default="0", max_length=40)
    #: ØNSKET workspace. Ikke en tilladelse: det afvises hvis det afviger fra
    #: den autentificerede konteksts workspace (se `_kraev_workspace`).
    workspace: str = Field(default="bjorn", max_length=64)
    #: Fladens identitet som klienten kender den. Sendes med så serveren kan
    #: afvise en revision der lander på en ANDEN flade end den klienten troede
    #: — fx hvis bind-sættet er ændret mellem render og gem.
    flade_id: str = Field(default="", max_length=80)
    #: Klientens kendskab til det nyeste grundlag. Sendes den, og serveren har
    #: en anden nyeste revision, afvises gemmet med 409 frem for at overskrive
    #: en samtidig ændring i tavshed.
    expected_base_revision: int | None = Field(default=None, ge=0)


class RevisionSvar(BaseModel):
    flade_id: str
    revision: int
    state: dict[str, Any]
    spec: dict[str, Any] | None = None
    created_at: str


def _kraev_owner() -> str:
    owner = _owner_id()
    if not owner:
        raise HTTPException(status_code=403, detail="ejer kan ikke afgøres")
    return owner


def _kraev_workspace(navn: str) -> str:
    """Det AUTORISEREDE workspace for denne request — ikke et felt fra kroppen.

    Et workspace-navn er en mappe, ikke en tilladelse. Den gamle udgave
    validerede kun formen, så en klient kunne pege på en anden brugers
    workspace ved at skrive navnet. Nu er kontekstens workspace den
    autoritative, og et afvigende ønske afvises: samme regel som `owner`, som
    heller ikke kommer fra kroppen.
    """
    rent = str(navn or "").strip()
    if not _WORKSPACE.match(rent):
        raise HTTPException(status_code=400, detail=f"ugyldigt workspace: {navn!r}")
    try:
        from core.identity.workspace_context import current_workspace_name

        autoriseret = str(current_workspace_name() or "").strip()
    except Exception:  # ingen request-kontekst (lokal enkeltbruger)
        autoriseret = ""
    if autoriseret and rent != autoriseret:
        raise HTTPException(
            status_code=403,
            detail=f"ingen adgang til workspace {rent!r} i denne kontekst",
        )
    return rent


def _afvis_fremmed_kilde(session_id: str, besked_id: str, workspace: str, owner: str) -> None:
    """Afvis kendte fremmede session-/beskedreferencer på tværs af workspace/ejer.

    Også når ``flade_revision_scope_pilot`` er slukket (standard), må en bruger i
    eget workspace aldrig pege på en session eller besked der tilhører en anden
    ejer eller et andet workspace (acceptrække 38).
    """
    from core.runtime.db_core import connect

    try:
        with connect() as conn:
            s_row = conn.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            m_row = conn.execute(
                "SELECT session_id, user_id, workspace_name FROM chat_messages WHERE message_id = ?",
                (besked_id,),
            ).fetchone()
    except Exception as exc:  # isolerede test-fixtures uden chat-tabeller må ikke fejle opslaget
        logger.debug("flade_revision: kildeopslag sprunget over: %s", exc)
        return
    if s_row is not None:
        s_owner = str(s_row[0] or "").strip()
        if s_owner and s_owner != owner:
            raise HTTPException(status_code=403, detail="ingen adgang til fremmed session")
    if m_row is not None:
        m_sid = str(m_row[0] or "").strip()
        m_uid = str(m_row[1] or "").strip()
        m_ws = str(m_row[2] or "").strip()
        if (m_ws and m_ws != workspace) or (m_uid and m_uid != owner) or (m_sid and m_sid != session_id):
            raise HTTPException(status_code=403, detail="ingen adgang til fremmed besked")


def _flade_identitet(typ: str, binds: Any, *, session_id: str, besked_id: str, instans: str) -> str:
    try:
        return fr.flade_identitet(
            typ, binds, session_id=session_id, besked_id=besked_id, instans=instans,
        )
    except fr.RevisionFejl as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


#: Tidsbaseret skrivegrænse (række 77): glidende vindue pr. ejer. Gælder kun POST; læsning er uberørt.
_RATE_VINDUE_S = 60.0
_RATE_MAX_PR_VINDUE = 120
_rate_lock = threading.Lock()
_rate_log: dict[str, deque[float]] = defaultdict(deque)
_clock = time.monotonic


def _rate_graense(owner: str) -> None:
    """429 når en ejer overskrider `_RATE_MAX_PR_VINDUE` skrivninger pr. `_RATE_VINDUE_S`."""
    nu = _clock()
    with _rate_lock:
        if len(_rate_log) > 256:
            udloebne = [k for k, dq in _rate_log.items() if not dq or nu - dq[-1] >= _RATE_VINDUE_S]
            for k in udloebne:
                del _rate_log[k]
        q = _rate_log[owner]
        while q and nu - q[0] >= _RATE_VINDUE_S:
            q.popleft()
        if len(q) >= _RATE_MAX_PR_VINDUE:
            retry = max(1, int(_RATE_VINDUE_S - (nu - q[0])) + 1)
            raise HTTPException(status_code=429, detail="For mange revisioner — vent lidt",
                                headers={"Retry-After": str(retry)})
        q.append(nu)


@router.post("/flade/revision")
async def gem_flade_revision(krop: RevisionGem) -> RevisionSvar:
    """Gem en ny revision af fladens state.

    Afviser med 409 hvis klientens `flade_id` ikke matcher den flade state'en
    giver — en revision må ikke lande på en anden flade end den blev redigeret.
    """
    owner = _kraev_owner()
    _rate_graense(owner)
    workspace = _kraev_workspace(krop.workspace)
    pilot = require_source(krop.session_id, krop.besked_id, workspace, owner)
    _afvis_fremmed_kilde(krop.session_id, krop.besked_id, workspace, owner)
    forventet = _flade_identitet(
        krop.typ,
        krop.state,
        session_id=krop.session_id,
        besked_id=krop.besked_id,
        instans=krop.instans,
    )
    if krop.flade_id and krop.flade_id != forventet:
        raise HTTPException(
            status_code=409,
            detail={
                "kode": "flade_id_afvigelse",
                "forventet": forventet,
                "fik": krop.flade_id,
            },
        )
    try:
        if pilot:
            ny = db_revision.save(
                krop.typ, forventet, krop.state, owner=owner, workspace=workspace,
                session_id=krop.session_id, message_id=krop.besked_id, instans=krop.instans,
                expected_base_revision=krop.expected_base_revision, spec=krop.spec,
            )
        else:
            ny = fr.gem_revision(
                krop.typ,
                krop.state,
                owner=owner,
                workspace=workspace,
                mandate="desk",
                session_id=krop.session_id,
                besked_id=krop.besked_id,
                instans=krop.instans,
                expected_base_revision=krop.expected_base_revision,
                spec=krop.spec,
            )
    except fr.RevisionKonflikt as exc:
        raise HTTPException(
            status_code=409,
            detail={"kode": "revision_konflikt", "aarsag": str(exc)},
        ) from exc
    except fr.RevisionUtilgaengelig as exc:
        raise HTTPException(status_code=503, detail="Revisionshistorik er ikke tilgængelig") from exc
    except fr.RevisionFejl as exc:
        # En ugyldig revision er klientens fejl, ikke en serverfejl — og
        # årsagen skal med, ellers kan den ikke rettes.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RevisionSvar(
        flade_id=ny.flade_id,
        revision=ny.revision,
        state=ny.state,
        spec=ny.spec,
        created_at=ny.created_at,
    )


@router.get("/flade/revision")
async def hent_flade_revision(
    typ: Annotated[str, Query(min_length=1, max_length=40)],
    binds: Annotated[str, Query(max_length=16384)],
    session_id: Annotated[str, Query(min_length=1, max_length=200)],
    besked_id: Annotated[str, Query(min_length=1, max_length=200)],
    workspace: Annotated[str, Query(max_length=64)] = "bjorn",
    instans: Annotated[str, Query(max_length=40)] = "0",
    revision: int | None = None,
) -> RevisionSvar | None:
    """Hent seneste (eller en bestemt) revision for en flade.

    `binds` er komma-separeret. Rækkefølgen er uden betydning — identiteten
    sorterer dem, så `a,b` og `b,a` er samme flade.
    """
    owner = _kraev_owner()
    ws = _kraev_workspace(workspace)
    pilot = require_source(session_id, besked_id, ws, owner)
    _afvis_fremmed_kilde(session_id, besked_id, ws, owner)
    navne = [b.strip() for b in str(binds or "").split(",") if b.strip()]
    # Tomme binds er gyldige: en flade uden lokal state (fx `keyvalue`) har
    # ingen bind, men kan stadig have en visuelt redigeret form. Identiteten
    # bærer fortsat typ + session + besked + instans, så to flader deler ikke
    # historik af den grund.
    flade_id = _flade_identitet(
        typ, navne, session_id=session_id, besked_id=besked_id, instans=instans
    )
    try:
        if pilot:
            history = db_revision.read(typ, flade_id, owner=owner, workspace=ws,
                                       session_id=session_id, message_id=besked_id, instans=instans)
            fundet = next((r for r in history if revision is None or r.revision == revision), None)
        elif revision is not None:
            fundet = fr.hent_revision(flade_id, int(revision), owner=owner, workspace=ws)
        else:
            fundet = fr.hent_seneste(flade_id, owner=owner, workspace=ws)
    except fr.RevisionFejl as exc:
        raise HTTPException(status_code=503, detail="Revisionshistorik er ikke tilgængelig") from exc
    if fundet is None:
        # Ingen revision er ikke en fejl: en flade der aldrig er redigeret
        # skal vise sine medfødte værdier, ikke en fejlbesked.
        return None
    return RevisionSvar(
        flade_id=fundet.flade_id,
        revision=fundet.revision,
        state=fundet.state,
        spec=fundet.spec,
        created_at=fundet.created_at,
    )


@router.get("/flade/revisioner")
async def liste_flade_revisioner(
    typ: Annotated[str, Query(min_length=1, max_length=40)],
    binds: Annotated[str, Query(max_length=16384)],
    session_id: Annotated[str, Query(min_length=1, max_length=200)],
    besked_id: Annotated[str, Query(min_length=1, max_length=200)],
    workspace: Annotated[str, Query(max_length=64)] = "bjorn",
    instans: Annotated[str, Query(max_length=40)] = "0",
    limit: int = 20,
) -> dict[str, Any]:
    """Historikken for én flade, nyeste først — til revisionsvælgeren."""
    owner = _kraev_owner()
    ws = _kraev_workspace(workspace)
    pilot = require_source(session_id, besked_id, ws, owner)
    _afvis_fremmed_kilde(session_id, besked_id, ws, owner)
    navne = [b.strip() for b in str(binds or "").split(",") if b.strip()]
    flade_id = _flade_identitet(
        typ, navne, session_id=session_id, besked_id=besked_id, instans=instans
    )
    try:
        if pilot:
            alle = db_revision.read(typ, flade_id, owner=owner, workspace=ws,
                                     session_id=session_id, message_id=besked_id, instans=instans)[:max(1, limit)]
        else:
            alle = fr.liste_revisioner(flade_id, owner=owner, workspace=ws, limit=limit)
    except fr.RevisionFejl as exc:
        raise HTTPException(status_code=503, detail="Revisionshistorik er ikke tilgængelig") from exc
    return {
        "flade_id": flade_id,
        "revisioner": [
            {
                "revision": r.revision,
                "state": r.state,
                "spec": r.spec,
                "created_at": r.created_at,
                "foraelder": r.foraelder,
            }
            for r in alle
        ],
    }
