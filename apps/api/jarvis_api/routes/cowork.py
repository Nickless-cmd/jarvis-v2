"""Cowork-dashboard routes. Tynde — al opsamling sker i core.services.cowork_feed,
og BLOKERENDE arbejde offloades til asyncio.to_thread (jarvis-api --workers 1, så
ét blokerende kald fryser hele API'et — se reference_async_blocking_worker)."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

from core.services import cowork_feed

router = APIRouter(prefix="/cowork", tags=["cowork"])


def _role_owner() -> tuple[bool, str | None]:
    """(is_owner, user_id) for den indloggede bruger. Owner afgøres af bruger-
    rollen (find_user_by_discord_id().role == "owner"), IKKE en streng-sammenligning
    — Bjørns user_id er hans Discord-ID, ikke "owner". Ubundet (no-auth) = owner."""
    from core.identity.workspace_context import current_user_id
    uid = current_user_id() or None
    if uid is None:
        return True, None
    try:
        from core.identity.users import find_user_by_discord_id
        u = find_user_by_discord_id(str(uid))
        return (getattr(u, "role", "") == "owner"), uid
    except Exception:
        return False, uid


def _resolve_item(item_id: str, decision: str) -> dict:
    """Router en godkendelses-beslutning til den rette eksisterende resolver.
    decision: "approve" | "reject". Prøver initiative-queue først, så capability-
    approval. BLOKERENDE — kaldes via to_thread."""
    approved = decision == "approve"
    # Autonomy-proposals (prop-xxxxxx): commits/planer/prompt-ændringer.
    try:
        from core.services.autonomy_proposal_queue import approve_proposal, reject_proposal
        res = approve_proposal(item_id) if approved else reject_proposal(item_id)
        if res and str(res.get("status") or "") not in ("not-found", ""):
            return {"status": "ok", "decision": decision, "via": "proposal"}
    except Exception:
        pass
    try:
        from core.services.initiative_queue import approve_initiative, reject_initiative
        res = approve_initiative(item_id) if approved else reject_initiative(item_id)
        if res:
            return {"status": "ok", "decision": decision, "via": "initiative"}
    except Exception:
        pass
    try:
        from core.identity.workspace_context import current_user_id
        from core.services.visible_runs import resolve_pending_approval
        # Fase 4: ogsaa her skal svareren med — cowork er en answerer paa lige
        # fod med chat-kortet, og den maa ikke vaere den vej udenom tjekket.
        res = resolve_pending_approval(
            item_id, approved=approved,
            answered_by=str(current_user_id() or "").strip() or None)
        if res is not None:
            return {"status": "ok", "decision": decision, "via": "capability"}
    except Exception:
        pass
    return {"status": "error", "reason": "unknown_item", "id": item_id}


@router.get("/queue")
async def cowork_queue() -> dict:
    """Godkendelses-kø for den indloggede bruger (owner ser alt). Bygges via
    cowork_feed.build_queue i to_thread. Returnerer {"items": [...]}."""
    is_owner, uid = _role_owner()
    items = await asyncio.to_thread(cowork_feed.build_queue, user_id=uid, is_owner=is_owner)
    return {"items": items}


@router.get("/opmaerksomhed")
async def cowork_opmaerksomhed() -> dict:
    """Tilstands-hjernen: ÉN samlet tilstand for den indloggede brugers
    arbejdsrum — waiting › failed › review › running › idle (Codex' prioritet).
    Se core.runtime.opmaerksomhed."""
    from core.runtime.opmaerksomhed import tilstand_for
    is_owner, uid = _role_owner()
    return await asyncio.to_thread(tilstand_for, user_id=uid, is_owner=is_owner)


@router.post("/opmaerksomhed/set/{session_id}")
async def cowork_opmaerksomhed_set(session_id: str) -> dict:
    """Brugeren har åbnet samtalen — dens «færdig»/«fejlede» forsvinder.
    Kun egne samtaler (samme regel som samtale-ruterne)."""
    from core.identity.session_access import maa_tilgaa_session
    from core.runtime.opmaerksomhed import set as _set
    if not maa_tilgaa_session(session_id):
        raise HTTPException(status_code=403, detail="Ikke din samtale")
    return {"fjernet": await asyncio.to_thread(_set, session_id)}


@router.get("/side-tasks")
async def cowork_side_tasks(scope: str = "open") -> dict:
    """Jarvis' flaggede sideopgaver. `scope=open` (standard) er de åbne;
    `scope=all` viser alle åbne samt de 50 nyeste på tværs af status.

    `all` kom 3/10-2026. Bjørn: «desk har ikk noget panel der viser opgaver
    der er flagged selv om jeg har trykket dem væk». Ruten svarede kun med de
    åbne, så en lukket opgave forsvandt sporløst — og man kunne ikke se
    forskel på «lukket» og «blev den nogensinde gemt?».

    `open` er KORTETS liste (8/10-2026): skjulte opgaver er stadig ÅBNE — de
    står i Jarvis' prompt og i panelet — men de hører ikke i kortet over
    samtalen. Skjul er blødt og reversibelt; se `/side-tasks/{id}/skjul`.

    Kun ejeren: en opgaves prompt er selvstændige instruktioner og kan rumme
    privat kontekst fra den samtale den blev flagget i."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan se sideopgaverne")
    from core.services.side_tasks import list_alle, list_open_synlige
    if str(scope or "").strip().lower() == "all":
        items = await asyncio.to_thread(list_alle, med_alle_aabne=True)
        return {"side_tasks": items, "count": len(items), "scope": "all"}
    items = await asyncio.to_thread(list_open_synlige)
    items.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    return {"side_tasks": items, "count": len(items), "scope": "open"}


