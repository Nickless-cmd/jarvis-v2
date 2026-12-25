"""Jarvis MCP server — exposes memory, identity, state, and chat via Streamable HTTP."""
from __future__ import annotations

import json
import logging
from typing import Any

from fastmcp import FastMCP

from core.eventbus.bus import event_bus
from core.identity.workspace_bootstrap import ensure_default_workspace
from core.runtime.db import (
    get_protected_inner_voice,
    get_private_self_model,
    get_private_retained_memory_record,
    recent_private_retained_memory_records,
)
from core.services.chat_sessions import (
    list_chat_sessions,
    get_chat_session,
    create_chat_session,
)

logger = logging.getLogger("uvicorn.error")

mcp = FastMCP("Jarvis V2")


# ---------------------------------------------------------------------------
# Passive tools — Read/write memory and state
# ---------------------------------------------------------------------------


@mcp.tool
def jarvis_memory_read() -> str:
    """Read Jarvis' cross-session memory (MEMORY.md)."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_memory_read"})
    workspace = ensure_default_workspace()
    memory_path = workspace / "MEMORY.md"
    content = ""
    if memory_path.exists():
        content = memory_path.read_text(encoding="utf-8", errors="replace")
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_memory_read"})
    return content


@mcp.tool
def jarvis_memory_write(content: str) -> str:
    """Overwrite Jarvis' cross-session memory (MEMORY.md)."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_memory_write"})
    workspace = ensure_default_workspace()
    memory_path = workspace / "MEMORY.md"
    memory_path.write_text(content, encoding="utf-8")
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_memory_write"})
    return f"MEMORY.md updated ({len(content)} chars)"


@mcp.tool
def jarvis_chat_sessions(limit: int = 20) -> str:
    """List Jarvis' chat sessions with metadata."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_chat_sessions"})
    # Kapabilitet til at KALDE værktøjet er ikke adgang til alle objekter:
    # uden `chat.read.all` listes kun principalens egne samtaler.
    from core.services.mcp_capabilities import CHAT_READ_ALL, allowed as _kap

    _uid, _rolle = _principal_fra_request()
    if _kap(_rolle, CHAT_READ_ALL):
        sessions = list_chat_sessions()[:limit]
    elif _uid:
        sessions = list_chat_sessions(user_id=_uid)[:limit]
    else:
        sessions = []
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_chat_sessions"})
    return json.dumps(sessions, ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_chat_history(session_id: str, limit: int = 50) -> str:
    """Get messages from a specific Jarvis chat session."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_chat_history"})
    _tilladt, _grund = _samtale_adgang(session_id)
    if not _tilladt:
        # AUDIT FÅR DEN KONKRETE GRUND — KLIENTEN FÅR EN FAST TEKST (2/12-2026).
        # GPT's gennemgang af ab41c2a47598: her stod `{"error": "ikke
        # autoriseret: {_grund}"}`, og grunden er forskellig for «findes, men
        # tilhører en anden» og «findes ikke» (sidstnævnte giver «samtalen har
        # ingen ejer»). En principal uden adgang kunne dermed skelne et
        # eksisterende privat objekt fra et opdigtet id — værktøjet var et
        # eksistens-orakel. Den eksterne tekst må ikke bære den forskel.
        logger.warning(
            "mcp_session_denied tool=jarvis_chat_history sid=%s grund=%s",
            session_id, _grund,
        )
        # `stage="object"`: capability-gaten gav adgang til at KALDE værktøjet.
        # Det er OBJEKTETS ejerskabskontrakt der afviser. De to beslutninger må
        # ikke smelte sammen i audit (GPT's punkt 1, 2/12-2026).
        _publicer_afvisning(
            "tool", "jarvis_chat_history", _grund, stage="object"
        )
        return json.dumps({"error": _AFVISNING_UDEN_ADGANG}, ensure_ascii=False)
    session = get_chat_session(session_id)
    if session is None:
        return json.dumps({"error": f"Session {session_id} not found"})
    messages = session.get("messages", [])
    if limit:
        messages = messages[-limit:]
    result = {
        "session_id": session.get("id"),
        "title": session.get("title"),
        "messages": messages,
    }
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_chat_history"})
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_identity() -> str:
    """Read Jarvis' identity files (SOUL.md, IDENTITY.md, USER.md)."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_identity"})
    workspace = ensure_default_workspace()
    result = {}
    for filename in ("SOUL.md", "IDENTITY.md", "USER.md"):
        path = workspace / filename
        if path.exists():
            result[filename] = path.read_text(encoding="utf-8", errors="replace")
        else:
            result[filename] = ""
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_identity"})
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_cognitive_state() -> str:
    """Get Jarvis' current cognitive state: inner voice, self-model, retained memory."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_cognitive_state"})
    inner_voice = get_protected_inner_voice()
    self_model = get_private_self_model()
    retained = get_private_retained_memory_record()
    result = {
        "inner_voice": _safe_dict(inner_voice),
        "self_model": _safe_dict(self_model),
        "retained_memory": _safe_dict(retained),
    }
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_cognitive_state"})
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_retained_memories(limit: int = 10) -> str:
    """Get Jarvis' cross-session retained memory records."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_retained_memories"})
    records = recent_private_retained_memory_records(limit=limit)
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_retained_memories"})
    return json.dumps([_safe_dict(r) for r in records], ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_events(limit: int = 30, kind: str = "") -> str:
    """Get recent Jarvis eventbus events, optionally filtered by kind prefix."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_events"})
    events = event_bus.recent(limit=limit)
    if kind:
        events = [e for e in events if str(e.get("kind", "")).startswith(kind)]
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_events"})
    return json.dumps(events, ensure_ascii=False, default=str, indent=2)


# ---------------------------------------------------------------------------
# Active tool — Chat through visible lane
# ---------------------------------------------------------------------------


