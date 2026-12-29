"""POST /chat/stream/v2 — Anthropic-style SSE protokol.

Wrapper omkring eksisterende start_visible_run() der oversætter den
gamle protokol til Anthropic-style v2-protokol via translate_to_v2().

Spec: docs/superpowers/specs/2026-06-10-chat-stream-v2-design.md
Translator: core/services/visible_runs_sse_v2.py
Event-dataclasses: apps/api/jarvis_api/sse_v2_events.py

Bemærk: /chat/stream (legacy) eksisterer uændret. v2 er additiv for at
understøtte den nye jarvis-desk app der bygges sideløbende.
"""
from __future__ import annotations

import logging
import json
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, StrictInt

from apps.api.jarvis_api.routes.chat import ChatStreamRequest
from core.runtime.settings import load_settings
from core.services.chat_sessions import append_chat_message, get_chat_session, session_kind
from core.services.visible_runs import start_visible_run
from core.services.visible_runs_sse_v2 import translate_to_v2

router = APIRouter(prefix="/chat", tags=["chat"])

logger = logging.getLogger(__name__)

from core.services.flade_ack_connections import connections as _render_ack_connections


class RenderAckBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
    run_id: str = Field(min_length=1, max_length=200)
    connection_id: str = Field(min_length=1, max_length=200)
    surface_id: str = Field(min_length=1, max_length=200)
    revision: StrictInt
    nonce: str = Field(min_length=1, max_length=200)
    outcome: Literal['rendered', 'interactive_ready', 'render_failed']


def _verified_render_scope(request: Request, session_id: str, run_id: str):
    from core.identity.workspace_context import current_user_id, current_workspace_name
    from core.services.flade_render_ack_state import RunScope
    user = str(getattr(request.state, 'jarvis_user_id', '') or '')
    metadata = getattr(request.state, 'jarvis_token_metadata', None)
    from core.services.flade_render_login import request_matches
    if (not user or not isinstance(metadata, dict) or metadata.get('status') != 'verified'
            or metadata.get('principal') != user or not request_matches(request, user, current_user_id())):
        raise HTTPException(status_code=401, detail='Verified authentication required')
    from apps.api.jarvis_api.routes.chat_session_view import kraev_adgang
    kraev_adgang(session_id)
    from core.services.flade_render_ack_state import canonical_principal
    principal = canonical_principal(user) or user
    if not principal:
        raise HTTPException(status_code=404, detail='Render offer unavailable')
    try:
        return RunScope(principal, current_workspace_name() or '', session_id, run_id)
    except ValueError:
        raise HTTPException(status_code=404, detail='Render offer unavailable') from None


_LATE_POSITIVE_OUTCOMES = frozenset({'rendered', 'interactive_ready'})


def _late_positive_ack_for_terminal_run(location, scope, outcome: str) -> bool:
    """En positiv kvittering for et run der allerede er terminalt.

    Klienten kan ikke vide at run'et sluttede før kvitteringen nåede frem.
    Locatoren skal bekræfte at run'et findes i den SAMME session og er
    terminalt; ukendt eller fremmed run forbliver 404. Der registreres intet —
    forbindelsen er afkoblet og offeret væk.
    """
    return (outcome in _LATE_POSITIVE_OUTCOMES
            and getattr(location, 'lifecycle', '') == 'terminal'
            and getattr(location, 'run_id', '') == scope.run
            and getattr(location, 'session_id', '') == scope.session)


@router.post('/render-ack', status_code=204)
async def chat_render_ack(request: Request) -> Response:
    from core.services.flade_render_ack_state import Ticket, enabled
    if not enabled():
        raise HTTPException(status_code=404, detail='Render offer unavailable')
    raw = bytearray()
    async for chunk in request.stream():
        if len(chunk) > 4096 - len(raw):
            raise HTTPException(status_code=413, detail='Invalid render report')
        raw.extend(chunk)
    try:
        body = RenderAckBody.model_validate(json.loads(raw))
    except Exception:
        # Never echo validation inputs: the nonce is a short-lived secret.
        raise HTTPException(status_code=400, detail='Invalid render report') from None
    ticket = Ticket(body.surface_id, body.revision, body.nonce)
    import asyncio
    from core.services.flade_ack_authority import record_scoped
    def authorize_and_record():
        scope = _verified_render_scope(request, body.session_id, body.run_id)
        result = record_scoped(request.headers.get('authorization', ''), scope, body.connection_id,
                               ticket, body.outcome, _render_ack_connections)
        return scope, result
    scope, result = await asyncio.to_thread(authorize_and_record)
    if result == 'pending_terminal':
        _note_ack_udfald(body, 'afventer_terminal_425', scope)
        return Response(status_code=425, headers={'Cache-Control': 'no-store'})
    if result not in ('accepted', 'duplicate'):
        if body.outcome == 'render_failed':
            from core.services.flade_late_followup import deliver
            late = await asyncio.to_thread(deliver, request.headers.get('authorization', ''),
                                           scope, body.connection_id, ticket)
            if late in ('accepted', 'duplicate'):
                _note_ack_udfald(body, f'persisteret_sen_evidens_{late}', scope)
                return Response(status_code=204, headers={'Cache-Control': 'no-store'})
            if late == 'unavailable':
                _note_ack_udfald(body, 'ikke_persisteret_503', scope)
                return Response(status_code=503, headers={'Cache-Control': 'no-store'})
            _note_ack_udfald(body, f'sen_evidens_afvist_{late}', scope)
        from core.services.run_stream_locator import locate_run
        from core.services.flade_ack_proxy import forward_to_owner
        location = await asyncio.to_thread(locate_run, scope.run)
        forwarded = await forward_to_owner(location, scope, request.headers.get('authorization', ''), body.model_dump())
        if forwarded == 'pending_terminal':
            _note_ack_udfald(body, 'afventer_terminal_425', scope)
            return Response(status_code=425, headers={'Cache-Control': 'no-store'})
        if not forwarded:
            if _late_positive_ack_for_terminal_run(location, scope, body.outcome):
                import time
                # Q (24/12-2026): en ægte, uudløbet terminal-ticket registrerer observationen (monotont, uden at genåbne turen eller
                # udløse et modelkald). Alt andet er uændret: kvitteret 204 og kasseret.
                from core.services.flade_late_positive import record as _record_late_positive
                late = await asyncio.to_thread(_record_late_positive, request.headers.get('authorization', ''),
                                               scope, body.connection_id, ticket, body.outcome)
                if late in ('accepted', 'duplicate'):
                    _note_ack_udfald(body, f'sen_positiv_registreret_{late}', scope)
                    return Response(status_code=204, headers={'Cache-Control': 'no-store'})
                logger.info('render-ack: sen positiv kvittering ignoreret outcome=%s lifecycle=%s ts=%.3f',
                            body.outcome, location.lifecycle, time.time())
                _note_ack_udfald(body, 'sen_positiv_IKKE_registreret_204', scope)
                return Response(status_code=204, headers={'Cache-Control': 'no-store'})
            _note_ack_udfald(body, 'ukendt_tilbud_404', scope)
            raise HTTPException(status_code=404, detail='Render offer unavailable')
        _note_ack_udfald(body, 'videresendt_til_ejerproces_udfald_ukendt_her', scope)
        return Response(status_code=204, headers={'Cache-Control': 'no-store'})
    _note_ack_udfald(body, f'observation_accepteret_i_aktiv_tur_{result}', scope)
    return Response(status_code=204, headers={'Cache-Control': 'no-store'})


def _note_ack_udfald(body, niveau: str, scope) -> None:
    """Tre ting må ikke forveksles: (1) ACK MODTAGET (HTTP-svaret), (2) observation ACCEPTERET (aktiv tur, i hukommelsen + ticketens observation) og
    (3) evidens PERSISTERET (`failure_context`, kun `persisteret_sen_evidens_*`). 204 alene beviser kun (1). Rå, ikke-hemmelig log: ingen nonce/bearer."""
    try:
        # B0/ACK-log (26/12-2026, fase 0B): klient/fladetype som ukendt,
        # indtil klienten sender identifikation — se flade_ack_stream.
        logger.info('render-ack: udfald klient=ukendt fladetype=ukendt outcome=%s niveau=%s '
                    'run=%s surface=%s rev=%s ts=%.3f',
                    body.outcome, niveau, scope.run, str(body.surface_id)[:24], body.revision, time.time())
    except Exception:  # noqa: BLE001 — logning maa aldrig aendre svaret
        pass