@router.get("/side-tasks/{side_task_id}/kommentarer")
async def cowork_side_task_kommentarer(side_task_id: str, limit: int = 100) -> dict:
    """Kommentartråden på én sideopgave — den fælles faglige diskussion.

    ## Hvorfor den er her (3/12-2026)

    Tråden blev skrevet af eksterne samarbejdspartnere gennem Nexus, men der
    fandtes ingen flade hvor Bjørn kunne se den. Lageret er det SAMME som
    Nexus-handlerne skriver til, så dette er ikke en kopi: én tråd, én
    historik, uanset hvem der skrev.

    ## Hvad den ikke giver

    Kun diskussionen. Opgavens prompt, mandat og interne evidens ligger i
    `side_tasks` og vises af de ruter der allerede har den grænse — en
    kommentar kan aldrig bære dem med, fordi der ikke findes en kodesti fra
    kommentar-lageret til opgave-recorden.
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan se sideopgaverne")
    from core.services import nexus_task_comment_store as kommentarer
    fra = max(1, min(int(limit or 100), 500))
    rows = await asyncio.to_thread(kommentarer.list_comments, side_task_id, limit=fra)
    total = await asyncio.to_thread(kommentarer.count_comments, side_task_id)
    return {"side_task_id": side_task_id, "kommentarer": rows,
            "count": len(rows), "total": total}


@router.post("/side-tasks/{side_task_id}/kommentarer")
async def cowork_side_task_kommentar(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Svar i tråden — som Bjørn, eller som Jarvis med `som="jarvis"`.

    Kommentaren går gennem det samme lager som de eksterne handler, så svaret
    lander i den tråd modparten læser. Den rører ikke opgaven: lageret er en
    separat tabel, og der findes ingen kodesti herfra til `side_tasks`. En
    kommentar kan derfor ikke ændre status, mandat eller tildeling, og starter
    ingen kørsel.
    """
    is_owner, uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan kommentere sideopgaver")
    body = str(payload.get("body") or "").strip()
    if not body:
        raise HTTPException(status_code=400, detail="body er påkrævet")
    # Identiteten er verificeret her, ikke taget fra payloaden — kun de to
    # kendte afsendere kan skrives som, og en ukendt værdi falder tilbage til
    # den indloggede ejer i stedet for at opfinde en principal.
    som = str(payload.get("som") or "").strip()
    principal = "jarvis" if som == "jarvis" else str(uid or "owner")
    from core.services import nexus_task_comment_store as kommentarer
    try:
        row = await asyncio.to_thread(
            kommentarer.add_comment,
            side_task_id=side_task_id,
            principal_id=principal,
            body=body,
            kind=str(payload.get("kind") or "comment"),
            evidence_refs=payload.get("evidence_refs"),
            reply_to=(str(payload.get("reply_to") or "").strip() or None),
        )
    except kommentarer.CommentStoreError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "kommentar": row}