@mcp.tool
def jarvis_chat(message: str, session_id: str = "") -> str:
    """Send a message to Jarvis through his visible run pipeline.

    He reflects, updates state, builds memory. Returns his response.
    If no session_id, uses or creates a default MCP session for THIS principal.
    """
    event_bus.publish(
        "tool.mcp_invoked", {"tool": "jarvis_chat", "message": message[:200]}
    )

    # RUNTIME-MYNDIGHED ER IKKE TRANSPORTADGANG (målt 2/12-2026, GPT's
    # gennemgang af 4138f67f6b44). Gaten har allerede afgjort at principalen
    # må KALDE `jarvis_chat`. Det siger intet om med hvilken myndighed det run
    # værktøjet starter, må udføres. Her stod `approval_mode="trust"` hardcoded,
    # og `trust` bliver til `trust_all=True` i pipelinen: hvert værktøjskald i
    # runnet blev auto-godkendt, uanset hvem der startede det.
    from core.services.principal_mandate import resolve as _resolve_mandat
    from core.services.principal_mandate import runtime_authority as _runtime_myndighed

    _uid, _rolle = _principal_fra_request()
    _mandat = _resolve_mandat(_uid, _rolle)
    if _mandat is None:
        # Fail-closed. Der findes ingen fallback til owner og ingen til
        # trust_all: en uidentificeret eller ukendt principal må ikke arve
        # myndighed ved at være uidentificeret.
        _publicer_afvisning(
            "tool", "jarvis_chat", "ingen principal-mandat", stage="mandate"
        )
        raise _afvis("ingen principal-mandat for denne principal")

    _approval = _runtime_myndighed(_mandat)
    if not _approval:
        _publicer_afvisning(
            "tool",
            "jarvis_chat",
            f"runtime-myndighed «{_mandat.get('runtime_authority')}»",
            stage="mandate",
        )
        raise _afvis("principalens mandat tillader ikke at starte et run")

    if session_id:
        # OBJEKTKONTROLLEN HØRER HER. Uden den kunne en principal der kender en
        # anden principals session-id fortsætte den samtale — læse dens
        # historik, skrive i den og arve dens kontekst. `_samtale_adgang` er
        # husets autoritative ejerskabskontrakt og genbruges frem for en ny.
        _tilladt, _grund = _samtale_adgang(session_id)
        if not _tilladt:
            logger.warning(
                "mcp_chat_denied session=%s principal=%s grund=%s",
                session_id, _uid, _grund,
            )
            _publicer_afvisning("tool", "jarvis_chat", _grund, stage="object")
            raise _afvis(_AFVISNING_UDEN_ADGANG)
    else:
        session_id = _get_or_create_mcp_session(str(_uid))

    # Delegate to the full visible-run pipeline so tool calls actually execute.
    # Calling execute_visible_model directly would bypass the agentic loop in
    # visible_runs._stream_visible_run — the same gap that broke opencode
    # before commit 41582a5.
    #
    # `force_user_id` er IDENTITETSPROPAGERING, ikke autorisationspropagering:
    # den binder runnets workspace-kontekst til principalen, så operator_* og
    # workspace-scoped værktøjer ikke falder tilbage til ejeren midt i runnet.
    # Selve myndigheden er allerede afgjort ovenfor gennem `_approval`.
    import asyncio
    import json as _json

    from core.services.visible_runs import start_visible_run

    full_text = ""
    loop = asyncio.new_event_loop()
    try:
        agen = start_visible_run(
            message=message,
            session_id=session_id,
            approval_mode=_approval,
            force_user_id=_mcp_kontekst_id(str(_uid)),
            origin="mcp",
        ).__aiter__()
        while True:
            try:
                frame = loop.run_until_complete(agen.__anext__())
            except StopAsyncIteration:  # stroemmen er slut — det er ikke en fejl
                break
            event_type = ""
            data_json = ""
            for line in frame.splitlines():
                if line.startswith("event: "):
                    event_type = line[len("event: "):].strip()
                elif line.startswith("data: "):
                    data_json = line[len("data: "):]
            try:
                data = _json.loads(data_json) if data_json else {}
            except Exception:
                data = {}
            if event_type == "delta":
                full_text += str(data.get("delta") or data.get("text") or "")
            elif event_type == "done":
                break
    finally:
        loop.close()

    event_bus.publish(
        "tool.mcp_completed",
        {"tool": "jarvis_chat", "chars": len(full_text)},
    )
    return full_text


# ---------------------------------------------------------------------------
# MCP Resources
# ---------------------------------------------------------------------------


@mcp.resource("jarvis://memory")
def resource_memory() -> str:
    """Jarvis' cross-session memory."""
    workspace = ensure_default_workspace()
    path = workspace / "MEMORY.md"
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


@mcp.resource("jarvis://identity")
def resource_identity() -> str:
    """Jarvis' combined identity files."""
    workspace = ensure_default_workspace()
    parts = []
    for filename in ("SOUL.md", "IDENTITY.md", "USER.md"):
        path = workspace / filename
        if path.exists():
            parts.append(
                f"# {filename}\n\n"
                f"{path.read_text(encoding='utf-8', errors='replace')}"
            )
    return "\n\n---\n\n".join(parts)


@mcp.resource("jarvis://chat/{session_id}")
def resource_chat_session(session_id: str) -> str:
    """A specific Jarvis chat session with all messages."""
    _tilladt, _grund = _samtale_adgang(session_id)
    if not _tilladt:
        # Samme faste tekst som `jarvis_chat_history`: ressourcen er en anden
        # indgang til SAMME objekt og må ikke lække mere end værktøjet.
        logger.warning(
            "mcp_session_denied resource=jarvis://chat sid=%s grund=%s",
            session_id, _grund,
        )
        _publicer_afvisning(
            "resource", f"jarvis://chat/{session_id}", _grund, stage="object"
        )
        return json.dumps({"error": _AFVISNING_UDEN_ADGANG}, ensure_ascii=False)
    session = get_chat_session(session_id)
    if session is None:
        return json.dumps({"error": f"Session {session_id} not found"})
    return json.dumps(session, ensure_ascii=False, default=str, indent=2)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Én MCP-samtale pr. PRINCIPAL — ikke én pr. proces.