def _render_offer_stream(source, request: Request | None, session_id: str, run_id: str, *, terminal_subscriber=None, terminal_origin=None):
    """Opt in only a verified, authorized client; capability is not identity."""
    from core.services.flade_render_ack_state import enabled
    if request is None or request.headers.get('X-Jarvis-Render-Ack') != 'v1' or not enabled():
        return source
    try:
        scope = _verified_render_scope(request, session_id, run_id)
    except HTTPException:  # ikke-verificeret render-ack-scope falder tilbage til standardstrøm uden offers
        return source
    from apps.api.jarvis_api.routes.flade_ack_stream import with_private_offers
    return with_private_offers(source, scope, _render_ack_connections, terminal_subscriber=terminal_subscriber, terminal_origin=terminal_origin)


def _deferred_render_offer_stream(source, request: Request | None, session_id: str, *, stream_capability: object = None):
    from core.services.flade_render_ack_state import enabled
    if request is None or request.headers.get('X-Jarvis-Render-Ack') != 'v1' or not enabled():
        return source
    try:
        scope = _verified_render_scope(request, session_id, 'pending')
    except HTTPException:  # ikke-verificeret render-ack-scope falder tilbage til standardstrøm uden offers
        return source
    from apps.api.jarvis_api.routes.flade_ack_stream import with_deferred_private_offers
    return with_deferred_private_offers(source, scope, _render_ack_connections, stream_capability=stream_capability)


def udled_tool_scope(mode: str, kind: str | None) -> str:
    """Mode + samtalens art → tool-scope. Ren funktion, så reglen kan testes.

    `mode` er per TUR og kommer fra klienten. `kind` er samtalens vedvarende
    art fra databasen. Reglen (24/9-2026):

    * ``mode="code"`` → code. Klienten beder om det.
    * ``mode="chat"`` → chat — MED MINDRE samtalen er en code-samtale.
      Målt 24/9: mobilen satte mode fra «Fuld adgang»-indstillingen (hvis
      standard er 'samtale'), ikke fra fladen. En code-samtale bundet til
      repoet sendte derfor ``mode='chat'`` på hver besked, og både
      skærmbilledet og hele computer-use-gruppen blev afvist af broen — i en
      samtale der ellers VAR code.
    * tom/ukendt mode → code hvis samtalen er code, ellers ubegrænset ("").

    Mode kan altså HÆVE (chat-samtale + fuld adgang = code), men ikke SÆNKE
    en code-samtale: fladen er gulvet. Enheds-reglen håndhæves af kalderen.
    """
    m = (mode or "").strip().lower()
    er_code = (kind or "").strip().lower() == "code"
    if m == "code":
        return "code"
    if m == "chat":
        return "code" if er_code else "chat"
    return "code" if er_code else ""


# ── Ollama model-name resolution (2026-07-23) ────────────────────────────────
# Clients (esp. the jarvis-code selector) may send a bare cloud-model name
# ("glm-5.2") while ollama registers it with a tag ("glm-5.2:cloud"). A bare name
# ollama doesn't know → "model not found" → no response. Resolve to the real tag.
import time as _t_ollama
_OLLAMA_TAGS_CACHE: dict = {"ts": 0.0, "tags": set()}
_OLLAMA_TAGS_TTL_S = 120.0

# Give-up efter ~24s tavshed på SSE-subscriberen. Tærsklen er en TÆLLING af tomme
# polls og SKAL følge poll-intervallet i _subscribe (15ms): 1600 × 15ms ≈ 24s.
# Før 29/9-2026 var den 300, kalibreret til dengang idle-stien sov 80ms.
_IDLE_GIVEUP_POLLS = 1600


def _ollama_model_tags() -> set:
    """Set of model names ollama currently serves. Cached 120s; fail-open (empty set)."""
    now = _t_ollama.monotonic()
    cached = _OLLAMA_TAGS_CACHE.get("tags") or set()
    if cached and (now - float(_OLLAMA_TAGS_CACHE.get("ts") or 0)) < _OLLAMA_TAGS_TTL_S:
        return cached
    tags: set = set()
    try:
        import json as _json
        import urllib.request as _u
        base = "http://127.0.0.1:11434"
        try:
            _b = str(getattr(load_settings(), "embed_ollama_base_url", "") or "").strip()
            if _b:
                base = _b.rstrip("/")
        except Exception:
            pass
        with _u.urlopen(base + "/api/tags", timeout=3) as _r:
            data = _json.loads(_r.read())
        tags = {str(m.get("name") or "").strip() for m in (data.get("models") or []) if m.get("name")}
    except Exception:
        pass
    if tags:
        _OLLAMA_TAGS_CACHE.update(ts=now, tags=tags)
    return _OLLAMA_TAGS_CACHE.get("tags") or set()


def _resolve_ollama_model_name(model: str) -> str:
    """Resolve a (possibly bare) ollama model name to an actually-served tag.
    'glm-5.2' → 'glm-5.2:cloud' when that variant exists. Fail-open: returns the
    input unchanged if ollama is unreachable or no better match is found."""
    m = (model or "").strip()
    if not m:
        return m
    tags = _ollama_model_tags()
    if not tags or m in tags:
        return m
    for _cand in (f"{m}:cloud", f"{m}:latest"):
        if _cand in tags:
            return _cand
    return m


# ── Path B: local-tool-result submission ─────────────────────────────────────
# The server owns the code-lane transcript and pauses the run at a tool_call; the
# local jarvis-code client executes it and POSTs the result here, correlated by
# call_id. Resolves the waiting run via local_tool_broker. See that module + Path B.
class _ToolResultItem(BaseModel):
    call_id: str
    content: str = ""
    is_error: bool = False
    #: Hvordan kaldet endte, naar klienten selv kan se det: "partial" (noget
    #: blev udfoert) eller "unknown_outcome" (klienten ved det ikke). Uden
    #: feltet kunne klienten kun sige ok/fejl, saa et afbrudt kald midt i en
    #: mutation blev laest som «fejlede» og inviterede til et gentag oven paa
    #: en mulig virkning (arkitekt-fund 8, 8/12-2026).
    kind: str = ""


class _ToolResultsBody(BaseModel):
    session_id: str
    results: list[_ToolResultItem]


@router.post("/tool_results")
async def chat_tool_results(body: _ToolResultsBody) -> dict:
    """Client submits locally-executed tool results; resolve the paused visible run."""
    from core.services import local_tool_broker
    resolved = 0
    for item in body.results:
        # Sessionen foelger med (7/12-2026): uden den kunne et svar afgoere et
        # kald der blev registeret for en ANDEN session — identiteten bandt
        # resultatet til den forkerte ejer, og et kendt call_id var nok.
        if local_tool_broker.resolve(item.call_id, item.content,
                                     is_error=item.is_error,
                                     session_id=body.session_id,
                                     kind=item.kind):
            resolved += 1
    return {"resolved": resolved, "total": len(body.results), "session_id": body.session_id}


# ── Prewarm-on-return: session-bevidst DeepSeek prefix-cache-varme ────────────
# ROD (målt 2026-07-21): DeepSeeks prefix-cache af en sessions [system][historik]
# udløber i pauser (~30-120 min) → første besked efter en pause prefiller hele
# ~32k-prompten fra bunden (16-48% hit vs 86-88% varm) = de oplevede >10s. Både
# desk (composer-fokus) og jarvis-code (input-fokus) kalder dette endpoint når
# brugeren vender tilbage, så cachen er varm inden han trykker send. Fire-and-
# forget: returnerer straks, warm kører i baggrundstråd. Se session_prewarm.
class _WarmBody(BaseModel):
    session_id: str
    provider_choice: str = "deepseek"
    model: str = "deepseek-v4-flash"
    mode: str = ""


