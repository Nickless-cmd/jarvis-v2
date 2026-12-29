"""Session endpoints; chat.py retains the router and monkeypatch facade."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from . import chat as _chat

early_router = APIRouter()
late_router = APIRouter()

class ChatSessionCreateRequest(BaseModel):
    title: str = "New chat"
    workspace_kind: str = ""   # "container" | "workstation" | "" (Code mode)
    workspace_root: str = ""
    # HVILKEN FLADE samtalen hører til — ikke hvor arbejdet kører. Det er
    # `workspace_kind` ovenfor. To felter med næsten samme navn, to helt
    # forskellige spørgsmål.
    kind: str = "chat"
    # Hvilken samtale den nye arver tilladelses-niveau fra (3/10-2026).
    # Tom = ingen arv, altsaa `ask` som foer. Se `session_permission.arv_permission`.
    inherit_from: str = ""


class ChatSessionRenameRequest(BaseModel):
    title: str


@early_router.get("/sessions")
def chat_sessions(request: Request, kind: str = "", inkluder_arkiverede: bool = False) -> dict:
    """List chat sessions.

    When the request carries an X-JarvisX-User header (set by the
    JarvisX desktop app), only sessions that user has actually
    participated in are returned — this is what keeps Bjørn's and
    Mikkel's chat histories from bleeding into each other in the
    sidebar. Webchat without the header returns the unfiltered list,
    same as before.

    `kind=chat|code` skiller de to flader. UDELADT betyder ALT — ikke «chat».
    Enhver klient der fandtes før kolonnen, får præcis det den altid har fået.

    `inkluder_arkiverede` (29/9-2026): arkiverede falder ud af listen som
    standard. Desk tilbød «Arkivér» uden nogen vej tilbage — samtalen blev
    usynlig, ikke arkiveret. UDELADT betyder «skjul dem», som før; kun den
    klient der beder om dem, får dem.
    """
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or None
    return {"items": _chat.list_chat_sessions(
        user_id=uid, kind=(kind or None), inkluder_arkiverede=inkluder_arkiverede,
        kun_delte=not _chat._klient_ser_alt(request))}


# Bemærk: defineres FØR /sessions/{session_id} så "search" ikke fanges som id.
@early_router.get("/sessions/search")
def chat_search_sessions(request: Request, q: str = "", limit: int = 30) -> dict:
    """Søg sessioner på titel + besked-indhold. Scopes pr. bruger som
    /sessions. Returnerer {items: [{session_id, title, snippet, updated_at}]}.

    5/12-2026: søgningen går på ALT indhold, så filteret lægges bagefter for
    klienter uden for Desk — ellers kunne PWA'en læse titler på sessioner den
    ikke må åbne, og så var synlighedsknappen staffage.
    """
    from core.identity.workspace_context import current_user_id
    from core.services.chat_sessions import search_chat_sessions
    uid = current_user_id() or None
    items = search_chat_sessions(q, user_id=uid, limit=limit)
    if not _chat._klient_ser_alt(request):
        from core.services.chat_sessions import session_remote_visible
        # Kun kode-sessioner kræver at være gjort synlige (Bjørn 5/12-2026).
        items = [
            i for i in items
            if str(i.get("kind") or "chat") != "code"
            or session_remote_visible(str(i.get("session_id") or ""))
        ]
    return {"items": items}


@early_router.get("/sessions/{session_id}/recovery")
def chat_session_recovery(session_id: str, response: Response) -> dict:
    """Hvad er der at genoptage for denne samtale? 204 når der ikke er noget.

    Opgave 7 (17/9-2026): efter en genstart er den proces-lokale hændelseslog
    tom, og klienten læste «tom» som «færdig». Journalen på disken ved bedre.
    """
    _chat._kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    from core.services.in_flight_runs import recovery_snapshot
    try:
        snapshot = recovery_snapshot(session_id)
    except Exception:
        import logging
        logging.getLogger("uvicorn.error").warning(
            "kunne ikke laese genoptagelses-tilstand for %s", session_id, exc_info=True)
        snapshot = None
    if not snapshot:
        response.status_code = 204
        return {}
    return snapshot


@early_router.post("/sessions/{session_id}/cancel-active")
def chat_cancel_active(session_id: str) -> dict:
    """Afbryd det run der kører for sessionen (mobil/desk stop-knap naar klienten
    ikke selv streamer runnet — fx efter baggrund hvor serveren stadig arbejder).

    16/11-2026: opslaget er PER SESSION (`_chat.live_run_for_session`), ikke den globale
    slot `visible_runs.active_run`. Slotten er ÉN nøgle uden session-suffiks og
    har plads til ét run, saa et samtidigt run i en anden samtale overskrev den:
    stop i din egen samtale svarede `cancelled: false` mens dit run kørte videre.
    Slotten blev aldrig et forkert mord (den sammenlignede `session_id`), men den
    kunne ikke ramme det rigtige run.

    16/11-2026 (anden rettelse): stop rammer ALLE kørende runs i samtalen, ikke
    kun det nyeste. `_chat.live_run_for_session` giver `candidates[-1]`, så et
    samtidigt run i samme session — fx en vækning mens brugeren selv sender —
    blev efterladt kørende. Brugeren trykkede stop og så arbejdet fortsætte.
    En stop-knap i en samtale stopper samtalens arbejde.
    """
    _chat._kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    sid = (session_id or "").strip()
    if not sid:
        return {"cancelled": False}
    location = _chat.live_run_for_session(sid)
    if location is None or location.lifecycle != "running":
        return {"cancelled": False}
    rid = location.run_id
    # `_chat.active_locations` dækker både den proces-lokale log og runs ejet af den
    # anden proces, så en vækning startet i runtime også rammes herfra.
    alle = [
        item.run_id
        for item in _chat.active_locations()
        if item.session_id == sid and item.lifecycle == "running"
    ]
    if rid not in alle:
        alle.append(rid)
    ramte: list[str] = []
    for run_id in alle:
        _chat._settle_user_stop(run_id, sid)
        if _chat.cancel_visible_run(run_id):
            ramte.append(run_id)
    return {"cancelled": bool(ramte), "run_id": rid, "run_ids": ramte}



@late_router.post("/sessions")
def chat_create_session(request: ChatSessionCreateRequest) -> dict:
    """Opret en ny chat-session (valgfrit bundet til et code-mode workspace).
    Returnerer {session: ...}."""
    from core.services.session_owner import SessionEjerAfvist
    try:
        ny = _chat.create_chat_session(
            title=request.title,
            workspace_kind=request.workspace_kind or None,
            workspace_root=request.workspace_root or None,
            kind=request.kind or "chat",
        )
    except SessionEjerAfvist as exc:   # identiteten kan ikke afgøres som præcis én aktiv bruger: ingen ejerløs/forkert-ejet session
        raise HTTPException(status_code=403, detail="Sessionen kan ikke oprettes: identiteten er ukendt eller tvetydig.") from exc
    # Tilladelses-arven (3/10-2026). Bjoern: «composer arver ikk permissions».
    # En ny samtale havde ingen vaerdi i `approval_mode`, saa serveren svarede
    # `ask` — og desks PermissionContext laeser netop serveren naar samtalen
    # skifter, saa den overskrev hans «fuld adgang». Arven sker KUN her, ved
    # oprettelsen, og kun fra en samtale der findes.
    #
    # `_chat._kraev_adgang` paa foraelderen: man maa ikke arve et niveau fra en
    # samtale man ikke selv har adgang til.
    _arv = str(getattr(request, "inherit_from", "") or "").strip()
    if _arv:
        _chat._kraev_adgang(_arv)
        from core.services.session_permission import arv_permission
        _sid = str((ny or {}).get("id") or (ny or {}).get("session_id") or "")
        _res = arv_permission(_sid, _arv)
        if _res.get("arvet"):
            ny = dict(ny)
            ny["approval_mode"] = _res.get("approval_mode")
    return {"session": ny}


class RemoteVisibleRequest(BaseModel):
    visible: bool


@late_router.get("/sessions/{session_id}/remote-visible")
def chat_get_remote_visible(session_id: str, request: Request) -> dict:
    """Er denne session synlig i andre klienter end Desk?

    Desk maa altid spoerge — den er fladen hvor knappen sidder. En klient uden
    for Desk faar 404 paa en ikke-delt session, som paa hentning.
    """
    _chat._kraev_adgang(session_id)
    _chat._kraev_remote_synlig(session_id, request)
    from core.services.chat_sessions import session_remote_visible
    return {"id": session_id, "visible": session_remote_visible(session_id)}


@late_router.put("/sessions/{session_id}/remote-visible")
def chat_set_remote_visible(session_id: str, request: RemoteVisibleRequest) -> dict:
    """Taend/sluk for synlighed uden for Desk. Standard er slukket.

    Ingen udloeb: tilstanden bliver staaende til brugeren selv aendrer den
    (Bjørn 5/12-2026). Knappen styrer hvem der SER — den standser intet loebende
    run; det fortsaetter i Desk.
    """
    _chat._kraev_adgang(session_id)
    # Delingen ER telefonens autorisation til code mode (kode_adgang.kode_tilladt(session_id)), så kun en klient
    # der selv må — en registreret desk — kan sætte den. Gælder kun TÆNDING: at slukke er altid tilladt.
    if request.visible:
        from core.identity.kode_adgang import KODE_NAEGTET, maa_dele_session
        if not maa_dele_session():
            raise HTTPException(status_code=403, detail=KODE_NAEGTET)
    from core.services.chat_sessions import set_session_remote_visible
    svar = set_session_remote_visible(session_id, bool(request.visible))
    if svar.get("status") != "ok":
        raise HTTPException(status_code=404, detail=str(svar.get("error") or "ukendt samtale"))
    return svar


@late_router.get("/sessions/{session_id}")
def chat_session(session_id: str, request: Request, response: Response, history: str = ""):
    """Return authorized history. history=recent requests the latest 120 Code rows."""
    from apps.api.jarvis_api.routes.chat_history_response import render_session_history
    return render_session_history(session_id, request, response, access_check=_chat._kraev_adgang,
                                  remote_check=_chat._kraev_remote_synlig, get_version=_chat.session_version,
                                  get_session=_chat.get_chat_session, recent=history == "recent")


@late_router.put("/sessions/{session_id}/rename")
def chat_rename_session(session_id: str, request: ChatSessionRenameRequest) -> dict:
    """Omdøb en chat-session til request.title. 404 hvis sessionen ikke findes;
    ellers {session: ...}."""
    _chat._kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    session = _chat.rename_chat_session(session_id, title=request.title)
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return {"session": session}


class ChatSessionFlagsRequest(BaseModel):
    """Kun de felter man vil aendre. `None` betyder «roer ikke» — ikke «saet
    falsk»: ellers ville et kald der kun vil arkivere ogsaa frigoere en
    fastgjort samtale."""
    pinned: bool | None = None
    archived: bool | None = None


@late_router.patch("/sessions/{session_id}/flags")
def chat_set_session_flags(session_id: str, request: ChatSessionFlagsRequest) -> dict:
    """Fastgoer eller arkivér en samtale.

    Fastgjorte staar oeverst i listen; arkiverede falder ud af den (og kan
    hentes med `inkluder_arkiverede`). De to udelukker hinanden: en samtale man
    har lagt vaek skal ikke staa oeverst, saa arkivering frigoer fastgoerelsen.
    """
    _chat._kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    from core.services.chat_sessions import set_session_flags
    svar = set_session_flags(
        session_id, pinned=request.pinned, archived=request.archived,
    )
    if svar.get("status") != "ok":
        fejl = str(svar.get("error") or "")
        raise HTTPException(status_code=404 if "ukendt" in fejl else 400, detail=fejl)
    return svar


@late_router.delete("/sessions/{session_id}")
def chat_delete_session(session_id: str) -> dict:
    """Slet en chat-session. 404 hvis den ikke findes; ellers {ok: True, session_id}."""
    _chat._kraev_adgang(session_id)  # 19/9-2026: «luk hullet i de gamle»
    if not _chat.delete_chat_session(session_id):
        raise HTTPException(status_code=404, detail="Chat session not found")
    return {"ok": True, "session_id": session_id}