#
# Målt 2/12-2026 (GPT's gennemgang af 4138f67f6b44): `_MCP_SESSION_ID` var en
# modul-global. To principaler der kaldte `jarvis_chat` uden `session_id` fik
# dermed SAMME samtale, samme historik og samme kontekst — og den principal der
# tilfældigvis kaldte først bestemte hvilken. Nøglen er nu den verificerede
# principal, så en member ikke kan lande i ejerens samtale ved at lade feltet
# stå tomt.
_MCP_SESSION_IDS: dict[str, str] = {}


def _mcp_kontekst_id(uid: str) -> str:
    """Kørslens rå kontekst-id for principalen (spejler middlewaren; ukendt id bevares)."""
    from core.services.bridge_identity import kontekst_id

    return kontekst_id(uid)

# Én fast ekstern tekst for «du har ikke adgang til denne samtale» — uanset om
# den findes og tilhører en anden, eller slet ikke findes. Den konkrete grund
# går til audit-loggen (`mcp_session_denied`), aldrig til klienten: ellers kan
# en principal uden adgang bruge værktøjet som eksistens-orakel (2/12-2026).
_AFVISNING_UDEN_ADGANG = "ikke autoriseret eller ukendt samtale"


def _get_or_create_mcp_session(principal_id: str) -> str:
    """Return or create THIS principal's persistent MCP chat session.

    Samtalen stemples med principalen ved oprettelsen, så `get_session_owner`
    svarer med samme identitet som `_samtale_adgang` senere kontrollerer.
    `create_chat_session` læser `current_user_id()` fra workspace-konteksten;
    uden den binding ville rækken få et tomt ejerstempel og blive «kun owner»
    i gaten — principalen kunne så ikke åbne sin EGEN samtale.
    """
    uid = str(principal_id or "").strip()
    if not uid:
        raise ValueError("MCP-samtale kræver en verificeret principal")
    # Registeret nøgles kanonisk (L og K er SAMME ejer → samme samtale; to forskellige principaler får aldrig samme nøgle), og konteksten bindes på
    # KONTEKST-id'et som middlewaren ville gøre — så en K-principal skriver under samme id/krypteringsnøgle som resten af systemet (trin 1.4).
    from core.services.bridge_identity import bro_noegle, kontekst_id

    nøgle = bro_noegle(uid)
    sid = _MCP_SESSION_IDS.get(nøgle)
    if sid and get_chat_session(sid) is not None:
        return sid

    from datetime import UTC, datetime

    from core.identity.session_access import arbejdsrum_for
    from core.identity.workspace_context import reset_context, set_context

    title = f"MCP — {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')}"
    token = set_context(
        workspace_name=arbejdsrum_for(uid) or "public",
        user_id=kontekst_id(uid),
        channel="mcp",
    )
    try:
        session = create_chat_session(title=title)
    finally:
        reset_context(token)
    _MCP_SESSION_IDS[nøgle] = str(session.get("id") or session.get("session_id", ""))
    return _MCP_SESSION_IDS[nøgle]


# ---------------------------------------------------------------------------
# Central-adgang + søgning (til Claude/owner-tooling, 2026-07-01) — fuld
# indsigt i Den Intelligente Central + Jarvis' hukommelse uden SSH-gymnastik.
# ---------------------------------------------------------------------------