@router.post("/warm")
async def chat_warm(body: _WarmBody) -> dict:
    """Varm den aktive sessions prefix i DeepSeeks cache (prewarm-on-return).

    Auth-gatet som resten af /chat. Fanger den autentificerede kontekst NU (den
    tabes i baggrundstråden) og fyrer warm_session_prefix_async. Returnerer straks
    så klienten aldrig blokeres. Kun deepseek + eksisterende session varmes; alt
    andet no-op'er lydløst (medlemmer på ollama har ingen prefix-cache at varme)."""
    from core.identity.workspace_context import (
        current_user_id, current_role, effective_role, current_workspace_name,
    )
    sid = str(body.session_id or "").strip()
    if not sid:
        return {"status": "skipped", "reason": "no-session"}
    if get_chat_session(sid) is None:
        return {"status": "skipped", "reason": "unknown-session"}
    try:
        _role = effective_role() or current_role() or "owner"
    except Exception:
        _role = "owner"
    from core.services.session_prewarm import warm_session_prefix_async
    from core.services.session_tool_scope import prewarm_scopes
    for _scope in prewarm_scopes(sid, str(body.mode or "").strip().lower()):
        warm_session_prefix_async(
            sid,
            provider=str(body.provider_choice or "deepseek"),
            model=str(body.model or "deepseek-v4-flash"),
            user_id=current_user_id() or "",
            role=_role,
            workspace_name=current_workspace_name() or "bjorn",
            tool_scope=_scope,
        )
    return {"status": "warming", "session_id": sid}


def maybe_handle_override(text: str, session_id: str) -> dict | None:
    """Owner-override (§6.3) i webchat/desk-kanalen: `!override <TOTP>` /
    `!revoke-override`. Wiret her ligesom discord/telegram-gatewayen — ellers
    aktiverer Bjørns override ALDRIG remote, og operator-tools i en member-session
    (fx hans mors Mac) forbliver tool_not_permitted (root cause, Bjørn 2026-06-21).

    Thin wire; ren TOTP-logik i override_command. Returnerer handler-dict'et (med
    `reply`) hvis teksten ER en override-kommando, ellers None (normal tur kører).
    Best-effort: en fejl må aldrig spærre normal chat → returnér None ved exception.
    """
    try:
        from core.services.override_command import handle_override_command
        from core.identity.users import get_owner, get_totp_seed
        _owner = get_owner()
        _seed = get_totp_seed(discord_id=_owner.discord_id) if _owner else ""
        return handle_override_command(text or "", session_id=session_id, owner_seed=_seed)
    except Exception:
        return None


def _override_v2_response(
    reply: str, *, session_id: str, model: str, provider: str, lane: str
) -> StreamingResponse:
    """Byg et minimalt men protokol-korrekt v2-SSE-svar for en override-kvittering,
    så turen kortsluttes uden et LLM-run (klienten forlader kun 'working' på
    message_stop — derfor SKAL hele sekvensen emitteres)."""
    from apps.api.jarvis_api.sse_v2_events import (
        MessageStart, ContentBlockStart, ContentBlockDelta,
        ContentBlockStop, MessageDelta, MessageStop,
    )

    async def _gen():
        yield MessageStart(run_id="override", model=model, provider=provider,
                           lane=lane, session_id=session_id).to_sse_line()
        yield ContentBlockStart(index=0, block_type="text").to_sse_line()
        yield ContentBlockDelta(index=0, delta_type="text_delta", content=reply).to_sse_line()
        yield ContentBlockStop(index=0).to_sse_line()
        yield MessageDelta(stop_reason="end_turn").to_sse_line()
        yield MessageStop().to_sse_line()

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Stream-Protocol": "v2-anthropic",
            "X-Run-Id": "override",
        },
    )


def _skipped_v2_response(
    reason: str, reaction: str, *, session_id: str, model: str, provider: str, lane: str,
    message_id: str = "", reaction_registered: bool = False,
) -> StreamingResponse:
    """Protokol-korrekt v2-SSE-svar for en sprunget tur (ingen content-blok).

    Klienten forlader kun 'working' på message_stop — derfor SKAL hele
    sekvensen emitteres, præcis som override-kvitteringen. Forskellen:
    der åbnes INGEN content-blok, så der vises ingen assistent-boble.
    `reply_skipped` er en system_event-kind (dokumenteret i SystemEvent).
    Klienter der ikke kender den, ignorerer den. Ingen assistent-række
    persisteres — stilhed er stilhed, ikke et tomt svar.

    `run_id="skipped"` er et sentinel, ikke et run: det må aldrig
    subscribes, genoptages, cancelles eller steeres (se SystemEvent).
    `message_id` er den ægte korrelation (den persisterede brugerbesked).
    `reaction` er kun sat når `reaction_registered` er sand — en tom
    reaktion betyder "ingen reaktion", aldrig "registrering fejlede i det
    skjulte".
    """
    from apps.api.jarvis_api.sse_v2_events import (
        MessageStart, MessageDelta, MessageStop, SystemEvent,
    )

    async def _gen():
        yield MessageStart(run_id="skipped", model=model, provider=provider,
                           lane=lane, session_id=session_id).to_sse_line()
        yield SystemEvent(kind="reply_skipped", payload={
            "reason": reason, "reaction": reaction,
            "message_id": message_id,
            "reaction_registered": bool(reaction_registered),
        }).to_sse_line()
        yield MessageDelta(stop_reason="end_turn").to_sse_line()
        yield MessageStop().to_sse_line()

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Stream-Protocol": "v2-anthropic",
            "X-Run-Id": "skipped",
        },
    )


def _dedup_receipt_v2_response(
    *, session_id: str, client_message_id: str, message_id: str,
    run_id: str, state: str, outcome: str, model: str, provider: str, lane: str,
) -> StreamingResponse:
    """Saerskilt verificerbar kvittering for en dedup-replay (PR #66).

    Foer genbrugte replay reply_skipped-sekvensen, og mobilen kunne ikke
    skelne den fra en sprunget tur: ingen onRunId, ingen onAccepted, koeen
    blokerede i 30 s. Kvitteringen her er bundet til session,
    client_message_id og det originale besked-id, og klienten verificerer
    alle tre mod sin egen foresporgsel, foer den fjerner koeeposten.
    `run_id="skipped"` i message_start er et sentinel, aldrig et aktivt run;
    det originale run-id baeres kun som data i kvitteringen.
    """
    from apps.api.jarvis_api.sse_v2_events import (
        MessageStart, MessageDelta, MessageStop, SystemEvent,
    )

    async def _gen():
        yield MessageStart(run_id="skipped", model=model, provider=provider,
                           lane=lane, session_id=session_id).to_sse_line()
        yield SystemEvent(kind="dedup_receipt", payload={
            "version": 1,
            "session_id": session_id,
            "client_message_id": client_message_id,
            "message_id": message_id,
            "run_id": run_id,
            "state": state,
            "outcome": outcome,
        }).to_sse_line()
        yield MessageDelta(stop_reason="end_turn").to_sse_line()
        yield MessageStop().to_sse_line()

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Stream-Protocol": "v2-anthropic",
            "X-Run-Id": "skipped",
        },
    )


def _klient_katalog(http_request) -> str | None:
    """Klientens annoncerede UI-katalogversion (None = ingen handshake)."""
    from core.services.ui_catalog_version import raw_header_for_request
    return raw_header_for_request(http_request)


def _katalog_svar(http_request) -> dict[str, str]:
    """Handshake-svar til klienten (cards|text + understøttede versioner)."""
    from core.services.ui_catalog_version import response_headers
    return response_headers(http_request)