@router.get("/side-tasks/stream")
async def cowork_side_tasks_stream() -> StreamingResponse:
    """SSE: ét signal når sideopgave-listen ændrer sig — i stedet for tre pollere.

    ## Hvorfor (25/10-2026)

    Desk havde tre uafhængige læsere af samme data: panelet hentede kun ved
    mount, listen hvert 8. sekund, kortet i chatten hvert 6. Tre forbindelser
    for data der ændrer sig få gange i timen — og panelet opdagede slet ikke
    at Jarvis oprettede eller lukkede en opgave i baggrunden.

    ## Hvorfor det virker på tværs af processer

    Dispatcheren kører i `jarvis-runtime`, ruterne her i `jarvis-api`. En
    process-lokal kanal ville kun se halvdelen. `event_bus` skriver til
    `events`-tabellen, og relæet (`core/eventbus/krydsproces.py`) leverer den
    anden proces' rækker til lokale abonnenter — så denne strøm ser BEGGE.

    ## Signal, ikke delta

    Strømmen sender ikke indholdet, kun «hent igen». Lageret forbliver eneste
    sandhed, så listen kan ikke komme i utakt med det der faktisk står gemt.
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan se sideopgaverne")

    from core.eventbus.bus import event_bus
    from core.services import side_tasks

    async def _gen():
        q = event_bus.subscribe()
        try:
            # Snapshot først: klienten skal kunne tegne listen med det samme i
            # stedet for at vente på en ændring der måske først kommer om en time.
            # `list_alle` læser fil — den må ikke køre på event-loopet
            # (jarvis-api --workers 1, se modulets docstring).
            opgaver = await asyncio.to_thread(side_tasks.list_alle)
            yield "data: " + json.dumps(
                {"type": "snapshot", "opgaver": opgaver}, ensure_ascii=False
            ) + "\n\n"
            while True:
                try:
                    rec = await asyncio.to_thread(q.get, True, 15)
                except Exception:  # noqa: BLE001 — timeout er normalgang, ikke en fejl
                    yield ": ping\n\n"  # keepalive
                    continue
                if rec is None:
                    # `unsubscribe` lægger None i køen som afslutning.
                    return
                if str(rec.get("kind") or "") != "runtime.side_tasks_changed":
                    continue
                # Listen sendes MED — ikke bare et «hent igen». Ellers skulle
                # hver af de tre visninger lave sit eget fetch ved hver
                # ændring, og så var tre pollere blot blevet til tre fetches.
                opgaver = await asyncio.to_thread(side_tasks.list_alle)
                yield "data: " + json.dumps(
                    {"type": "snapshot", "opgaver": opgaver, "event_id": rec.get("id")},
                    ensure_ascii=False,
                ) + "\n\n"
        finally:
            event_bus.unsubscribe(q)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.post("/side-tasks")
async def cowork_side_task_opret(payload: dict = Body(default={})) -> dict:
    """Opret en sideopgave fra Desk — den flade Bjørn bad om 15/10-2026.

    «jeg mangler et sted i desk jeg kan oprette side-opgaver selv». Indtil nu
    kunne KUN Jarvis flagge en opgave (`flag_side_task`): en ting Bjørn selv
    bemærkede midt i noget andet måtte igennem en samtale for at blive skrevet
    ned — og en samtale koster kontekst, præcis det sideopgaven findes for at
    undgå.

    Kun ejeren, som de øvrige sideopgave-ruter: en opgaves prompt er
    selvstændige instruktioner og kan rumme privat kontekst fra den samtale
    den blev skrevet i.

    `title` og `prompt` er begge påkrævet. Tjenestens `flag` afviser dem der
    mangler, men vi svarer 400 her ogsaa, saa klienten faar en brugbar fejl i
    stedet for et tavst `status: error`.
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan oprette sideopgaver")
    title = str((payload or {}).get("title") or "").strip()
    prompt = str((payload or {}).get("prompt") or "").strip()
    if not title or not prompt:
        raise HTTPException(status_code=400, detail="titel og beskrivelse er påkrævet")
    from core.services.side_tasks import flag
    res = await asyncio.to_thread(
        flag,
        title=title,
        prompt=prompt,
        tldr=str((payload or {}).get("tldr") or ""),
        session_id=str((payload or {}).get("session") or "").strip() or None,
        autonomy_mode=str((payload or {}).get("autonomy_mode") or "none"),
        max_minutes=(payload or {}).get("max_minutes") or 20,
        max_tool_calls=(payload or {}).get("max_tool_calls") or 12,
    )
    if str(res.get("status") or "") != "ok":
        raise HTTPException(status_code=400, detail=str(res.get("error") or "kunne ikke oprette sideopgaven"))
    return res