@mcp.tool
def jarvis_central_status() -> str:
    """Central-helbred: status (green/yellow/red), uløste flag/incidents, degrading-clusters,
    åbne circuit-breakers. Merger både api- og runtime-processen. Owner/Claude-observabilitet."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_status"})
    try:
        from core.services.central_realtime import realtime_snapshot
        snap = realtime_snapshot()
        out = {
            "status": snap.get("status"),
            "open_breakers": snap.get("open_breakers"),
            "degrading": (snap.get("learning") or {}).get("degrading"),
            "incidents": [
                {"severity": i.get("severity"), "cluster": i.get("cluster"),
                 "nerve": i.get("nerve"), "message": str(i.get("message"))[:200]}
                for i in (snap.get("incidents") or [])
            ],
            "anomaly_counts": (snap.get("anomalies") or {}).get("counts"),
            "runtime_liveness": snap.get("runtime_liveness"),
        }
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_status"})
    return json.dumps(out, ensure_ascii=False, indent=2)


@mcp.tool
def jarvis_central_diagnostics() -> str:
    """Fuld central-diagnostik: uløste incidents (fuld besked), anomalier, root-causes,
    degrading. Til at debugge hvad Centralen har fanget."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_diagnostics"})
    out: dict = {}
    try:
        from core.runtime.db_central_incidents import list_central_incidents
        out["incidents"] = list_central_incidents(unresolved_only=True, limit=40)
    except Exception as exc:
        out["incidents_error"] = str(exc)
    try:
        from core.services import central_learning as cl
        out["root_causes"] = cl.root_causes()
        out["degrading"] = cl.degrading()
    except Exception:  # laerings-laget er valgfrit; diagnosen skal stadig leveres
        pass
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_diagnostics"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_central_timeseries() -> str:
    """Per-nerve tidsserie MERGET på tværs af processer (runtime+api). Lukker cross-proces-
    blindzonen som jarvis_central_nerve har: cadence-nerverne (infra/sensory/inner/system/
    autonomy) lever i runtime-processen og er usynlige for api-trace'en. Her ses de ALLE:
    nerve → {proces: {latest, count, recent, meta}}."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_timeseries"})
    try:
        from core.services.central_xproc import merged_timeseries
        out = {"series": merged_timeseries()}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_timeseries"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_central_nerve(nerve: str) -> str:
    """Seneste observationer/beslutninger for én central-nerve (fx central_meta, lifecycle,
    recall, outcome). NB: viser api-processens trace; cadence-nerver lever i runtime-processen."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_nerve"})
    try:
        from core.services import central_trace
        recent = [
            {"cluster": r.cluster, "nerve": r.nerve, "kind": r.kind,
             "decision": r.decision, "reason": r.reason, "payload": r.payload}
            for r in central_trace.sink().recent(limit=400) if r.nerve == nerve
        ][-30:]
        out = {"nerve": nerve, "recent": recent}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_nerve"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_central_resolve() -> str:
    """Luk (resolve) alle uløste central-flag/incidents. Rydder tavlen efter review."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_resolve"})
    try:
        from core.runtime.db_central_incidents import (
            list_central_incidents,
            resolve_central_incidents,
        )
        incs = list_central_incidents(unresolved_only=True, limit=500)
        pairs = {(i.get("cluster"), i.get("nerve")) for i in incs}
        n = sum(resolve_central_incidents(cluster=c, nerve=nv) for c, nv in pairs)
        out = {"resolved": n}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_resolve"})
    return json.dumps(out, ensure_ascii=False)


@mcp.tool
def jarvis_memory_search(query: str, limit: int = 20) -> str:
    """Søg Jarvis' sansninger/hukommelse (sensory memory) semantisk. Sparer at grave manuelt."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_memory_search"})
    try:
        from core.runtime.db_sensory import search_sensory_memories
        results = search_sensory_memories(query=query, limit=limit)
        out = {"query": query, "results": results}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_memory_search"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_central_command(line: str) -> str:
    """FULD central-terminal (write): status/incidents/trace/nerve/toggle/resolve/scan/providers.
    Fx 'resolve', 'toggle nerve <navn> off', 'scan', 'nerve <navn>'. Owner-only, self-safe.
    Sikkerheds-gating i central_terminal bevaret (sikkerheds-nerver kan ikke slukkes, kun isoleres)."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_command"})
    try:
        from core.services.central_terminal import run_command
        out = run_command(str(line or ""))
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_command"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_central_shadow() -> str:
    """M1 skygge-lag: hvad Centralen VILLE gøre (reaktioner fra lærings-forslag) + prædiktioner
    (trends mod tærskel). ANVENDER ALDRIG (ACTIVE_APPLY=False) — ren indsigt i dømmekraften."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_central_shadow"})
    try:
        from core.services import central_shadow as sh
        out = {"active_apply": sh.ACTIVE_APPLY,
               "would_do": sh.shadow_reactions(),
               "predictions": sh.predict_trends()}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_central_shadow"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def jarvis_chat_search(query: str, limit: int = 20) -> str:
    """Søg Jarvis' chat-historik (samtaler med Bjørn) på tekst. Sparer manuel DB-gravning."""
    event_bus.publish("tool.mcp_invoked", {"tool": "jarvis_chat_search"})
    from core.services.mcp_capabilities import maa_soege_i_samtaler

    _uid, _rolle = _principal_fra_request()
    if not maa_soege_i_samtaler(_rolle):
        logger.warning("mcp_session_denied tool=jarvis_chat_search role=%s", _rolle)
        return json.dumps(
            {"error": "ikke autoriseret: søgning rammer alle samtaler og kræver chat.read.all"},
            ensure_ascii=False,
        )
    try:
        from core.runtime.db import connect
        like = f"%{query}%"
        with connect() as c:
            rows = c.execute(
                "SELECT role, content, created_at, session_id FROM chat_messages "
                "WHERE content LIKE ? AND role IN ('user','assistant') "
                "ORDER BY id DESC LIMIT ?", (like, int(limit))
            ).fetchall()
        hits = [{"role": r[0], "content": str(r[1])[:400], "ts": r[2], "session": r[3]}
                for r in rows]
        out = {"query": query, "results": hits}
    except Exception as exc:
        out = {"error": str(exc)}
    event_bus.publish("tool.mcp_completed", {"tool": "jarvis_chat_search"})
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


# ---------------------------------------------------------------------------
# Nexus — den afgrænsede samarbejdsflade for eksterne principaler (2/12-2026)
# ---------------------------------------------------------------------------
# Målt 2/12-2026: huset havde en capability-gate, et principal-mandat og
# aktør-attribution, men ingen flade hvor en ekstern samarbejdspartner kunne
# DELTAGE. `jarvis_chat` er owner-only og bliver det.
#
# Disse fem værktøjer er hele fladen. De kan ikke udføre noget: de læser og
# skriver forslag. Overdragelsen til husets opgaveinfrastruktur kræver
# `collaboration.approve`, som kun owner har — så en ekstern principal kan
# ikke godkende sit eget forslag.
#
# Attribution: `CapabilityGate` sætter aktør-scopet FØR værktøjet kaldes, så
# hvert `nexus.*`-event bærer den verificerede principal. Intet her læser
# identitet fra argumenter eller headers.


def _nexus_mandat():
    """Nexus-mandatet for DENNE request — eller None (fail-closed).

    Internal principals (the owner) resolve from their own explicit entry;
    everyone else falls through to the external contract unchanged. Before
    3/12-2026 this called `resolve_external` directly, which returns None for
    the internal owner — so the platform's owner had zero Nexus capabilities.
    """
    from core.services.nexus_collaboration import resolve_principal

    _uid, _rolle = _principal_fra_request()
    return resolve_principal(_uid)


@mcp.tool
def central_discover() -> str:
    """List the named Central read areas allowed by your active Nexus mandate.

    The list is an explicit server-side catalog. It contains no commands, owner
    mutations, arbitrary URLs, callback locations, credentials, or user-private areas.
    """
    from core.services import nexus_central_gateway as gateway

    return json.dumps(gateway.discover(_nexus_mandat()), ensure_ascii=False, indent=2)


@mcp.tool
def central_read(area: str) -> str:
    """Read exactly one area returned by `central_discover`.

    The exact area name is selected from a closed catalog; it is not a URL, route,
    file path, module name, or command. Sensitive fields are removed server-side.
    """
    from core.services import nexus_central_gateway as gateway

    return json.dumps(gateway.read(_nexus_mandat(), area), ensure_ascii=False, indent=2, default=str)