@router.post("/stream/v2")
async def chat_stream_v2(request: ChatStreamRequest, http_request: Request = None) -> StreamingResponse:
    """Anthropic-style streaming alternative til /chat/stream.

    Konsumerer samme request-format, men producerer Anthropic-protokol:
    message_start → content_block_start(text) → content_block_delta(text_delta)*
    → content_block_stop → message_delta → message_stop, med ping
    hver 5 sek og system_event-wrappede Jarvis-specifikke events.
    """
    session_id = request.session_id.strip()
    if not session_id:
        raise HTTPException(
            status_code=400, detail="session_id must be a non-empty string"
        )
    if get_chat_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    from core.identity.session_access import maa_tilgaa_session
    if not maa_tilgaa_session(session_id):
        raise HTTPException(status_code=403, detail="Ikke din samtale")

    # Afvis før vedhæftninger, lagring og kortslutninger. En afvist
    # Code-tur må ikke optræde som en sendt besked efter genindlæsning.
    # Mode → tool-scope. "chat" begrænser værktøjs-listen til samtale-
    # allowlisten (se core.tools.tool_scoping). Andre modes / tom = ubegrænset
    # (rolle-filter gælder stadig).
    _m = (request.mode or "").strip().lower()
    # Samtalens ART hentes ét felt — ikke hele historikken (se `session_kind`).
    # Fejler opslaget, fortsætter vi uden den: en læsefejl må ikke låse en
    # samtale, og `mode` alene er den adfærd vi havde før.
    _kind: str | None = None
    try:
        _kind = session_kind(session_id)
    except Exception:  # DB utilgængelig → kør uden art: mode alene er den gamle adfærd, og en læsefejl må ikke låse en samtale
        _kind = None
    _tool_scope = udled_tool_scope(_m, _kind)
    # Enheds-reglen (19/9-2026, Codex' fjernstyring): er den tændt og er denne
    # enhed ikke tilføjet i desk, afvises code mode med en forklaring — og en
    # TOM mode (= ubegrænset, altså også kode-værktøjerne) bliver til chat.
    # Ellers kunne en klient bare udelade mode og få det hele.
    #
    # 403 gælder kun når klienten BAD om code (`mode="code"`). Er scopet hævet
    # fordi samtalen ER en code-samtale, falder den tilbage til chat i stedet:
    # en enhed der ikke må bruge code skal ikke kunne låse sin egen samtale
    # ved at stå i den — og den har ikke bedt om code i denne tur.
    if _tool_scope != "chat":
        from core.identity.kode_adgang import KODE_NAEGTET, kode_tilladt
        if not kode_tilladt(session_id):
            if _m == "code":
                raise HTTPException(status_code=403, detail=KODE_NAEGTET)
            _tool_scope = "chat"

    attachment_principal = ""
    if request.attachment_ids:
        from core.services.attachment_authorization import pilot_enabled, require_session_attachments, verified_principal
        if pilot_enabled():
            attachment_principal = verified_principal(http_request)
            require_session_attachments(session_id, attachment_principal, request.attachment_ids)

    # Prepend attachment-direktiv-blok (delt helper med v1) så Jarvis ser billeder
    # via analyze_image. Empty-check sker på effective_message → billede-kun virker.
    from apps.api.jarvis_api.routes.attachments import apply_attachment_context
    effective_message = apply_attachment_context(request.message, request.attachment_ids,
                                                 session_id=session_id, principal=attachment_principal)

    if not (effective_message or "").strip():
        raise HTTPException(
            status_code=400,
            detail="message must not be empty or whitespace-only",
        )

    print(
        f"[chat/stream/v2] session={session_id[:20]} "
        f"message_len={len(effective_message)} "
        f"attachments={list(request.attachment_ids or [])}",
        flush=True,
    )

    from core.identity.workspace_context import current_user_id
    _uid = current_user_id() or None
    # END-TO-END TURN TRACE (gated: touch /tmp/jarvis-turn-trace). Marks the moment
    # jarvis-desk's send is registered by the visible lane — the true start of the
    # route. Full timeline (request_in → assembly → prompt_leaves → deepseek
    # first_token/done → response_landed) dumps to /tmp/jarvis-turn-trace-dumps.
    try:
        from core.services import turn_trace as _tt_route
        _tt_route.start(f"desk send session={session_id[:12]} len={len(effective_message)}")
        _tt_route.mark("request_in", "chat_stream_v2 (desk send registered)")
    except Exception:
        pass
    # Vedhæftninger som blokke PÅ beskeden. Uden dette forsvandt billeder man
    # havde sendt, så snart samtalen blev genindlæst: filen lå på disken, men
    # intet knyttede den til en bestemt besked (channel_attachments har
    # session_id, ikke message_id). Blokkene bærer kun en reference — billedet
    # hentes over det user-scopede /attachments/image/{id}.
    _att_json = None
    try:
        from apps.api.jarvis_api.routes.attachments import get_attachment_meta_dicts
        from core.services.attachment_blocks import user_message_content_json
        _att_json = user_message_content_json(
            get_attachment_meta_dicts(list(request.attachment_ids or []),
                                      session_id=session_id, principal=attachment_principal)
        )
    except HTTPException:
        raise
    except Exception:
        _att_json = None  # aldrig blokere en besked på en visnings-detalje

    # Paste-proveniens (P1): server-skrevet blok i content_json for de referencer
    # der faktisk findes i den indloggedes egen store. Rå tekst-markøren er ikke
    # autoritativ — kun blokken er.
    try:
        from core.services.paste_provenance import merge_user_content_json
        _att_json = merge_user_content_json(_att_json, request.message, user_id=_uid or "")
    except Exception as exc:
        logger.warning("paste-proveniens blev ikke skrevet: %s", exc)

    # Server-dedup for offline-koeen: reservationen sker FOER append/run,
    # saa en retry efter tabt kvittering aldrig sender beskeden to gange.
    _dedup_id = (getattr(request, "client_message_id", "") or "").strip()
    if _dedup_id:
        if len(_dedup_id) > 200 or not _uid:
            raise HTTPException(status_code=400, detail="client_message_id ugyldig")
        from core.services.outbox_dedup import reserver as _dedup_reserver
        _dedup = _dedup_reserver(
            _uid, _dedup_id, session_id, request.message, request.attachment_ids,
            controls={
                "approval_mode": request.approval_mode,
                "thinking_mode": request.thinking_mode,
                "mode": request.mode,
                "research_mode": bool(request.research_mode),
                "model": request.model,
                "provider_choice": request.provider_choice,
                "plan_mode": bool(request.plan_mode),
                "local_tool_exec": bool(request.local_tool_exec),
            },
        )
        if _dedup["status"] != "ny" and _dedup["status"] != "replay":
            # Maskinlaesbar skelnen: pending/ukendt er retryable, konflikt og
            # udloebet vindue er permanente. Klienten skal ikke parse prosa.
            raise HTTPException(
                status_code=409,
                detail={"code": _dedup["code"], "retryable": _dedup["retryable"],
                        "state": _dedup["state"]},
            )
        if _dedup["status"] == "replay":
            # Oprindelig kvittering igen — intet nyt append, intet nyt run.
            return _dedup_receipt_v2_response(
                session_id=session_id, client_message_id=_dedup_id,
                message_id=_dedup["message_id"], run_id=_dedup["run_id"],
                state=_dedup["state"], outcome=_dedup["outcome"],
                model=load_settings().visible_model_name,
                provider=load_settings().visible_model_provider,
                lane=load_settings().primary_model_lane,
            )

    _user_msg = append_chat_message(
        session_id=session_id,
        role="user",
        content=request.message,
        user_id=_uid,
        content_json=_att_json,
    )
    if _dedup_id:
        try:
            # Append er ikke en kvittering: posten er 'appended', indtil
            # accepteret arbejde eller proven terminal registreres nedenfor.
            from core.services.outbox_dedup import registrer_besked as _dedup_registrer
            _dedup_registrer(_uid, _dedup_id, str((_user_msg or {}).get("id") or ""))
        except Exception:
            logger.warning("outbox-dedup besked-registrering fejlede", exc_info=True)

    # Besked-id'et foelger atomisk med accept/terminal-overgangen, saa et
    # brud mellem registrering og accept aldrig giver en kvittering uden
    # besked (Codex PR #66: direkte pending -> accepted afvises).
    _dedup_message_id = str((_user_msg or {}).get("id") or "")

    def _dedup_terminal(outcome: str) -> None:
        if not _dedup_id:
            return
        try:
            from core.services.outbox_dedup import terminal_uden_run
            terminal_uden_run(_uid, _dedup_id, outcome,
                              message_id=_dedup_message_id)
        except Exception:
            logger.warning("outbox-dedup terminal-registrering fejlede", exc_info=True)

    def _dedup_accepter(run_id: str = "", outcome: str = "") -> None:
        if not _dedup_id:
            return
        try:
            from core.services.outbox_dedup import accepter
            accepter(_uid, _dedup_id, run_id=run_id, outcome=outcome,
                     message_id=_dedup_message_id)
        except Exception:
            logger.warning("outbox-dedup accept-registrering fejlede", exc_info=True)

    # Paste-store (spec 2026-07-09): den PERSISTEREDE besked beholder den kompakte
    # `[paste:<id> +N linjer]`-reference (kompakt historik), men modellen ser som
    # default den FULDE paste-tekst. Ekspandér referencer FØR runnet. Flag
    # `paste_inline_to_model` (default ON) styrer det; ukendt id → behold referencen
    # (degradér, crash aldrig). Ingen reference → identitet (no-op).
    try:
        from core.services.paste_store import project_paste_for_model
        model_message = project_paste_for_model(effective_message)
    except Exception:
        model_message = effective_message
    # Valgt flade: kompakt serververificeret reference, kun til modellens besked.
    if getattr(request, "selected_surface", None):
        from core.services.selected_surface_ref import apply_selected_surface
        from core.services.attachment_authorization import verified_principal, require_session_owner
        try:
            require_session_owner(session_id, verified_principal(http_request))
        except HTTPException:
            pass  # Unverified or foreign selections never become model context.
        else:
            model_message = apply_selected_surface(model_message, request.selected_surface, session_id)
    # Samtykke-klassifikatoren maa kun se hans EGNE ord — ekspansionen ovenfor
    # sletter markoeren, saa indsat tredjepartstekst ellers blev til en regel.
    try:
        from core.services.paste_store import own_text_without_pastes
        _consent_text = own_text_without_pastes(effective_message)
    except Exception:
        _consent_text = None

    # `@sti` i beskeden (22/11-2026): uden dette er file_mention_resolver død kode, og
    # en mention når modellen som rå tekst den kan tage for filindhold. Opløsningen
    # læser bytes fra disk og mærker dem som server-læste. Fejler den — ukendt,
    # tvetydig eller for stor fil — passerer beskeden uændret: en tastefejl i en
    # mention må ikke dræbe turen, og et gæt på filens indhold er værre end ingen fil.
    if "@" in model_message:
        try:
            from core.services.file_mention_resolver import resolve_file_mentions
            model_message = resolve_file_mentions(model_message, session_id=session_id)
        except Exception as exc:
            logger.warning("fil-mention blev ikke opløst: %s", exc)

    # Load model/provider/lane settings så vi kan inkludere dem i
    # message_start metadata (klienten skal bruge dem til at display'e
    # "kører på X-model" + til debugging).
    settings = load_settings()

    # Owner-override (§6.3) — TOTP-verificeret elevering fra denne (evt. member-)
    # session. SKAL ligge FØR run-start: en `!override <kode>` kortsluttes med en
    # kvittering og kører ALDRIG et LLM-run. Dette er Bjørns remote kill-switch/
    # kontrol — uden denne wiring aktiverede den aldrig i app-kanalen.
    _ov = maybe_handle_override(request.message, session_id)
    if _ov is not None:
        _reply = str(_ov.get("reply") or "")
        try:
            append_chat_message(session_id=session_id, role="assistant",
                                content=_reply, user_id=None)
        except Exception:
            pass
        _dedup_terminal("override")
        print(f"[chat/stream/v2] override-kommando: session={session_id[:20]} "
              f"ok={_ov.get('ok')} action={_ov.get('action') or _ov.get('reason')}", flush=True)
        return _override_v2_response(
            _reply, session_id=session_id,
            model=settings.visible_model_name,
            provider=settings.visible_model_provider,
            lane=settings.primary_model_lane,
        )

    # Normal besked i en ELEVET session → forny override-vinduet (5 min rullende).
    # KRITISK (Bjørn 2026-06-21): uden dette udløber 90s-startvinduet midt i en
    # operator-sekvens og operator-tools/sudo låses igen ("virker én gang, så blok").
    # effective_role()'s egen touch() kører i den lossy executor-kontekst (session_id/
    # rolle-flip) og fornyer ikke pålideligt — her har vi det korrekte session_id.
    try:
        from core.services import override_store as _ovs
        if _ovs.is_active(session_id):
            _ovs.touch(session_id)
    except Exception:
        pass

    # Identity-guard & session-lock (spec 2026-06-21): kør FØR LLM. Låst session/
    # konto eller et uverificeret identitets-claim ("jeg hedder Bjørn" i en andens
    # session) → kortslut med kvittering, intet LLM-run. Override-blokken ovenfor
    # kører FØRST, så owner altid kan komme til (og låse op igen).
    try:
        from core.services import identity_guard as _ig
        _guard = _ig.guard_incoming(request.message, session_id=session_id, user_id=_uid or "")
    except Exception:
        _guard = None
    if _guard is not None:
        _greply = str(_guard.get("reply") or "")
        try:
            append_chat_message(session_id=session_id, role="assistant",
                                content=_greply, user_id=None)
        except Exception:
            pass
        _dedup_terminal("identity_guard")
        print(f"[chat/stream/v2] identity-guard: session={session_id[:20]} "
              f"action={_guard.get('action')}", flush=True)
        return _override_v2_response(
            _greply, session_id=session_id,
            model=settings.visible_model_name,
            provider=settings.visible_model_provider,
            lane=settings.primary_model_lane,
        )

    # Skip-reply (Bjørn 2026-12-09: svar kun når der er noget at svare
    # på): samme beslutning som Discord-kanalen. En ren kvittering
    # starter INTET run og persisterer INGEN assistent-række — svaret er
    # et protokol-korrekt v2-stream uden content-blok, så klienten ikke
    # viser en tom boble (streamReducer: message_start sætter kun
    # status 'working'; message_stop finaliserer kun eksisterende
    # blokke; ukendte system_event-kinds ignoreres). Emoji-kvitteringen
    # registreres via den eksisterende registrer_jarvis_reaktion og kan
    # hentes via GET /sessions/{id}/assistant-reactions.
    # Kører EFTER override- og identity-guard, så de aldrig rammes.
    # V2 (del A): beslutningen kræver en medsendt kontekst — uden den
    # svares der altid. Konteksten samles her, EFTER at brugerbeskeden er
    # persisteret (se samle_svar_kontekst).
    # RETTET efter GPT's PR #29-review (P1): konteksten forankres på den
    # præcise persisterede message_id — uden den er historikken ikke
    # bevist at dække den indkommende besked, og der svares.
    # En fejl i BESLUTNINGEN må aldrig spærre turen: så svares der som
    # normalt (beslutningen fejler fail-closed til svar).
    # Reaktionen er GARANTIEN, ikke pynten (Bjørn 10/12-2026): tier jeg
    # uden at der landede et spor, er der ingen forskel på «Jarvis valgte
    # stilhed» og «Jarvis var der ikke» — og så gør jeg min egen
    # tilstedeværelse til noget brugeren skal gætte om. Kan reaktionen
    # ikke registreres, SVARER jeg derfor i stedet for at tie. Undtagelse:
    # har brugeren selv slået reaktioner fra, har de fravalgt gestussen —
    # ikke svaret — og stilheden står.
    # Reaktionen påstås kun i SSE når registreringen returnerede ok.
    # Brugerens fravalg (message_reactions_enabled == False) undertrykker
    # både registrering og påstand; stilheden står stadig.
    _besked_id = str((_user_msg or {}).get("id") or "")
    try:
        from core.services.reply_decision import decide_reply, samle_svar_kontekst
        _beslutning = decide_reply(
            effective_message,
            has_attachments=bool(request.attachment_ids),
            context=lambda: samle_svar_kontekst(session_id, message_id=_besked_id),
        )
    except Exception:
        _beslutning = None
    if _beslutning is not None and not _beslutning.reply:
        _reaktion = str(_beslutning.reaction or "")
        _registreret = False
        # Fravalg: samme autoritative resolver som react_to_message
        # bruger (reply_decision.reaktion_er_tillaadt). RETTET efter
        # GPT's PR #29-review (P1): fail-closed til INGEN reaktion ved
        # ukendt præference, manglende _uid eller læsefejl — den gamle
        # kode defaultede til True og kunne ignorere et opt-out.
        # Stilheden står uanset: den er selvstændigt berettiget af
        # decide_reply (kontekst + whitelist), ikke af reaktionen.
        # `reaction_registered` i SSE betyder DB-registreret — ikke
        # levering til Discord (se discord_gateway.py).
        _reaktioner_til = False
        if _reaktion:
            from core.services.reply_decision import reaktion_er_tillaadt

            _reaktioner_til = reaktion_er_tillaadt(_uid)
        if _reaktion and _reaktioner_til:
            try:
                from core.services.message_feedback import registrer_jarvis_reaktion
                _reg = registrer_jarvis_reaktion(
                    message_id=_besked_id,
                    session_id=session_id,
                    scope_user_id=_uid or "",
                    reaction=_reaktion,
                )
                _registreret = str((_reg or {}).get("status") or "") == "ok"
                if not _registreret:
                    logger.warning(
                        "chat/stream/v2: reaktion ikke registreret (%s), påstår den ikke i SSE",
                        str((_reg or {}).get("error") or "ukendt fejl")[:200],
                    )
            except Exception:
                logger.warning("chat/stream/v2: reaktion kunne ikke registreres", exc_info=True)
        _reaktion_ud = _reaktion if _registreret else ""
        # GARANTIEN (Bjørn 10/12-2026): stilhed uden et landede spor er et
        # hul, ikke en gestus. Reglen selv bor i spring_er_garanteret, så den
        # kan testes uden at starte routen.
        from core.services.reply_decision import spring_er_garanteret

        _kan_tie = spring_er_garanteret(
            _reaktion,
            reaktioner_tillaadt=_reaktioner_til,
            registreret=_registreret,
        )
        if not _kan_tie:
            logger.warning(
                "chat/stream/v2: reaktion ikke registreret — svarer i stedet for "
                "at tie uden spor (reason=%s)",
                _beslutning.reason,
            )
        else:
            _dedup_terminal(f"reply_skipped:{_beslutning.reason}")
            print(f"[chat/stream/v2] springer svar over ({_beslutning.reason}) session={session_id[:20]}", flush=True)
            return _skipped_v2_response(
                _beslutning.reason, _reaktion_ud,
                session_id=session_id,
                model=settings.visible_model_name,
                provider=settings.visible_model_provider,
                lane=settings.primary_model_lane,
                message_id=_besked_id,
                reaction_registered=_registreret,
            )

    # ÉT scope pr. SESSION (16/11-2026). Denne rute udleder chat/code, mens den
    # ældre rute sender "" (ubegrænset) for ejeren — samme samtale fik derfor
    # 38 ↔ 110 værktøjer mellem to ture, og hvert skift gjorde hele præfikset
    # koldt: målt 58,7 % cache-hit på runden efter et skift mod 96,6 % ellers.
    # Et eksplicit mode vinder stadig og bliver den nye faste værdi.
    try:
        from core.services.session_tool_scope import resolve_scope
        _tool_scope = resolve_scope(session_id, _tool_scope)
    except Exception as _scope_exc:  # scope-opslaget er en optimering: fejler det, kører turen med rutens eget scope
        logger.warning("chat_stream_v2: kunne ikke fastgøre scope: %s", _scope_exc)
    # Path B (server-owned transcript, LOCAL tool execution): only honoured in code
    # scope — the jarvis-code client is the one that runs the tools locally. Default
    # OFF everywhere → existing clients are byte-identical.
    _local_exec = bool(getattr(request, "local_tool_exec", False)) and _tool_scope == "code"

    # Plan mode er en code-mode-undertilstand, ikke tekst i brugerbeskeden.
    # Afvis et forkert scope tydeligt i stedet for at lade UI'et love en mode
    # serveren ikke håndhæver. Valget persisteres pr. session, så reconnect og
    # recovery ikke genvinder skriveadgang midt i samme planforløb.
    if bool(request.plan_mode) and _tool_scope != "code":
        raise HTTPException(status_code=400, detail="Plan mode kræver code mode")
    _plan_mode = bool(request.plan_mode) and _tool_scope == "code"
    if _tool_scope == "code":
        from core.services.plan_mode import set_session_plan_mode

        set_session_plan_mode(session_id, _plan_mode)

    # Persistér code-mode workspace-binding på sessionen, så run-enforcement
    # (trusted-folder gate i visible_runs) læser den AKTUELLE workspace — ikke en
    # tom/stale binding fra da sessionen blev oprettet. Også det der tænder
    # code-ikonet i sidebar. Best-effort; må aldrig bryde streamen.
    if _tool_scope == "code":
        _wk = (request.workspace_kind or "").strip()
        _wr = (request.workspace_root or "").strip()
        if _wk and _wr:
            try:
                from core.services.chat_sessions import set_session_workspace
                set_session_workspace(session_id, kind=_wk, root=_wr)
            except Exception:
                pass

    # Rolle-bevidst provider/model-routing (2026-06-13): member→ollama,
    # owner→valg. Helper'en clamper member server-side (kan ikke eskalere).
    from apps.api.jarvis_api.routes.chat import _resolve_visible_target
    _prov_override, _model_override = _resolve_visible_target(
        _uid, request.provider_choice, request.model
    )
    _eff_provider = _prov_override or settings.visible_model_provider
    _eff_model = _model_override or settings.visible_model_name
    # Ollama model-name normalization (2026-07-23): the jarvis-code selector sends
    # bare cloud names ("glm-5.2") but ollama registers cloud models with a ":cloud"
    # tag ("glm-5.2:cloud"). A bare name → ollama "model 'glm-5.2' not found" → the
    # code lane returns NO response. Resolve the bare name to the actual ollama tag
    # (adds ":cloud"/":latest" when that variant exists). Cached; fail-open (unchanged
    # if ollama can't be reached). Only touches the ollama provider.
    if _eff_provider == "ollama":
        _eff_model = _resolve_ollama_model_name(_eff_model)
        # KRITISK (2026-07-23, jarvis-code "svarer ikke / dør ved 4.4s"): den
        # detached run kalder provideren med model_override (IKKE eff_model —
        # eff_model bruges kun til display i message_start). Resolver vi kun
        # eff_model, får selve ollama-kaldet stadig det bare "glm-5.2" →
        # HTTP 404 "model not found" → run fejler ~4.4s → intet svar (præcis
        # Bjørns symptom). Resolver BEGGE så både display og det faktiske kald
        # rammer ":cloud"-taggen. Kun når owner har sat et override (ellers falder
        # start_visible_run til settings-defaulten, som ikke er en bar ollama-cloud).
        if _model_override:
            _model_override = _resolve_ollama_model_name(_model_override)
    # Observability: hvad valgte klienten, og hvad resolver det til? Gør provider-
    # mismatch ("jeg kører ikke ollama") diagnosticerbar uden at gætte.
    print(
        f"[chat/stream/v2] provider_choice={request.provider_choice!r} "
        f"model={request.model!r} → eff_provider={_eff_provider} eff_model={_eff_model}",
        flush=True,
    )
    # Husk den aktive (provider, model) så read_model_config kan vise den faktiske
    # per-run-override — ikke kun global default (ellers modsiger tool'et prompten).
    try:
        from core.services.active_model_state import set_active_visible_target
        set_active_visible_target(_uid, _eff_provider, _eff_model)
    except Exception:
        pass

    # Capture the authenticated session instance before a new run is started.
    # Missing proof keeps the pause producer unavailable without affecting chat.
    from core.services import routine_pause_run_scope as _pause_run_scope
    _pause_scope = _pause_run_scope.capture_if_enabled(session_id)

    if settings.server_authoritative_runs:
        # SERVER-AUTORITATIV: kør detached + abonnér på run-loggen fra offset 0.
        # Runnet lever uafhængigt af denne forbindelse → overlever app-baggrund.
        from core.services.visible_runs_sections.detached_run import (
            start_or_attach_user_run,
        )
        import core.services.run_event_log as rel

        # Single-flight pr. session: hvis et run allerede er LIVE i sessionen,
        # spawn ikke et samtidigt run (det klobber via active-run-singletonen →
        # begge fejler). Helper'en attacher + nudger i stedet. Se helper-docstring.
        from core.services import ptc_owner_presence
        _ptc_token = ptc_owner_presence.capture_request(
            http_request, session_id, _uid,
            enabled=_tool_scope == "code" and not _local_exec and not request.research_mode,
        )
        _pause_token = _pause_run_scope.current.set(_pause_scope)
        try:
            run_id, _attached = start_or_attach_user_run(
            message=model_message,
            original_message=request.message,
            session_id=session_id,
            nudge_enabled=bool(getattr(settings, "nudge_system_enabled", True)),
            approval_mode=request.approval_mode,
            thinking_mode=request.thinking_mode,
            force_user_id=_uid,
            tool_scope=_tool_scope,
            provider_override=_prov_override,
            model_override=_model_override,
            eff_model=_eff_model,
            eff_provider=_eff_provider,
            lane=settings.primary_model_lane,
            local_tool_exec=_local_exec,
            research_mode=bool(request.research_mode),
            plan_mode=_plan_mode,
            surface=getattr(request, "surface", "") or "",
            **({"consent_text": _consent_text} if _consent_text is not None else {}),
            )
        finally:
            ptc_owner_presence.reset_request(_ptc_token)
            _pause_run_scope.current.reset(_pause_token)
        # Holdbar kobling til det accepterede run, foer stroemmen aabnes:
        # en retry efter tabt kvittering kan nu kvitteres aerligt som replay.
        _dedup_accepter(run_id=run_id, outcome="attached" if _attached else "started")
        if not _attached:
            # TTFT-uret starter HER: i det oejeblik runnet begynder, foer noget
            # er sendt mod udbyderen. Ved `_attached` er runnet allerede i gang
            # — saa ville vi maale fra DETTE kald og faa en TTFT der ser ud som
            # om modellen var hurtig, fordi den havde arbejdet i forvejen.
            try:
                from core.services import svar_tempo
                svar_tempo.start(run_id)
            except Exception as _tempo_exc:  # noqa: BLE001
                logger.warning("chat/stream/v2: TTFT-uret kunne ikke starte: %s", _tempo_exc)
        if _attached:
            print(
                f"[chat/stream/v2] single-flight: session={session_id[:20]} "
                f"attached til live run {run_id[:24]} (ingen nyt run)",
                flush=True,
            )

        def _dt_ud(sid: str, ramme: str) -> None:

            """Notér én udgaaende ramme i delta-sporet.


            Taeller kun TEKST-rammer: ping og terminale rammer er ikke

            indhold, og de ville faa fordelingen til at se jaevnere ud end

            den er — praecis den slags udglatning maalingen findes for at

            undgaa. Slaar kun op naar sporet er taendt."""

            try:

                from core.services import delta_trace as _dt

                if not _dt.taendt() or 'text_delta' not in ramme:

                    return

                _dt.noter('ud', sid, len(ramme))

            except Exception:  # et spor maa aldrig afbryde streamen mod desk

                pass


        async def _subscribe():
            import asyncio as _a
            import time as _xt
            from apps.api.jarvis_api.sse_v2_events import Ping as _Ping
            rel.subscriber_opened(run_id)
            saw_stop = False
            # Klient-keepalive: emit vores EGEN ping hvert _PING_GAP_S når der ikke
            # flyder relay-frames. Det detached runs ping-loop kører på et separat
            # (evt. blokeret) event-loop OG dets pings droppes fra relay-bufferen
            # (ephemeral) → de når ALDRIG klienten. Denne ping kører på den sunde
            # API-loop og er den eneste klienten ser i et content-gap → desk's 90s
            # ping-watchdog fyrer ikke mens et langt run/tool-runde er stille.
            _PING_GAP_S = 5.0
            _last_emit = _xt.monotonic()
            try:
                idx = 0
                empty = 0
                while True:
                    # read_from: ring-bevidst (globalt next_idx + gap-markør hvis
                    # positionen er rullet ud af vinduet). idx er GLOBALT.
                    frames, done, idx = rel.read_from(run_id, idx)
                    for f in frames:
                        if "message_stop" in f:
                            saw_stop = True
                        # Delta-sporets punkt «ud»: hvad desk FAKTISK modtager.
                        # Sammenholdt med punkt «ind» i adapteren afgoer det om
                        # en klump er modellens, vores egen kaedes eller desks
                        # visning. Slukket som standard; se `delta_trace`.
                        _dt_ud(session_id, f)
                        yield f
                        _last_emit = _xt.monotonic()
                    if saw_stop:
                        # POST-SVAR-HÆNG-FIX (2026-07-18): message_stop ER klientens
                        # terminal. Luk streamen NU i stedet for at vente på mark_done —
                        # run-generatoren kører memory-absorb/cognitive post-processing
                        # EFTER message_stop men før mark_done, så at vente lod streamen
                        # hænge X sek efter teksten var landet. Post-processing fortsætter
                        # i baggrunden (detached run); klienten er færdig ved terminal.
                        # mark_consumed → andre overflader re-pusher ikke.
                        rel.mark_consumed(run_id)
                        break
                    if done:
                        # TERMINAL-GARANTI (Bjørn 29. jun, stream_stall-roden): runnet er
                        # 'done', men hvis INGEN message_stop-frame nåede relayet (glm-5.2
                        # stall/abnorm/tom completion → central-nerve stream_stall) ville vi
                        # bare bryde → klienten får ALDRIG en terminal → hænger på 'working'
                        # → onHung (90s) → reattach (timer NULSTILLER til 0) → "anden enhed
                        # følger med"-banner → resten kører som follow på mobil. Vi syntetiserer
                        # message_stop så desk's egen stream ALTID ender rent (status=done).
                        if not saw_stop:
                            yield rel.synthetic_terminal_frame(
                                run_id, session_id, reason="run_done_no_stop"
                            )
                        rel.mark_consumed(run_id)  # saa runnet til ende -> undertryk push
                        break
                    if frames:
                        # Frames FLYDER → poll hurtigt (15ms) så tokens/tool-frames når
                        # klienten ét-for-ét i stedet for 80ms-klumper. Fluid streaming.
                        # Kun aktiv mens der reelt strømmer content (få sekunder pr. tur),
                        # så CPU-omkostningen er forsvindende.
                        empty = 0
                        await _a.sleep(0.015)
                        continue
                    empty += 1
                    # Klient-keepalive ping i content-gap (se _PING_GAP_S ovenfor).
                    if (_xt.monotonic() - _last_emit) >= _PING_GAP_S:
                        yield _Ping().to_sse_line()
                        _last_emit = _xt.monotonic()
                    if empty > _IDLE_GIVEUP_POLLS and rel.is_open(run_id):
                        # ROD (Bjørn 29. jun, instrumenterings-bevist): glm-5.2's tænke/assembly-
                        # fase producerer ~ingen relay-frames i ~24s (ping-starvation) →
                        # give-up'en fyrede MENS runnet stadig var LIVE → syntetisk
                        # message_stop → desk's stream døde ved 24s → /live (mobil)
                        # overtog → ALT content (kom efter 24s) gik til mobil. Giv KUN op
                        # hvis runnet er ÆGTE dødt (ikke is_live); ellers bliv ved at vente.
                        empty = 0
                    elif empty > _IDLE_GIVEUP_POLLS:  # ~24s tavst OG run ikke længere live → giv op
                        # H1/G6: aldrig bare break — emit syntetisk terminal-frame
                        # så klienten forlader 'working', + fyr subscriber_timeout-nerve.
                        yield rel.synthetic_terminal_frame(
                            run_id, session_id, reason="relay_subscriber_idle"
                        )
                        break
                    # Idle-poll er OGSÅ 15ms (målt 29/9-2026). Før sov den 80ms, og
                    # det KVANTISEREDE kildens huller op: en bølge der ankom 5ms efter
                    # polleren gik i søvn ventede 75ms i utide. Målt direkte på
                    # udgangen (curl -N, ms-tidsstempler): huller på 95/96/95ms =
                    # 80 + 15. Nu følger kadencen kilden i stedet for at forstærke den.
                    await _a.sleep(0.015)
            finally:
                rel.subscriber_closed(run_id)
                # Delta-sporets opsummering — ÉN linje per maalepunkt, naar
                # turen er slut. En linje per delta ville drukne journalen og
                # selv koste tid; se `delta_trace`s hoved.
                try:
                    from core.services import delta_trace as _dt_slut
                    _dt_slut.afslut(session_id, run_id=run_id)
                    _dt_slut.afslut_laesning(session_id, run_id=run_id)
                except Exception:  # sporet maa ikke kunne forhindre oprydningen
                    pass

        from core.services.projected_sse_output import project_sse_stream
        from core.services.stream_progress import with_progress
        from core.services.flade_terminal_provenance import detached_origin
        terminal_origin = detached_origin(run_id, session_id)
        terminal_subscriber = object() if terminal_origin is not None else None
        return StreamingResponse(
            _render_offer_stream(project_sse_stream(with_progress(_subscribe(), run_id), trusted_run_id=run_id,
                                                   trusted_session_id=session_id,
                                                   terminal_origin=terminal_origin,
                                                   terminal_subscriber=terminal_subscriber,
                                                   client_catalog=_klient_katalog(http_request)),
                                 http_request, session_id, run_id, terminal_subscriber=terminal_subscriber, terminal_origin=terminal_origin),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Stream-Protocol": "v2-anthropic",
                "X-Run-Id": run_id,
            },
        )

    # FLAG OFF → nuværende stabile A1-tee (uændret).
    _legacy_args = {
        "message": model_message,
        "session_id": session_id,
        "approval_mode": request.approval_mode,
        "thinking_mode": request.thinking_mode,
        "force_user_id": _uid,
        "tool_scope": _tool_scope,
        "provider_override": _prov_override,
        "model_override": _model_override,
        "local_tool_exec": _local_exec,
        "surface": getattr(request, "surface", "") or "",
    }
    if request.research_mode:
        from core.services.research_orchestrator import research_enabled, stream_research_run
        legacy_iter = stream_research_run(
            original_query=request.message,
            **_legacy_args,
        ) if research_enabled() else start_visible_run(**_legacy_args)
    else:
        legacy_iter = start_visible_run(**_legacy_args)
    # INGEN accept her: at oprette iteratoren beviser intet arbejde.
    # stream_research_run er en async-generator, som ikke har koert foer
    # foerste iteration, og start_visible_run returnerer en u-itereret
    # stroem. Accept registreres foerst ved foerste frame nedenfor —
    # crasher processen foer da, forbliver posten ukendt, ikke replay.

    # Bind the direct stream to the actual, server-created native run before
    # wrapping or translating it. Events in the stream cannot choose this id.
    # Research/nudge/foreign wrappers stay unknown rather than being guessed.
    trusted_direct_run = ''
    try:
        from core.services.attachment_authorization import current_verified_principal, require_session_owner
        from core.services.visible_stream_gate_wrapper import verified_stream_run
        principal = current_verified_principal()
        if principal and principal == _uid:
            require_session_owner(session_id, principal)
            trusted_direct_run = verified_stream_run(legacy_iter, session_id=session_id, principal=principal)
    except Exception:
        logger.debug('direct stream run identity unavailable', exc_info=True)

    if _dedup_id:
        # Foerste frame = foerste virkning. Wrapperen accepterer (med det
        # verificerede run-id, hvis det findes) foer framen gives videre;
        # en tom/fejlende iterator accepterer aldrig.
        from core.services.outbox_dedup import accepter_ved_foerste_frame
        legacy_iter = accepter_ved_foerste_frame(
            legacy_iter, _uid, _dedup_id,
            run_id=trusted_direct_run, message_id=_dedup_message_id,
        )

    if trusted_direct_run and _pause_scope is not None:
        legacy_iter = _pause_run_scope.wrap(legacy_iter, _pause_scope)

    from core.services.plan_mode import wrap_stream as _plan_wrap_stream
    legacy_iter = _plan_wrap_stream(legacy_iter, enabled=_plan_mode)

    terminal_origin = terminal_subscriber = None
    if trusted_direct_run and http_request is not None and http_request.headers.get('X-Jarvis-Render-Ack') == 'v1':
        from core.services.flade_render_ack_state import enabled as _render_enabled
        if _render_enabled():
            from core.services.flade_terminal_provenance import origin as _terminal_origin
            terminal_origin = _terminal_origin(trusted_direct_run, session_id, object())
            terminal_subscriber = object()
    from core.services.tool_client_projection import _enabled as _projection_enabled
    v2_stream = translate_to_v2(
        legacy_iter,
        run_id=trusted_direct_run if _projection_enabled() else "",
        model=_eff_model,
        provider=_eff_provider,
        lane=settings.primary_model_lane,
        session_id=session_id,
        ping_interval_s=5.0,
        terminal_origin=terminal_origin,
    )

    # Live session-broadcast (A): tee bruger-runnets v2-frames ind i run_follow-
    # bufferen, så ANDRE klienter på samme session (desk/mobil/webchat) kan
    # følge token-for-token via GET /chat/sessions/{id}/follow — og en mobil der
    # mister sin egen SSE (baggrund/skærm sover) kan re-attache og fange op.
    # Tee'en påvirker ikke den anmodende klients stream; en fejl her må aldrig
    # bryde svaret, så alt run_follow-arbejde er try/except-indkapslet.
    async def _broadcast_tee():
        try:
            from core.services.run_follow import (
                begin_follow,
                end_follow,
                publish_follow_frame,
            )
        except Exception:
            # run_follow utilgængelig → fald tilbage til ren passthrough.
            async for frame in v2_stream:
                yield frame
            return
        try:
            begin_follow(session_id, "")
        except Exception:
            pass
        _tt_first = True
        try:
            async for frame in v2_stream:
                if _tt_first:
                    try:
                        from core.services import turn_trace as _tt_r
                        _tt_r.mark("first_frame", "first v2 frame → client")
                    except Exception:
                        pass
                    _tt_first = False
                try:
                    publish_follow_frame(session_id, frame)
                except Exception:
                    pass
                yield frame
        finally:
            try:
                from core.services import turn_trace as _tt_r2
                _tt_r2.mark("response_landed", "stream complete → client")
                _tt_r2.dump("desk turn complete")
            except Exception:
                pass
            try:
                end_follow(session_id)
            except Exception:
                pass

    from core.services.projected_sse_output import project_sse_stream
    stream_capability = object()
    projected = project_sse_stream(_broadcast_tee(), trusted_run_id=trusted_direct_run,
                                   stream_capability=stream_capability, trusted_session_id=session_id,
                                   terminal_origin=terminal_origin, terminal_subscriber=terminal_subscriber,
                                   client_catalog=_klient_katalog(http_request))
    offered = (_render_offer_stream(projected, http_request, session_id, trusted_direct_run,
                                    terminal_subscriber=terminal_subscriber, terminal_origin=terminal_origin)
               if trusted_direct_run else _deferred_render_offer_stream(
                   projected, http_request, session_id, stream_capability=stream_capability))
    return StreamingResponse(
        offered,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Stream-Protocol": "v2-anthropic",
            **_katalog_svar(http_request),
        },
    )