@router.post("/side-tasks/{side_task_id}/rediger")
async def cowork_side_task_rediger(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Redigér en sideopgave der endnu ikke er taget op.

    Bjørn 25/10-2026: «jeg har ikke mulighed for at redigere en eksisterende
    opgave eller sætte regler eller autonomi». Oprettelse kunne kun ske med
    titel og beskrivelse, og bagefter var posten urørlig — en tastefejl eller
    et forkert budget kostede en ny opgave og en gammel der skulle ryddes op.

    ## Hvorfor POST og ikke PATCH

    Huset bruger POST til alle sideopgave-mutationer (`/status`, `/snooze`,
    `/skjul`). Én ny metode ville være en undtagelse nogen skulle huske; det
    her er den fjerde af samme slags.

    ## Hvornår den afviser

    Kun ``pending`` og ``queued`` kan redigeres. Er opgaven ``activated``,
    læser et run dens prompt lige nu — og så ville beviset ved lukning pege på
    en instruks der ikke længere findes. Terminale opgaver kan ikke genåbnes.

    Ukendte feltnavne afvises (400) frem for at blive ignoreret: en tastefejl
    der ser ud som en gemt ændring er værre end en synlig fejl.
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan redigere sideopgaver")
    aendringer = {
        k: v for k, v in dict(payload or {}).items()
        if k in ("title", "prompt", "tldr", "autonomy_mode",
                 "max_minutes", "max_tool_calls", "not_before")
    }
    if not aendringer:
        raise HTTPException(status_code=400, detail="ingen felter at redigere")
    from core.services.side_tasks import opdater
    res = await asyncio.to_thread(opdater, side_task_id, **aendringer)
    if str(res.get("status") or "") != "ok":
        # 409 naar opgaven er laast af et run — det er en tilstandskonflikt,
        # ikke en darlig anmodning. Klienten kan vise forskellen.
        fejl = str(res.get("error") or "kunne ikke redigere sideopgaven")
        kode = 409 if ("i gang" in fejl or "allerede" in fejl) else 400
        raise HTTPException(status_code=kode, detail=fejl)
    return res


@router.post("/side-tasks/{side_task_id}/tildel")
async def cowork_side_task_tildel(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Tildel en åben sideopgave til en agent — den flade Bjørn bad om 6/12-2026.

    «jeg kan aktivt sætte en agent igang med en opgave, men ansvar og resultat
    er stadig at formidle og system skal give dig besked i din inbox hvis jeg
    sætter en agent igen på en opgave».

    ## Hvorfor den går gennem facaden

    ``agent_task_facade.execute`` er den ENESTE vej der baerer ``side_task_id``
    videre til ``kobl_agent``, som binder opgaven til assignmenten. Uden den
    stod opgaven ``pending`` med ``agent_id: None`` efter arbejdet var gjort
    (målt 27/11-2026: side-9ab9b39fb8). De to andre dispatch-ruter
    (``/agent-contract/dispatch`` og ``POST /agents``) kalder ``dispatch_agent``
    direkte og sender aldrig et side_task_id med — derfor findes denne rute.

    ## Hvorfor den vækker Jarvis

    ``kobl_agent`` skriver koblingen, men fyrer ingen vækning. En note i en
    tabel ingen læser er ikke «besked med det samme». Derfor bookes en
    selv-vækning til den session opgaven kom fra, med agentens id — så Jarvis
    ved at arbejdet er sat i gang og af hvem, før han næste gang kigger.

    ## Hvad der IKKE sker her

    Opgaven bliver ikke lukket. ``frigiv_for_assignment`` mapper ``completed``
    til ``paused`` med vilje: agentens «færdig» er en påstand, ikke et bevis.
    Lukning kræver et bevis og er Jarvis' beslutning.
    """
    is_owner, uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan tildele sideopgaver")
    from core.services.side_tasks import get as hent_side_task
    opgave = await asyncio.to_thread(hent_side_task, side_task_id)
    if not opgave:
        raise HTTPException(status_code=404, detail="ukendt sideopgave")
    if str(opgave.get("status") or "") in ("completed", "dismissed"):
        raise HTTPException(status_code=409, detail="opgaven er lukket og kan ikke tildeles")

    rolle = str((payload or {}).get("subagent_type") or "researcher").strip().lower()
    model = str((payload or {}).get("model") or "").strip()
    session_id = str((payload or {}).get("session") or "").strip()
    if not session_id:
        raise HTTPException(status_code=400, detail="session er påkrævet")

    from core.services.agent_task_facade import execute
    res = await asyncio.to_thread(
        execute,
        owner_user_id=str(uid or ""),
        origin_session_id=session_id,
        parent_run_id="",
        parent_agent_id="jarvis",
        description=str(opgave.get("title") or ""),
        prompt=str(opgave.get("prompt") or ""),
        subagent_type=rolle,
        model=model,
        run_in_background=True,
        budget_tokens=0,
        side_task_id=side_task_id,
    )
    if str(res.get("status") or "") == "error":
        raise HTTPException(status_code=400, detail=str(res.get("error") or "kunne ikke tildele opgaven"))

    agent_id = str(res.get("agent_id") or "")
    assignment_id = str(res.get("assignment_id") or "")
    # Stemplet sættes EFTER dispatch: agent_id findes først dér, og kobl_agent
    # er allerede kørt inde i facaden. Uden dette stempel ville opgaven bære en
    # agent_id men intet spor af hvem der sendte den afsted.
    if agent_id:
        try:
            from core.services.side_tasks import kobl_agent as _kobl
            _kobl(side_task_id, agent_id=agent_id, assignment_id=assignment_id,
                  run_id=str(res.get("run_id") or ""),
                  tildelt_af=str(uid or "owner"))
        except Exception:  # noqa: BLE001 — stemplet må ikke vælte tildelingen
            import logging as _log
            _log.getLogger(__name__).warning(
                "cowork: kunne ikke stemple tildelt_af på %s", side_task_id, exc_info=True)
    # Vækningen er ikke pynt: uden den er koblingen kun en kolonne i en tabel.
    try:
        from core.services.self_wakeup import schedule_self_wakeup
        schedule_self_wakeup(
            delay_seconds=2,
            prompt=(f"Bjørn tildelte sideopgave «{opgave.get('title')}» "
                    f"({side_task_id}) til agent {agent_id} ({rolle}). "
                    f"Følg den i miljø-panelets Subagenter-række."),
            reason="sideopgave tildelt en agent fra Desk",
            session_id=session_id,
            user_id=str(uid or ""),
        )
    except Exception:  # noqa: BLE001 — vækningen må ikke vælte tildelingen
        import logging
        logging.getLogger(__name__).warning(
            "cowork: kunne ikke booke vækning for tildelt sideopgave %s", side_task_id,
            exc_info=True)

    return {"status": "ok", "side_task_id": side_task_id, "agent_id": agent_id,
            "assignment_id": assignment_id, "role": rolle,
            "run_id": str(res.get("run_id") or "")}


@router.post("/side-tasks/{side_task_id}/status")
async def cowork_side_task_status(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Skift sideopgavens runtime-status; terminale opgaver kan ikke genåbnes."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan ændre sideopgaverne")
    status = str((payload or {}).get("status") or "").strip().lower()
    if status not in ("queued", "activated", "running", "paused", "blocked",
                      "failed", "completed", "dismissed"):
        raise HTTPException(status_code=400, detail="ukendt sideopgave-status")
    # `session` (3/10-2026): den samtale der LOESER opgaven. Uden den kan
    # hverken runtimen eller Jarvis selv vide at en given tur er arbejdet paa
    # opgaven — og saa stod den som «i gang» til et menneske greb ind.
    arbejds_session = str((payload or {}).get("session") or "").strip() or None
    arbejds_run_id = str((payload or {}).get("run_id") or "").strip() or None
    # En lukning skal baere sin egen begrundelse (16/10-2026). `bevis` for
    # `completed`, `reason` for `dismissed` — uden den afviser servicen den,
    # og svaret gaar retur til desk som en synlig fejl (ikke en tavs no-op).
    bevis = str((payload or {}).get("bevis") or "").strip()
    reason = str((payload or {}).get("reason") or "").strip()
    from core.services.side_tasks import resolve
    return await asyncio.to_thread(
        resolve, side_task_id, decision=status,
        arbejds_session=arbejds_session,
        arbejds_run_id=arbejds_run_id,
        lukket_af="desk" if status in ("completed", "dismissed") else "",
        bevis=bevis, reason=reason,
    )


@router.post("/side-tasks/{side_task_id}/snooze")
async def cowork_side_task_snooze(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Udskyd en sideopgave til et tidspunkt — eller væk den før tid.

    Én rute for begge, fordi det er samme indstilling: tidspunktet. `not_before`
    sat = opgaven sover til da. Tom `not_before` = væk den nu.

    En udskydelse lukker INGEN opgave. `dismissed` og `completed` er stadig de
    eneste udgange — en sovende opgave er åben hele tiden, den er bare ikke i
    vejen før tiden er inde.
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan ændre sideopgaverne")
    from core.services.side_tasks import snooze, vaagn
    not_before = str((payload or {}).get("not_before") or "").strip()
    reason = str((payload or {}).get("reason") or "").strip()
    if not_before:
        res = await asyncio.to_thread(snooze, side_task_id, until=not_before, reason=reason)
    else:
        res = await asyncio.to_thread(vaagn, side_task_id, reason=reason)
    if str(res.get("status") or "") != "ok":
        raise HTTPException(
            status_code=400,
            detail=str(res.get("error") or "kunne ikke udskyde sideopgaven"))
    return res


@router.post("/side-tasks/{side_task_id}/skjul")
async def cowork_side_task_skjul(side_task_id: str, payload: dict = Body(default={})) -> dict:
    """Skjul eller vis en sideopgave i chatkortet — uden at lukke den.

    Bjørn 8/10-2026: «sørg for X'et ikk sletter dem men bare fjerner dem fra
    chatview». Krydset i kortet kalder nu HER i stedet for `status=dismissed`.
    Forskellen er hele pointen: `dismissed` er TERMINAL — `resolve` nægter at
    genåbne, og der findes ingen genåbnings-rute, så fire klik i et hjørne
    kunne afskrive fire opgaver permanent (målt 8/10: fire poster med
    `lukket_af: desk` inden for fem sekunder, alle genåbnet i hånden bagefter).

    Skjult er reversibelt: opgaven forbliver ÅBEN og står stadig i Jarvis'
    prompt og i panelet. Den vises blot ikke over samtalen.

    `skjult: false` viser den igen — det er den vej tilbage som `dismissed`
    aldrig havde."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun ejeren kan ændre sideopgaverne")
    skjult = bool((payload or {}).get("skjult", True))
    from core.services.side_tasks import saet_skjult
    return await asyncio.to_thread(saet_skjult, side_task_id, skjult=skjult)


@router.get("/plans")
async def cowork_plans() -> dict:
    """Planer for den indloggede bruger (owner ser alt) via cowork_feed.list_plans
    i to_thread. Returnerer {"plans": [...]}."""
    is_owner, uid = _role_owner()
    plans = await asyncio.to_thread(cowork_feed.list_plans, user_id=uid, is_owner=is_owner)
    return {"plans": plans}


@router.get("/todos")
async def cowork_todos() -> dict:
    """Todo-feed for den indloggede bruger (owner ser alt) via
    cowork_feed.list_todos_feed i to_thread. Returnerer {"todos": [...]}."""
    is_owner, uid = _role_owner()
    todos = await asyncio.to_thread(cowork_feed.list_todos_feed, user_id=uid, is_owner=is_owner)
    return {"todos": todos}


_VALID_TODO_STATUSES = ("pending", "in_progress", "completed", "paused")


@router.post("/todos")
async def cowork_create_todo(payload: dict = Body(default={})) -> dict:
    """Opret en cowork-todo fra payload["content"]. Owner-only (403 ellers);
    tom content → error. Kalder add_cowork_todo i to_thread."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="todos er kun for owner")
    content = str((payload or {}).get("content") or "").strip()
    if not content:
        return {"status": "error", "error": "content er påkrævet"}
    from core.services.agent_todos import add_cowork_todo
    return await asyncio.to_thread(add_cowork_todo, content)


@router.post("/todos/{todo_id}/status")
async def cowork_set_todo_status(todo_id: str, payload: dict = Body(default={})) -> dict:
    """Sæt status på en todo. Owner-only (403 ellers); status skal være en af
    _VALID_TODO_STATUSES ellers error. Kalder update_todo_status_anywhere i to_thread."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="todos er kun for owner")
    status = str((payload or {}).get("status") or "").strip().lower()
    if status not in _VALID_TODO_STATUSES:
        return {"status": "error", "error": f"status skal være en af {_VALID_TODO_STATUSES}"}
    from core.services.agent_todos import update_todo_status_anywhere
    return await asyncio.to_thread(update_todo_status_anywhere, todo_id, status)


@router.delete("/todos/{todo_id}")
async def cowork_delete_todo(todo_id: str) -> dict:
    """Slet en todo. Owner-only (403 ellers). Kalder remove_todo_anywhere i to_thread."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="todos er kun for owner")
    from core.services.agent_todos import remove_todo_anywhere
    return await asyncio.to_thread(remove_todo_anywhere, todo_id)


@router.post("/todos/{todo_id}/expiry")
async def cowork_set_todo_expiry(todo_id: str, payload: dict = Body(default={})) -> dict:
    """Sæt (eller ryd) udløbstidspunkt på en todo fra payload["expires_at"] — tom
    værdi rydder. Owner-only (403 ellers). Kalder set_todo_expiry_anywhere i to_thread."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="todos er kun for owner")
    raw = (payload or {}).get("expires_at")
    expires_at = str(raw).strip() if raw else None
    from core.services.agent_todos import set_todo_expiry_anywhere
    return await asyncio.to_thread(set_todo_expiry_anywhere, todo_id, expires_at)


@router.get("/channels")
async def cowork_channels() -> dict:
    """Kanal-status via cowork_feed.channel_status i to_thread. Owner-only (403
    ellers). Returnerer {"channels": [...]}."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="kanaler er kun for owner")
    chans = await asyncio.to_thread(cowork_feed.channel_status)
    return {"channels": chans}


@router.get("/agents")
async def cowork_agents() -> dict:
    """Aktive dispatch-agenter (§19.5 command center). Owner-only."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="agenter er kun for owner")
    agents = await asyncio.to_thread(cowork_feed.list_active_agents)
    return {"agents": agents}


@router.post("/queue/{item_id}/approve")
async def cowork_approve(item_id: str) -> dict:
    """Godkend et kø-item (proposal/initiative/capability) via _resolve_item i to_thread."""
    return await asyncio.to_thread(_resolve_item, item_id, "approve")


@router.post("/queue/{item_id}/reject")
async def cowork_reject(item_id: str) -> dict:
    """Afvis et kø-item (proposal/initiative/capability) via _resolve_item i to_thread."""
    return await asyncio.to_thread(_resolve_item, item_id, "reject")


# ── Cross-user share-guard (§4.4, Fase 6 #1) ────────────────────────────────
# Pending "privat eller del?"-beslutninger. Privatlivs-følsomt → kun owner.

@router.get("/share-guard")
async def cowork_share_guard() -> dict:
    """Ventende "privat eller del?"-beslutninger via share_guard_store.list_pending
    i to_thread. Owner-only (403 ellers, privatlivs-følsomt). Returnerer {"pending": [...]}."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="share-guard er kun for owner")
    from core.services.share_guard_store import list_pending
    items = await asyncio.to_thread(list_pending)
    return {"pending": items}


@router.post("/share-guard/{decision_id}/resolve")
async def cowork_share_guard_resolve(decision_id: str, shared: bool) -> dict:
    """Afgør en share-beslutning. shared=true → okay at dele; false → hold privat."""
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="share-guard er kun for owner")
    from core.services.share_guard_store import resolve as _resolve
    ok = await asyncio.to_thread(_resolve, decision_id, shared=shared)
    if not ok:
        raise HTTPException(status_code=404, detail="ukendt beslutning")
    return {"status": "ok", "decision_id": decision_id, "shared": shared}


# ── UI-panel-kald (§8.2, Fase 6 #3) ─────────────────────────────────────────
# Jarvis beder desk-appen om at åbne et panel; desk poller her + åbner + ack'er.

@router.get("/ui-panel/pending")
async def cowork_ui_panel_pending() -> dict:
    """Ventende UI-panel-åbnings-kald via ui_panel_store.list_pending i to_thread;
    desk poller her. Returnerer {"pending": [...]}."""
    from core.services.ui_panel_store import list_pending
    items = await asyncio.to_thread(list_pending)
    return {"pending": items}


@router.post("/ui-panel/{request_id}/ack")
async def cowork_ui_panel_ack(request_id: str) -> dict:
    """Kvittér et UI-panel-kald som håndteret via ui_panel_store.ack_panel i to_thread.
    Returnerer {"status": "ok"|"unknown", "request_id": ...}."""
    from core.services.ui_panel_store import ack_panel
    ok = await asyncio.to_thread(ack_panel, request_id)
    return {"status": "ok" if ok else "unknown", "request_id": request_id}


# ── Runtime→app instruktioner (§18.5 Fase 2) ──────────────────────────────
# Jarvis beder appen handle på brugerens enhed (send besked via kanal-plugin,
# vis notifikation, send rapport); desk poller her, udfører lokalt + ack'er.

@router.get("/app-dispatch/pending")
async def cowork_app_dispatch_pending() -> dict:
    """Ventende runtime→app-instruktioner via app_dispatch_store.list_pending i
    to_thread; desk poller her og udfører lokalt. Returnerer {"pending": [...]}."""
    from core.services.app_dispatch_store import list_pending
    items = await asyncio.to_thread(list_pending)
    return {"pending": items}


@router.post("/app-dispatch/{dispatch_id}/ack")
async def cowork_app_dispatch_ack(dispatch_id: str) -> dict:
    """Kvittér en app-dispatch som udført via app_dispatch_store.ack i to_thread.
    Returnerer {"status": "ok"|"unknown", "dispatch_id": ...}."""
    from core.services.app_dispatch_store import ack
    ok = await asyncio.to_thread(ack, dispatch_id)
    return {"status": "ok" if ok else "unknown", "dispatch_id": dispatch_id}


# ── Nexus-observability (læseflade for ekstern AI-aktivitet) ───────────────
# `nexus_observability.snapshot()` fandtes kun som MCP-værktøj og operation.
# Desk-fladen ExternalWorkforcePanel kalder `/cowork/nexus/observability`; uden
# denne rute fik den 404 og viste tomt, selv om projektionen var bygget.

@router.get("/nexus/observability")
async def cowork_nexus_observability(
    correlation_id: str = "", principal_id: str = "", limit: int = 20,
) -> dict:
    """Read-only Nexus-projektion for den indloggede owner.

    Owner-only: fladen viser eksterne parters trafik og mandat-afvisninger, så
    en member må ikke se den. `snapshot()` læser flere SQLite-filer og JSON —
    derfor to_thread (API'et kører med én worker; et blokerende kald fryser alt).
    """
    is_owner, _uid = _role_owner()
    if not is_owner:
        raise HTTPException(status_code=403, detail="Kun owner")
    from core.services import nexus_observability
    return await asyncio.to_thread(
        nexus_observability.snapshot,
        correlation_id=correlation_id, principal_id=principal_id, limit=limit,
    )