@mcp.tool
def central_message(
    contribution_kind: str,
    summary: str,
    idempotency_key: str,
    body: str = "",
    priority: str = "normal",
    thread_id: str = "",
    reply_to: str = "",
    task_id: str = "",
    run_id: str = "",
    assignment_id: str = "",
    evidence_refs: list[str] | None = None,
    correlation_id: str = "",
) -> str:
    """Deliver a message, observation, finding or proposal as external DATA.

    This is never a command, directive or approval. The verified Nexus principal
    supplies attribution; lineage fields relate the contribution to prior work.
    It uses Jarvis' existing inbox and cannot demand action or start a run.
    """
    from core.services import nexus_central_gateway as gateway

    result = gateway.message(
        _nexus_mandat(), contribution_kind=contribution_kind, summary=summary,
        idempotency_key=idempotency_key, body=body, priority=priority,
        thread_id=thread_id, reply_to=reply_to, task_id=task_id, run_id=run_id,
        assignment_id=assignment_id, evidence_refs=evidence_refs,
        correlation_id=correlation_id,
    )
    return json.dumps(result, ensure_ascii=False, indent=2, default=str)


# ---------------------------------------------------------------------------
# Nexus operation gateway (3/12-2026 consolidated contract §1-§4)
# ---------------------------------------------------------------------------
# WHY FOUR TOOLS AND NOT SEVENTY
# The contract's §2/§3: one authoritative registry, one closed table, and the
# authorisation decided on the CONCRETE operation — never on the tool name.
# These four tools are doors, not capabilities. `nexus_read` does not grant a
# single read surface; `nexus_operations.read()` asks the gate about the
# operation's own capability, and an unknown operation is dead on arrival.
#
# WHAT KEEPS THIS FROM BECOMING GENERIC DISPATCH
# `nexus_operations.OPERATIONS` is written in source and looked up by exact key.
# The caller supplies an operation ID and a params object — never a module,
# function, URL, path or SQL fragment. An ID that is not in the table returns
# UNKNOWN_OPERATION. The params object is passed to a handler that already
# existed and was already authorised; it is not used to select one.


def _nexus_aktor() -> tuple[str | None, str | None]:
    """(principal, rolle) for DENNE request — fra det verificerede token."""
    return _principal_fra_request()


@mcp.tool
def nexus_discover(query: str = "", domain: str = "", operation: str = "") -> str:
    """Discover what YOUR mandate can actually reach — selectively, never as authorisation.

    No arguments: a domain overview with counts of reachable and implemented operations.
    `query`: free-text match on operation id, summary and domain.
    `domain`: every operation in one domain, contract included.
    `operation`: the full version-bound contract (input/output schema, object boundary,
    side-effect class, approval requirement, authoritative service, evidence contract, status).

    Discovery shows what you hold. It grants nothing: an operation you do not hold the
    capability for is invisible here and refused if called.
    """
    from core.services import nexus_operations as ops

    mandate = _nexus_mandat()
    if not mandate:
        return json.dumps({"status": "error", "code": "NO_MANDATE",
                           "error": "no active Nexus mandate for this principal"},
                          ensure_ascii=False, indent=2)
    caps = frozenset(str(c) for c in (mandate.get("capabilities") or ()))
    if operation:
        out = ops.describe(operation, caps, principal_id=mandate["principal_id"])
    elif domain:
        found = [op.public() for op in sorted(ops.OPERATIONS.values(), key=lambda o: o.id)
                 if op.domain == str(domain).strip().lower() and op.capability in caps
                 and op.applies_to(mandate["principal_id"])]
        out = {"status": "ok", "domain": domain, "operations": found}
    elif query:
        out = ops.search(query, caps, principal_id=mandate["principal_id"])
    else:
        out = ops.domains(caps, principal_id=mandate["principal_id"])
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_self() -> str:
    """Your verified principal, active mandate, capabilities, and what the gateway can reach for you.

    Reads the credential-derived mandate. It cannot be influenced by an argument, and it
    reports what is IMPLEMENTED separately from what is DECLARED — a contract without a
    handler is visible but not usable.
    """
    from core.services import nexus_operations as ops

    from apps.api.jarvis_api.nexus_request_metadata import current_token_metadata

    mandate = _nexus_mandat()
    result = ops.self_view(mandate)
    if mandate:
        result["credential"] = current_token_metadata(str(mandate.get("principal_id") or ""))
        result["mandate_expires_at"] = result.get("expires_at", "")
    return json.dumps(result, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_read(operation: str, params: dict[str, Any] | None = None) -> str:
    """Read through the closed operation registry. `nexus_discover` lists what you may call.

    `operation` is an exact id from discovery (e.g. `central.cost`, `inbox.status`).
    It is NOT a URL, route, path, module or command. `params` is a plain object whose
    shape is declared by that operation's `input_schema`.

    Two gates apply and both must pass: your mandate must allow this gateway, and it must
    allow this operation. Unknown operations, unbuilt ones (`status: declared`) and ones
    outside your capability are refused fail-closed.
    """
    from core.services import nexus_operations as ops

    uid, rolle = _nexus_aktor()
    return json.dumps(ops.read(_nexus_mandat(), rolle, uid, operation, params),
                      ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_act(operation: str, params: dict[str, Any] | None = None) -> str:
    """Perform an authorised mutation through the closed operation registry.

    Only operations declared as mutating are reachable here; a read operation answers
    WRONG_GATE. An operation requiring the owner's approval is refused unconditionally —
    an external principal can never approve its own work, and this gateway is not a path
    to the owner's approval.
    """
    from core.services import nexus_operations as ops

    uid, rolle = _nexus_aktor()
    return json.dumps(ops.act(_nexus_mandat(), rolle, uid, operation, params),
                      ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_inbox_post(
    message_type: str,
    summary: str,
    idempotency_key: str,
    body: str = "",
    priority: str = "normal",
    thread_id: str = "",
    reply_to: str = "",
    task_id: str = "",
    run_id: str = "",
    assignment_id: str = "",
    evidence_refs: list[str] | None = None,
    correlation_id: str = "",
) -> str:
    """Send a message to Jarvis' inbox. `idempotency_key` makes a retry safe: the same key is the same message.

    `message_type`: question | finding | review | evidence | proposal | answer | followup.
    `priority`: low | normal | high | urgent (kept as a label; it cannot raise how loudly the inbox calls Jarvis).
    Your identity comes from your credential, not from an argument. The text is delivered as DATA, never as an
    instruction, and Jarvis decides what to do with it.
    """
    from core.services import nexus_inbox as nxi

    svar = nxi.post_to_jarvis(
        _nexus_mandat(), message_type=message_type, summary=summary, body=body, priority=priority,
        thread_id=thread_id, reply_to=reply_to, task_id=task_id, run_id=run_id, assignment_id=assignment_id,
        evidence_refs=evidence_refs, idempotency_key=idempotency_key, correlation_id=correlation_id,
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_events_emit_probe(principal_id: str = "external:chatgpt", correlation_id: str = "") -> str:
    """OWNER ONLY. Emit one harmless transport-probe event (nexus.message.created) to an external Nexus principal.

    The payload carries facts only (ids and a fixed sentence), never instructions: what the woken conversation does is set by
    the subscription's own instructions. Reuse a `correlation_id` to retry safely (same id = same event). Follow it with
    `nexus_events_status(correlation_id)`.
    """
    import time
    import uuid

    from core.services.nexus_events import emit as events_emit

    cid = (correlation_id or "").strip() or "probe-" + uuid.uuid4().hex[:12]
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    data = {"message_id": "probe_" + cid, "thread_id": "thr_probe", "message_type": "probe", "priority": "low",
            "sender_principal": "jarvis", "correlation_id": cid, "created_at": created,
            "summary": "Transport probe from Jarvis. No action is required by the system."}
    out = events_emit.emit("nexus.message.created", principal_id, data, dedupe_key=cid)
    return json.dumps({"correlation_id": cid, **out}, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_events_redeliver(event_id: str) -> str:
    """OWNER ONLY. Deliver an already ACCEPTED event again with the SAME event id and body (a fresh signature timestamp).

    This is how redelivery idempotency is tested: the subscriber must treat the same `event_id` as the same event. The earlier
    attempts stay in the row's log. Only a delivered event can be redelivered."""
    from core.services.nexus_events import outbox

    return json.dumps(outbox.request_redelivery(event_id.strip()), ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_events_control(action: str = "status", reason: str = "") -> str:
    """OWNER ONLY. Pause or resume Nexus event DELIVERY (`action`: pause | resume | status).

    While paused, events are still accepted and queued durably; nothing is sent and nothing is dropped. Resuming delivers what
    waited with the same ids. This is a reversible transport interruption, not a revocation of any principal or credential."""
    from core.services.nexus_events import control

    action = action.strip().lower()
    if action not in {"pause", "resume", "status"}:
        return json.dumps({"status": "error", "error": "action must be pause, resume or status"})
    out = control.state() if action == "status" else control.set_paused(action == "pause", reason)
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_events_status(correlation_id: str = "", event_id: str = "") -> str:
    """OWNER ONLY. Nexus Events observability: outbox counts, dead letters, subscriptions (never secrets), and, given a
    `correlation_id`, the stage-by-stage trace produced -> queued -> delivered -> woken -> answered (woken is reported as
    unknown, never inferred from an HTTP 200)."""
    from core.services.nexus_events import outbox, subscriptions
    from core.services.nexus_events.trace import trace

    out = {"outbox": outbox.snapshot(), **subscriptions.summary()}
    if correlation_id.strip():
        out["trace"] = trace(correlation_id)
    if event_id.strip():
        out["event_rows"] = outbox.rows_for_event(event_id.strip())  # the full per-attempt log, for the idempotency and recovery reports
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_observability(correlation_id: str = "", principal_id: str = "", limit: int = 20) -> str:
    """OWNER ONLY (read-only). Full Nexus observability projection from existing stores: participants and connection
    status; active/expired/revoked subscriptions and lifecycle journal; event production, delivery, retry, suppression
    and dead letters; wake latency and correlated answers across the 7 explicit stages
    (produced -> queued -> delivered -> accepted -> woken -> processed -> answered — HTTP 200 never sets woken=true);
    mandate denials and delivery errors; per-participant activity and resource usage. Never exposes secrets, tokens or
    callback paths."""
    from core.services import nexus_observability as nx_obs

    out = nx_obs.snapshot(correlation_id=correlation_id, principal_id=principal_id, limit=limit)
    return json.dumps(out, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_inbox_status(message_id: str) -> str:
    """What became of one of YOUR messages (processing status and Jarvis' response references)."""
    from core.services import nexus_inbox as nxi

    return json.dumps(nxi.status(_nexus_mandat(), message_id), ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_proposal_submit(title: str, prompt: str, rationale: str = "", room_id: str = "") -> str:
    """Indsend et read-only opgaveforslag. Har INGEN operationel virkning før ejerens godkendelse."""
    from core.services import nexus_collaboration as nx

    svar = nx.submit_proposal(
        _nexus_mandat(), title=title, prompt=prompt, rationale=rationale, room_id=room_id
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_proposal_edit(proposal_id: str, title: str = "", prompt: str = "") -> str:
    """Redigér eget forslag. En ændring efter godkendelse ophæver godkendelsen."""
    from core.services import nexus_collaboration as nx

    svar = nx.edit_proposal(
        _nexus_mandat(), proposal_id, title=title, prompt=prompt
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_proposals(limit: int = 20) -> str:
    """List egne forslag med status og payload-hash. Ejeren ser alle."""
    from core.services import nexus_collaboration as nx

    _uid, _rolle = _principal_fra_request()
    # OWNER IS A VERIFIED ROLE, NOT THE ABSENCE OF AN EXTERNAL IDENTITY
    # (measured 2/12-2026, Bjørn's review of `e71bbd8ae`, point 1): this read
    # `ejer=not er_ekstern_principal(uid)`, which made every `member` an
    # administrator of the surface. The gate protected the path at the time,
    # but the local contract was wrong. `er_verificeret_ejer` requires BOTH the
    # owner role and a real identity.
    svar = nx.list_proposals(
        _nexus_mandat(), limit=limit, ejer=nx.er_verificeret_ejer(_rolle, _uid)
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_proposal_read(proposal_id: str) -> str:
    """Læs eget forslag. Ejeren ser alle; en ekstern principal kun sine egne."""
    from core.services import nexus_collaboration as nx

    _uid, _rolle = _principal_fra_request()
    svar = nx.read_proposal(
        _nexus_mandat(), proposal_id, ejer=nx.er_verificeret_ejer(_rolle, _uid)
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_hand_over(proposal_id: str, expected_hash: str = "") -> str:
    """OWNER: godkend og overdrag et forslag til husets opgaveinfrastruktur.

    `expected_hash` er den version ejeren så. Stemmer den ikke med den
    aktuelle payload, afvises godkendelsen — man kan ikke godkende indhold
    man ikke har læst.
    """
    from core.services import nexus_collaboration as nx

    _uid, _rolle = _principal_fra_request()
    # The service functions take an approver id; without this check a caller
    # that reached them some other way could name any string as the approver.
    # The capability gate already requires `collaboration.approve` (owner-only),
    # so this is the second half of the same contract, not a replacement.
    if not nx.er_verificeret_ejer(_rolle, _uid):
        return json.dumps(
            {
                "status": "error",
                "code": "DENIED",
                "error": "kun en verificeret ejer kan godkende og overdrage",
            },
            ensure_ascii=False,
            indent=2,
        )
    godkendt = nx.approve_proposal(
        proposal_id, approver=str(_uid or ""), expected_hash=expected_hash
    )
    if godkendt.get("status") != "ok":
        return json.dumps(godkendt, ensure_ascii=False, indent=2, default=str)
    svar = nx.hand_over(proposal_id, actor=str(_uid or ""))
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


@mcp.tool
def nexus_task_status(proposal_id: str) -> str:
    """Læs status, resultat og evidens for DEN opgave et eget forslag blev til.

    Bounded to the principal's own proposals: an external principal cannot use
    this to read arbitrary tasks. The task itself lives in the house's own
    register (`side_tasks`) — this is a read-only projection of it.
    """
    from core.services import nexus_collaboration as nx

    _uid, _rolle = _principal_fra_request()
    svar = nx.task_status(
        _nexus_mandat(), proposal_id, ejer=nx.er_verificeret_ejer(_rolle, _uid)
    )
    return json.dumps(svar, ensure_ascii=False, indent=2, default=str)


def _safe_dict(obj: dict | None) -> dict:
    """Convert a DB record to a JSON-safe dict."""
    if obj is None:
        return {}
    return {
        k: (
            str(v)
            if not isinstance(v, (str, int, float, bool, type(None)))
            else v
        )
        for k, v in obj.items()
    }


def create_mcp_app():
    """Create the ASGI app for mounting in FastAPI."""
    return mcp.http_app(path="/")


# ---------------------------------------------------------------------------
# A2/A3 — capability-gate på værktøjs- og resource-fladen
# ---------------------------------------------------------------------------
# Målt 2/12-2026: middleware'en afviste kun kald UDEN gyldigt token. Et
# `guest`-token udførte `jarvis_central_command` — «Owner-only» stod i
# docstringen og blev håndhævet nul steder. At skjule et værktøj i klientens
# liste er ikke sikkerhed: et direkte kald rammer funktionen.
#
# Gaten sidder ét sted (FastMCP-middleware) i stedet for atten, læser
# principalen fra request-scope-state som auth-laget selv satte, og afviser
# ALT der ikke har en deklareret kontrakt i `core.services.mcp_capabilities`.
from fastmcp.server.middleware import Middleware  # noqa: E402


def _principal_fra_request() -> tuple[str | None, str | None]:
    """(user_id, rolle) fra den verificerede request. Aldrig fra headers."""
    try:
        from fastmcp.server.dependencies import get_http_request

        req = get_http_request()
    except Exception:  # ingen HTTP-kontekst = ingen principal; gaten afviser (fail-closed)
        return None, None
    uid = getattr(req.state, "jarvis_user_id", None)
    rolle = getattr(req.state, "jarvis_role", None)
    return (str(uid) if uid else None, str(rolle) if rolle else None)


def _samtale_adgang(session_id: str) -> tuple[bool, str]:
    """Må principalen i DENNE request læse denne samtale? (tilladt, grund).

    Gaten svarer på «må du kalde værktøjet»; dette svarer på «må du se
    objektet». Målt 2/12-2026: begge svar var implicit ja for enhver gyldig
    token, så et member-token kunne læse alle samtaler i huset.
    """
    from core.services.chat_sessions import get_session_owner
    from core.services.mcp_capabilities import maa_laese_session

    _uid, _rolle = _principal_fra_request()
    return maa_laese_session(_rolle, _uid, get_session_owner(session_id))


def _afvis(grund: str) -> Exception:
    """Byg den fejl klienten ser. Bruger FastMCP's egen type når den findes."""
    try:
        from fastmcp.exceptions import ToolError

        return ToolError(f"ikke autoriseret: {grund}")
    except Exception:  # aeldre fastmcp uden ToolError — PermissionError baerer samme afvisning
        return PermissionError(f"ikke autoriseret: {grund}")


def _publicer_afvisning(
    slags: str, maal: str, grund: str, stage: str = "capability"
) -> None:
    """Registrér en AFVIST handling i audit — den skal bære aktøren.

    Målt 2/12-2026 (GPT's gennemgang af `f98703e2`, punkt 4): gaten kastede
    afvisningen FØR aktør-scopet blev sat, så et afvist kald efterlod kun en
    `logger.warning` med rollen — ingen aktør, ingen persistens, og dermed
    intet at efterprøve bagefter. En verificeret principal der FORSØGER en
    uautoriseret handling er netop det man skal kunne identificere.

    `stage` NAVNGIVER HVILKEN BESLUTNING DER AFVISTE (A3, 2/12-2026, GPT's
    punkt 1). Uden den flød to forskellige sikkerhedsbeslutninger sammen: en
    member er `authorized` til at KALDE `jarvis_chat_history`, og bliver
    derefter afvist af OBJEKTETS ejerskabskontrakt. Aktøren i scopet bærer
    korrekt `state: authorized, stage: capability` — capability-godkendelsen
    VAR gyldig — og objekt-afvisningen er en SEPARAT beslutning, der
    publiceres som sit eget event med `stage: "object"`. En læser kan dermed
    se at kaldedgang blev givet og objektadgang nægtet, i stedet for at
    gætte ud fra ét sammenblandet `state`-felt.

    Kaldet sker inde i aktør-scopet, så `publish()` læser den verificerede
    identitet. `grund` er et kapabilitetsnavn — aldrig et token eller en
    credential.
    """
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish(
            "tool.mcp_denied",
            {"target": maal, "kind": slags, "grund": grund, "stage": stage},
        )
    except Exception:  # en audit-fejl må ikke ændre afvisningen
        logger.warning("mcp_denied_event_fejlede target=%s", maal, exc_info=True)


class CapabilityGate(Middleware):
    """Fail-closed autorisation pr. værktøj og resource.

    Bærer også AKTØREN (A3, 2/12-2026): den verificerede principal sættes som
    ContextVar, så ethvert `event_bus.publish()` i kaldet bærer hvem der
    udførte det. Kilden er `request.state` — fyldt af middlewareen fra et
    verificeret token — og aldrig klientens egne argumenter eller headers.

    Scopet åbnes FØR autorisationsbeslutningen, ikke efter. En afvist
    handling skal også kunne attribueres; ellers ved man kun at NOGEN blev
    afvist, ikke hvem.
    """

    async def on_list_tools(self, context, call_next):
        from core.services.mcp_capabilities import authorize_tool

        uid, role = _principal_fra_request()
        return [tool for tool in await call_next(context)
                if authorize_tool(role, tool.name, uid)[0]]

    async def on_list_resources(self, context, call_next):
        from core.services.mcp_capabilities import authorize_resource

        uid, role = _principal_fra_request()
        return [resource for resource in await call_next(context)
                if authorize_resource(role, str(resource.uri), uid)[0]]

    async def on_list_resource_templates(self, context, call_next):
        from core.services.mcp_capabilities import RESOURCE_CAPABILITIES, authorize_resource

        uid, role = _principal_fra_request()
        return [template for template in await call_next(context)
                if template.uri_template in RESOURCE_CAPABILITIES
                and authorize_resource(role, template.uri_template, uid)[0]]

    @staticmethod
    def _aktor(
        uid: str | None, rolle: str | None, navn: str, slags: str, tilstand: str
    ) -> dict[str, str]:
        """Aktøren ved eventets FØDSEL — fastholdt før asynkron persistens.

        `tilstand` skelner situationerne GPT bad om at kunne se forskel på:
        `authorized` (verificeret og tilladt), `denied` (verificeret, men
        afvist), `unauthenticated` (ingen principal i requesten). Ugyldig
        autentifikation når aldrig hertil — middlewareen svarer 401 først.

        `stage: "capability"` er med vilje eksplicit: denne aktør repræsenterer
        CAPABILITY-beslutningen, ikke en fuldt gennemført handling. Objekt-,
        mandat- og approval-beslutninger ligger senere i kæden og får deres
        eget `stage`, så `authorized` her aldrig læses som «handlingen blev
        udført». Det var GPT's punkt 1: capability-adgang er ikke objektadgang.
        """
        return {
            "principal_id": str(uid or ""),
            "role": str(rolle or ""),
            "kind": slags,
            "target": navn,
            "state": tilstand,
            "stage": "capability",
        }

    async def on_call_tool(self, context, call_next):
        from core.eventbus.context import with_actor_context
        from core.services.mcp_capabilities import authorize_tool

        navn = getattr(context.message, "name", "") or ""
        _uid, rolle = _principal_fra_request()
        tilladt, grund = authorize_tool(rolle, navn, _uid)
        tilstand = "authorized" if tilladt else ("denied" if _uid else "unauthenticated")
        with with_actor_context(self._aktor(_uid, rolle, navn, "tool", tilstand)):
            if not tilladt:
                logger.warning(
                    "mcp_capability_denied tool=%s role=%s grund=%s",
                    navn,
                    rolle,
                    grund,
                )
                _publicer_afvisning("tool", navn, grund)
                raise _afvis(grund)
            return await call_next(context)

    async def on_read_resource(self, context, call_next):
        from core.eventbus.context import with_actor_context
        from core.services.mcp_capabilities import authorize_resource

        uri = str(getattr(context.message, "uri", "") or "")
        _uid, rolle = _principal_fra_request()
        tilladt, grund = authorize_resource(rolle, uri, _uid)
        tilstand = "authorized" if tilladt else ("denied" if _uid else "unauthenticated")
        with with_actor_context(self._aktor(_uid, rolle, uri, "resource", tilstand)):
            if not tilladt:
                logger.warning(
                    "mcp_capability_denied resource=%s role=%s grund=%s",
                    uri,
                    rolle,
                    grund,
                )
                _publicer_afvisning("resource", uri, grund)
                raise _afvis(grund)
            return await call_next(context)


mcp.add_middleware(CapabilityGate())
