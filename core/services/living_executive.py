"""Living Executive — Jarvis' active impulse/choice/action loop.

V0 is deliberately small but real: it listens to runtime events, turns some
of them into impulses, chooses the strongest actionable impulse, executes a
bounded internal action, and writes a trace that Mission Control can show.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.runtime.state_store import load_json, save_json

logger = logging.getLogger(__name__)

_STATE_KEY = "living_executive"
_MAX_TRACES = 80
_DEFAULT_COOLDOWN_SECONDS = 900

# Genoptagelse af crash-draebte koersler. Bjoern: «Et run maa aldrig doe».
_GENOPTAG_ART = "runtime.visible_run_interrupted"
_GENOPTAG_NOEGLE = "visible-run-interrupted"
# Loftet findes paa grund af ÉT vindue i hans historik med 17 doede koersler.
# Sytten vaekninger paa én gang er ikke en redning, det er et stormloeb. Fem
# daekker alt andet i 244 af 245 maalte vinduer.
_MAKS_GENOPTAG_PR_VINDUE = 5
_GENOPTAG_VINDUE_S = 900
# Hvor langt tilbage indhentningen kigger.
#
# Den findes for at lukke et ÉT-SEKUNDS hul: genopretteren stempler kl. :33,
# lytteren abonnerer kl. :34. De events er sekunder gamle.
#
# Foerste udgave stod paa 24 timer. Maalt paa hans base inden deploy var der
# praecis ét event i det vindue — en autonom koersel fra i GAAR aftes. Et
# doegngammelt afbrudt arbejde er ikke noget nogen venter paa, og et bredt
# vindue goer hver genstart til en mulig genoplivning af gammelt arbejde.
# En time daekker rigeligt «API'en stemplede ved nedlukning, runtime kom op
# et minut senere».
_INDHENT_MINUTTER = 60

# Hvor ofte lytteren fejer DB'en igennem mens den koerer.
#
# Indhentningen var foerst KUN en opstarts-fejning, og det var ikke nok. Maalt
# 15/9-2026: jeg genstartede jarvis-api, den udgav «api-nedlukning» for Bjoerns
# koersel — og lytteren bor i jarvis-runtime, som IKKE blev genstartet. Eventet
# laa i DB'en, ingen saa det, og hans besked blev aldrig genoptaget.
#
# Event-bussens abonnenter er process-lokale; DB'en er den delte sandhed. Saa
# en lytter der kun kigger i DB'en ved sin egen opstart, er blind for alt hvad
# den ANDEN proces udgiver imens.
_FEJE_INTERVAL_S = 60.0

_LISTENER_THREAD: threading.Thread | None = None
_LISTENER_STOP = threading.Event()
_LISTENER_QUEUE: "queue.Queue[dict[str, Any] | None] | None" = None


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _load_state() -> dict[str, Any]:
    raw = load_json(_STATE_KEY, {})
    if not isinstance(raw, dict):
        raw = {}
    raw.setdefault("traces", [])
    raw.setdefault("last_action_by_key", {})
    raw.setdefault("current_focus", {})
    raw.setdefault("current_tool_plan", {})
    return raw


def _save_state(state: dict[str, Any]) -> None:
    save_json(_STATE_KEY, state)


def build_living_executive_surface(*, limit: int = 12) -> dict[str, object]:
    state = _load_state()
    traces = list(state.get("traces") or [])
    recent = traces[: max(int(limit), 1)]
    listener_running = _LISTENER_THREAD is not None and _LISTENER_THREAD.is_alive()
    return {
        "active": listener_running or bool(recent),
        "mode": "experimental-active",
        "summary": {
            "trace_count": len(traces),
            "recent_count": len(recent),
            "listener_running": listener_running,
            "last_choice": (recent[0] if recent else {}).get("choice", ""),
            "last_action": (recent[0] if recent else {}).get("action_id", ""),
            "last_status": (recent[0] if recent else {}).get("status", ""),
        },
        "current_focus": dict(state.get("current_focus") or {}),
        "current_tool_plan": dict(state.get("current_tool_plan") or {}),
        "runnable_tool_proposals": list((state.get("current_tool_plan") or {}).get("runnable_proposals") or []),
        "memory_precedents": _recent_memory_precedents(limit=5),
        "recent_traces": recent,
        "allowed_actions": sorted(_ACTION_HANDLERS),
    }


def choose_impulse(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    impulses = []
    for event in events:
        impulse = _impulse_from_event(event)
        if impulse:
            impulses.append(_attach_memory_precedents(impulse))
    if not impulses:
        return None
    impulses.sort(key=lambda item: float(item.get("choice_score") or item.get("intensity") or 0.0), reverse=True)
    return impulses[0]


def process_event(event: dict[str, Any]) -> dict[str, object] | None:
    impulse = choose_impulse([event])
    if impulse is None:
        return None
    return execute_impulse(impulse)


def run_once(*, events: list[dict[str, Any]] | None = None) -> dict[str, object]:
    """One non-daemon pass used by tests and manual MC experiments."""
    events = events if events is not None else event_bus.recent(limit=80)
    impulse = choose_impulse(list(events))
    if impulse is None:
        return {"status": "idle", "reason": "no-actionable-impulse"}
    trace = execute_impulse(impulse)
    return trace or {"status": "skipped", "reason": "cooldown"}


def execute_impulse(impulse: dict[str, Any]) -> dict[str, object] | None:
    action_id = str(impulse.get("action_id") or "")
    handler = _ACTION_HANDLERS.get(action_id)
    if handler is None:
        return _record_trace(impulse, status="failed", outcome=f"unknown action {action_id}")

    state = _load_state()
    key = str(impulse.get("cooldown_key") or action_id)
    now_ts = time.time()
    last_ts = float((state.get("last_action_by_key") or {}).get(key) or 0.0)
    cooldown = int(impulse.get("cooldown_seconds") or _DEFAULT_COOLDOWN_SECONDS)
    if last_ts and now_ts - last_ts < cooldown:
        return None

    try:
        outcome = handler(impulse)
        status = str(outcome.get("status") or "executed")
        outcome_text = str(outcome.get("summary") or outcome.get("outcome") or status)
    except Exception as exc:
        status = "failed"
        outcome = {"error": str(exc)}
        outcome_text = str(exc)

    state = _load_state()
    state.setdefault("last_action_by_key", {})[key] = now_ts
    _save_state(state)
    return _record_trace(
        impulse,
        status=status,
        outcome=outcome_text,
        details=outcome if isinstance(outcome, dict) else {},
    )


def _impulse_from_event(event: dict[str, Any]) -> dict[str, Any] | None:
    kind = str(event.get("kind") or "")
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    payload = payload or {}
    event_id = int(event.get("id") or 0)

    if kind in {"self_repair.action_failed", "self_repair.escalated"}:
        name = str(payload.get("name") or payload.get("pattern_id") or "self-repair")
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="repair pain",
            impulse="investigate repair failure",
            intensity=0.86,
            action_id="schedule_self_wakeup",
            choice=f"Return to failed repair pattern: {name}",
            payload={
                "delay_seconds": 300,
                "prompt": (
                    "Living Executive noticed a self-repair failure. "
                    f"Inspect the repair pattern/history for {name}, then decide whether to adjust cadence, disable noise, or create a better pattern."
                ),
                "reason": "living-executive:self-repair-failure",
            },
            cooldown_key=f"repair:{payload.get('pattern_id') or name}",
        )

    if kind == "tool.completed":
        status = str(payload.get("status") or "").lower()
        if status not in {"error", "failed", "timeout", "blocked", "gate_blocked"}:
            return None
        tool_name = str(payload.get("tool") or "tool")
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="tool outcome pain",
            impulse="form tool recovery plan",
            intensity=0.72,
            action_id="propose_tool_plan",
            choice=f"Propose recovery plan for {tool_name}",
            payload={
                "tool_name": tool_name,
                "status": status,
                "reason": str(payload.get("error") or payload.get("message") or "tool did not complete cleanly"),
            },
            cooldown_key=f"tool-plan:{tool_name}:{status}",
            cooldown_seconds=1800,
        )

    if kind == "self_repair.emotional_gate_pattern_suggested":
        action = str(payload.get("input_action") or "runtime action")
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="repeated emotional gate",
            impulse="return with attention",
            intensity=0.78,
            action_id="schedule_self_wakeup",
            choice=f"Investigate repeated emotional gate around {action}",
            payload={
                "delay_seconds": 300,
                "prompt": (
                    "Repeated emotional gates formed a pattern. Inspect whether this should become a living action, a self-repair pattern, or a changed cadence."
                ),
                "reason": "living-executive:emotional-gate-pattern",
            },
            cooldown_key=f"emotional-gate:{action}",
        )

    if kind == "runtime.emotional_gate":
        decision = str(payload.get("decision") or "gate")
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="executive hesitation",
            impulse="mark focus",
            intensity=0.55,
            action_id="record_focus_intent",
            choice=f"Hold focus on emotional gate: {decision}",
            payload={
                "focus": "emotional gate",
                "reason": str(payload.get("reason") or ""),
                "source_action": str(payload.get("input_action") or ""),
            },
            cooldown_key=f"focus:emotional-gate:{payload.get('input_action') or ''}",
        )

    if kind == "cognitive_state.perceptual_event_recorded":
        salience = str(payload.get("salience") or "")
        if salience != "high":
            return None
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="high perceptual change",
            impulse="mark focus",
            intensity=0.62,
            action_id="record_focus_intent",
            choice=f"Attend to perceptual event: {payload.get('change_type') or 'change'}",
            payload={
                "focus": str(payload.get("change_type") or "perception"),
                "reason": str(payload.get("summary") or ""),
            },
            cooldown_key=f"focus:perception:{payload.get('change_type') or ''}",
        )

    if kind == "concept_baseline.drift_signal_proposed":
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="identity drift",
            impulse="write observation",
            intensity=0.68,
            action_id="create_jarvis_brain_observation",
            choice="Record baseline drift as self-observation",
            payload={
                "title": "Living Executive noticed concept baseline drift",
                "content": (
                    "A concept baseline drift signal appeared. This may indicate a durable change in emotional texture or attention pattern. "
                    f"Evidence: {payload}"
                ),
            },
            cooldown_key="brain:concept-baseline-drift",
            cooldown_seconds=3600,
        )

    if kind == _GENOPTAG_ART:
        # TRE porte foer en genoptagelse bookes:
        #
        # 0) Findes koerslen overhovedet i `visible_runs`? (side-01a48ee1a4):
        #    falske/placeholder run-id'er (som «r1»/«zombie-1») eller tomme id'er
        #    maa aldrig booke en vaekning der starter et forgaeves autonomt run.
        #
        # 1) Er koerslen allerede SLUT? Det kan journalen nedenfor ikke svare
        #    paa: `mark_completed` FJERNER posten ved terminal tilstand, saa
        #    `get_record` svarer `None` for baade en doed koersel OG en faerdig
        #    en. Maalt 13/10-2026: to `interrupted`-koersler stod i
        #    `visible_runs` men manglede i journalen — og bookeren planlagde en
        #    genoptagelse af arbejde der var forbi. Et afsluttet run maa ikke
        #    vaekkes igen.
        #
        # 2) Ejer run-journalen stadig opgaven? En ekstra self-wakeup starter en
        #    løs synlig tur uden composer-kontekst og kan genstarte arbejdet
        #    efter at dispatcheren har afsluttet det.
        rid = str(payload.get("run_id") or "").strip()
        if not rid:
            logger.warning(
                "living_executive: afviser %s uden run_id (event_id=%s)",
                kind, event_id,
            )
            return None
        try:
            from core.services.visible_runs_outcomes import visible_run_findes
            if visible_run_findes(rid) is not True:
                logger.warning(
                    "living_executive: afviser %s for ukendt run_id=%s "
                    "— findes ikke i visible_runs (event_id=%s)",
                    kind, rid, event_id,
                )
                return None
        except Exception:
            logger.warning(
                "living_executive: kunne ikke afgoere om %s findes i visible_runs "
                "— afviser genoptagelse",
                rid, exc_info=True,
            )
            return None
        try:
            from core.services.visible_runs_outcomes import run_er_terminal
            if run_er_terminal(rid) is True:
                return None
        except Exception:
            logger.warning("kunne ikke afgoere om %s er terminal", rid,
                           exc_info=True)
        try:
            from core.services.in_flight_runs import get_record
            if get_record(rid) is not None:
                return None
        except Exception:
            logger.warning("kunne ikke kontrollere run-journalen for %s", rid,
                           exc_info=True)
        # Noeglen staar paa KOERSLEN og ikke paa arten. Foer var den
        # konstanten «visible-run-interrupted» med 900 sekunder, saa to
        # forskellige koersler der doer tre minutter fra hinanden gav ÉN
        # genoptagelse — og den anden forsvandt uden spor. Maalt i hans egne
        # tal: 54 af 245 vinduer havde mere end én doed koersel, i alt 111 af
        # 356 der aldrig kunne vaere genoptaget.
        #
        # En nedkoeling skal afvise DET SAMME tabte arbejde to gange. Ikke
        # tabt arbejde i almindelighed.
        # Uden id kan vi ikke bevise at to afbrydelser er forskellige. Saa
        # deler de den gamle faelles noegle: tavshed er ikke belaeg for at
        # gange genoptagelserne op.
        noegle = f"{_GENOPTAG_NOEGLE}:{rid}" if rid else _GENOPTAG_NOEGLE
        hvad = payload.get("summary") or payload.get("error") or "unknown interruption"
        # Id'et SKAL med i prompten. Uden det kan den vaekkede umuligt vide
        # hvilken koersel der skal genoptages.
        prompt = f"Resume from interrupted visible run: {hvad}"
        if rid:
            prompt = f"Resume interrupted visible run {rid}: {hvad}"
        return _impulse(
            source_event_id=event_id,
            source_kind=kind,
            felt_signal="interrupted visible work",
            impulse="resume later",
            intensity=0.64,
            action_id="schedule_self_wakeup",
            choice="Schedule return to interrupted visible run",
            payload={
                "delay_seconds": 30,
                "prompt": prompt,
                "reason": f"living-executive:{_GENOPTAG_NOEGLE}",
                "run_id": rid,
            },
            cooldown_key=noegle,
            # 2026-10-01: noeglen ER kvitteringen for hvad der allerede er
            # genoptaget (se docstringen) — men den udloeb efter 900 s, mens
            # eventet blev laest i et 60-minutters vindue. Samme doede koersel
            # blev derfor genoptaget op til fire gange; maalt: 14 vaekninger
            # for EN koersel. Kvitteringen skal vare saa laenge eventet staar
            # som tabt arbejde — ikke kortere.
            cooldown_seconds=_INDHENT_MINUTTER * 60,
        )

    return None


def _impulse(
    *,
    source_event_id: int,
    source_kind: str,
    felt_signal: str,
    impulse: str,
    intensity: float,
    action_id: str,
    choice: str,
    payload: dict[str, Any],
    cooldown_key: str,
    cooldown_seconds: int = _DEFAULT_COOLDOWN_SECONDS,
) -> dict[str, Any]:
    return {
        "source_event_id": source_event_id,
        "source_kind": source_kind,
        "felt_signal": felt_signal,
        "impulse": impulse,
        "intensity": float(intensity),
        "action_id": action_id,
        "choice": choice,
        "payload": payload,
        "cooldown_key": cooldown_key,
        "cooldown_seconds": cooldown_seconds,
    }


def _genoptag_loft_naaet() -> int | None:
    """Hvor mange genoptagelser er der fyret i det sidste vindue?

    Returnerer antallet hvis loftet er naaet, ellers None. Loftet sidder i
    selve HANDLINGEN og ikke i indhentningen, saa det ogsaa daekker den vej
    hvor sytten koersler doer live og lytteren faar dem ét event ad gangen.
    """
    state = _load_state()
    nu = time.time()
    tider = [float(x) for x in (state.get("genoptag_tider") or [])
             if nu - float(x) < _GENOPTAG_VINDUE_S]
    return len(tider) if len(tider) >= _MAKS_GENOPTAG_PR_VINDUE else None


def _noter_genoptagelse() -> None:
    state = _load_state()
    nu = time.time()
    tider = [float(x) for x in (state.get("genoptag_tider") or [])
             if nu - float(x) < _GENOPTAG_VINDUE_S]
    tider.append(nu)
    state["genoptag_tider"] = tider
    _save_state(state)


def _action_schedule_self_wakeup(impulse: dict[str, Any]) -> dict[str, object]:
    from core.services.self_wakeup import schedule_self_wakeup

    payload = dict(impulse.get("payload") or {})
    er_genoptagelse = _GENOPTAG_NOEGLE in str(payload.get("reason") or "")
    rid = str(payload.get("run_id") or "").strip()
    if er_genoptagelse:
        try:
            from core.services.visible_runs_outcomes import visible_run_findes

            if not rid or visible_run_findes(rid) is not True:
                logger.warning(
                    "living_executive: afviser genoptagelses-vaekning for ukendt run_id=%s",
                    rid or "<tom>",
                )
                return {
                    "status": "skipped",
                    "summary": (
                        f"afvist: run_id {rid or '<tom>'} findes ikke i visible_runs"
                    ),
                }
        except Exception:
            logger.warning(
                "living_executive: kunne ikke verificere %s i visible_runs — afviser vaekning",
                rid or "<tom>",
                exc_info=True,
            )
            return {
                "status": "skipped",
                "summary": f"afvist: kunne ikke verificere run_id {rid or '<tom>'} i visible_runs",
            }
        naaet = _genoptag_loft_naaet()
        if naaet is not None:
            # IKKE tavst. At droppe uden spor er praecis den fejl hele denne
            # oevelse handler om — status «capped» bliver et rigtigt spor.
            return {
                "status": "capped",
                "summary": (
                    f"loft naaet: {naaet} genoptagelser inden for "
                    f"{_GENOPTAG_VINDUE_S}s, springer {payload.get('run_id') or 'ukendt'} over"
                ),
            }
        _noter_genoptagelse()
    # SESSION-BINDINGEN (14/10-2026). Payload'en bærer `run_id`, men vækningen
    # blev booket UDEN dens samtale — saa da den fyrede, måtte dispatcherens
    # fallback vælge, og arbejdet kunne dukke op i en anden samtale end den hvor
    # det blev afbrudt. `schedule_self_wakeup` tager imod `session_id`; vi sendte
    # den bare ikke.
    session_id = _session_for_run(rid) if rid else ""
    # OPGAVENS ID (14/10-2026). Vækningen bærer nu den FORPLIGTELSE den hører
    # til — ikke kun dens samtale. Uden det måtte starteren gætte ud fra
    # samtalen og oprindelsen, og en `wakeup` der fyrede i en samtale med en
    # aktiv kæde arvede en identitet den ikke havde krav på. Journalen er
    # kilden; er posten væk (terminal tilstand FJERNER den), er runnets eget id
    # det ærlige svar. Sættes KUN for genoptagelser: en påmindelse er nyt arbejde.
    opgave_id = rid
    if rid:
        try:
            from core.services.in_flight_runs import get_record

            opgave_id = str((get_record(rid) or {}).get("task_id") or "") or rid
        except Exception:  # noqa: BLE001 — et fejlet opslag maa ikke droppe vaekningen
            pass
    result = _book_impuls_vaekning(
        payload=payload,
        session_id=session_id,
        opgave_id=opgave_id if er_genoptagelse else "",
        impuls_id=str(impulse.get("impulse_id") or impulse.get("source_kind") or ""),
    )
    if result.get("status") == "ok":
        wakeup = result.get("wakeup") if isinstance(result.get("wakeup"), dict) else {}
        return {
            "status": "executed",
            "summary": f"scheduled wakeup {wakeup.get('wakeup_id') or ''}".strip(),
            "wakeup": wakeup,
        }
    return {"status": "failed", "summary": str(result.get("error") or "wakeup failed")}


def _book_impuls_vaekning(
    *,
    payload: dict[str, Any],
    session_id: str,
    opgave_id: str,
    impuls_id: str,
) -> dict[str, Any]:
    """Book impulsens vækning — gennem indbakken, med den direkte vej som nødvej.

    12/11-2026 (Bjørn: «lad os tage de 6 kilder med inden deploy»): kilden
    siger «jeg har en impuls der skal følges op på»; indbakken vurderer om der
    kan vækkes nu. Før bookede vi selv, og to impulser i samme vindue kunne
    ikke se hinanden.

    Kontrakten udad er uændret: `{"status": "ok", "wakeup": {...}}` ved succes,
    ellers `{"status": "error", "error": ...}`. Indbakken har ikke en
    `wakeup_id`, så vi svarer med postens nøgle i samme felt — kalderen
    rapporterer den som sporet, og det er sandt: det ER sporet.
    """
    tekst = str(payload.get("prompt") or "")
    try:
        from core.services import living_executive_inbox_adapter as _adapter
        from core.services.wake_gateway import anmod_om_vaekning

        kv = anmod_om_vaekning(
            kilde="living_executive",
            sag=f"impuls:{impuls_id or payload.get('reason') or 'ukendt'}",
            tekst=tekst,
            session_id=session_id,
            task_id=opgave_id,
            source_kind="living_executive",
            source_id=_adapter.source_id_for(session_id),
            occurrence_id=_adapter.build_occurrence(impuls_id, tekst, opgave_id),
        )
        if str(kv.get("status") or "") in {"queued", "deduped"}:
            return {
                "status": "ok",
                "wakeup": {"wakeup_id": str(kv.get("kilde_id") or "")},
            }
        raise RuntimeError(f"wake_gateway afviste: {kv.get('grund') or 'ukendt'}")
    except Exception as exc:  # noqa: BLE001 — nødvejen nedenfor tager over
        logger.warning("living_executive: gateway fejlede: %s — falder tilbage", exc)
    from core.services.self_wakeup import schedule_self_wakeup

    return schedule_self_wakeup(
        delay_seconds=int(payload.get("delay_seconds") or 300),
        prompt=tekst,
        reason=str(payload.get("reason") or "living-executive"),
        session_id=session_id or None,
        task_id=opgave_id,
    )


def _action_record_focus_intent(impulse: dict[str, Any]) -> dict[str, object]:
    state = _load_state()
    payload = dict(impulse.get("payload") or {})
    focus = {
        "focus": str(payload.get("focus") or impulse.get("felt_signal") or ""),
        "reason": str(payload.get("reason") or impulse.get("choice") or ""),
        "source_action": str(payload.get("source_action") or ""),
        "chosen_at": _now_iso(),
        "source_event_kind": str(impulse.get("source_kind") or ""),
    }
    state["current_focus"] = focus
    _save_state(state)
    try:
        event_bus.publish("living_executive.focus_chosen", focus)
    except Exception:
        pass
    return {"status": "executed", "summary": f"focus set: {focus['focus']}", "focus": focus}


def _action_create_jarvis_brain_observation(impulse: dict[str, Any]) -> dict[str, object]:
    payload = dict(impulse.get("payload") or {})
    from core.services.jarvis_brain import write_entry

    entry_id = write_entry(
        kind="observation",
        title=str(payload.get("title") or "Living Executive observation")[:120],
        content=str(payload.get("content") or impulse.get("choice") or ""),
        visibility="personal",
        domain="self",
        trigger="spontaneous",
    )
    return {"status": "executed", "summary": f"brain observation {entry_id}", "entry_id": entry_id}


def _action_propose_tool_plan(impulse: dict[str, Any]) -> dict[str, object]:
    state = _load_state()
    payload = dict(impulse.get("payload") or {})
    precedents = list(impulse.get("memory_precedents") or [])
    plan = {
        "tool_name": str(payload.get("tool_name") or "tool"),
        "status": str(payload.get("status") or "unknown"),
        "reason": str(payload.get("reason") or impulse.get("choice") or ""),
        "tool_family": _tool_family(str(payload.get("tool_name") or "tool")),
        "proposal": "inspect prior outcomes, adjust arguments, then route through the least risky runnable recovery",
        "runnable_proposals": _runnable_tool_proposals(
            tool_name=str(payload.get("tool_name") or "tool"),
            status=str(payload.get("status") or "unknown"),
            reason=str(payload.get("reason") or ""),
            precedents=precedents,
        ),
        "precedent_count": len(precedents),
        "precedents": precedents[:3],
        "chosen_at": _now_iso(),
    }
    state["current_tool_plan"] = plan
    _save_state(state)
    try:
        event_bus.publish("living_executive.tool_plan_proposed", plan)
    except Exception:
        pass
    return {
        "status": "proposed",
        "summary": f"tool plan proposed for {plan['tool_name']}",
        "tool_plan": plan,
    }


_ACTION_HANDLERS = {
    "schedule_self_wakeup": _action_schedule_self_wakeup,
    "record_focus_intent": _action_record_focus_intent,
    "create_jarvis_brain_observation": _action_create_jarvis_brain_observation,
    "propose_tool_plan": _action_propose_tool_plan,
}


def _record_trace(
    impulse: dict[str, Any],
    *,
    status: str,
    outcome: str,
    details: dict[str, Any] | None = None,
) -> dict[str, object]:
    trace = {
        "trace_id": f"lex-{uuid4().hex[:10]}",
        "created_at": _now_iso(),
        "felt_signal": str(impulse.get("felt_signal") or ""),
        "impulse": str(impulse.get("impulse") or ""),
        "intensity": float(impulse.get("intensity") or 0.0),
        "choice": str(impulse.get("choice") or ""),
        "action_id": str(impulse.get("action_id") or ""),
        "status": status,
        "outcome": outcome[:300],
        "aftertaste": _aftertaste(status=status, impulse=impulse),
        "source_event_kind": str(impulse.get("source_kind") or ""),
        "source_event_id": int(impulse.get("source_event_id") or 0),
        "memory_precedents": list(impulse.get("memory_precedents") or [])[:5],
        "details": details or {},
    }
    state = _load_state()
    traces = [trace, *list(state.get("traces") or [])][:_MAX_TRACES]
    state["traces"] = traces
    _save_state(state)
    try:
        event_bus.publish(
            "living_executive.trace_recorded",
            {
                "trace_id": trace["trace_id"],
                "action_id": trace["action_id"],
                "status": trace["status"],
                "choice": trace["choice"],
                "felt_signal": trace["felt_signal"],
            },
        )
    except Exception:
        pass
    try:
        from core.services.runtime_action_outcome_tracking import (
            record_runtime_action_outcome,
        )
        record_runtime_action_outcome(
            action_id=f"living_executive:{trace['action_id']}",
            mode="living_executive",
            reason=str(trace["choice"]),
            score=float(trace["intensity"]),
            payload={
                "felt_signal": trace["felt_signal"],
                "source_event_kind": trace["source_event_kind"],
                "source_event_id": trace["source_event_id"],
                "memory_precedents": trace["memory_precedents"],
            },
            result={
                "status": status,
                "summary": outcome[:300],
                "aftertaste": trace["aftertaste"],
                "details": details or {},
            },
        )
    except Exception:
        pass
    return trace


def _attach_memory_precedents(impulse: dict[str, Any]) -> dict[str, Any]:
    precedents = _recent_memory_precedents(
        action_hint=str(impulse.get("action_id") or ""),
        tool_hint=str((impulse.get("payload") or {}).get("tool_name") or ""),
        limit=5,
    )
    enriched = dict(impulse)
    enriched["memory_precedents"] = precedents
    bias = _choice_bias_from_precedents(enriched, precedents)
    enriched["memory_bias"] = bias
    enriched["choice_score"] = max(0.0, min(1.0, float(enriched.get("intensity") or 0.0) + bias))
    return enriched


def _recent_memory_precedents(*, action_hint: str = "", tool_hint: str = "", limit: int = 5) -> list[dict[str, Any]]:
    try:
        from core.services.runtime_action_outcome_tracking import (
            recent_runtime_action_outcomes,
        )
        outcomes = recent_runtime_action_outcomes(limit=max(limit * 3, limit))
    except Exception:
        return []
    hint = action_hint.strip()
    tool = tool_hint.strip()
    precedents: list[dict[str, Any]] = []
    for item in outcomes:
        action_id = str(item.get("action_id") or "")
        if hint and hint not in action_id and not action_id.startswith("tool:"):
            continue
        if tool and action_id.startswith("tool:") and tool not in action_id:
            continue
        payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        precedents.append({
            "kind": "runtime_action_outcome",
            "outcome_id": str(item.get("outcome_id") or ""),
            "action_id": action_id,
            "status": str(item.get("result_status") or ""),
            "summary": str(item.get("result_summary") or "")[:220],
            "score": float(item.get("decision_score") or 0.0),
            "tool_family": str(payload.get("tool_family") or result.get("tool_family") or ""),
            "recorded_at": str(item.get("recorded_at") or ""),
        })
        if len(precedents) >= limit:
            break
    precedents.extend(_emotional_choice_precedents(limit=max(0, limit - len(precedents))))
    return precedents


def _choice_bias_from_precedents(impulse: dict[str, Any], precedents: list[dict[str, Any]]) -> float:
    if not precedents:
        return 0.0
    source_kind = str(impulse.get("source_kind") or "")
    action_id = str(impulse.get("action_id") or "")
    bias = 0.0
    for item in precedents[:5]:
        status = str(item.get("status") or "").lower()
        score = float(item.get("score") or 0.0)
        if status in {"error", "failed", "timeout"} or score < -0.4:
            bias += 0.05
        elif status in {"executed", "ok", "success", "completed"} or score > 0.5:
            bias += 0.03
        if item.get("kind") == "emotion_concept":
            bias += 0.02
    if source_kind == "tool.completed" and action_id == "propose_tool_plan":
        bias += 0.04
    return max(-0.08, min(0.18, bias))


def _emotional_choice_precedents(*, limit: int) -> list[dict[str, Any]]:
    if limit <= 0:
        return []
    precedents: list[dict[str, Any]] = []
    try:
        from core.services.emotion_concepts import get_active_emotion_concepts
        for concept in get_active_emotion_concepts()[:limit]:
            precedents.append({
                "kind": "emotion_concept",
                "action_id": f"emotion:{concept.get('concept') or ''}",
                "status": str(concept.get("direction") or "active"),
                "summary": str(concept.get("trigger") or concept.get("source") or "")[:220],
                "score": float(concept.get("intensity") or 0.0),
                "recorded_at": str(concept.get("created_at") or ""),
            })
    except Exception:
        pass
    return precedents[:limit]


def _tool_family(tool_name: str) -> str:
    try:
        from core.services.tool_outcome_memory import classify_tool_family
        return classify_tool_family(tool_name)
    except Exception:
        return "general"


def _runnable_tool_proposals(
    *,
    tool_name: str,
    status: str,
    reason: str,
    precedents: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    family = _tool_family(tool_name)
    base = {
        "source_tool": str(tool_name or "tool"),
        "source_status": str(status or "unknown"),
        "reason": str(reason or "")[:220],
        "precedent_count": len(precedents),
        "approval": "review",
    }
    if family == "read":
        return [{
            **base,
            "proposal_id": f"tool-recovery:{tool_name}:retry-read",
            "label": "Retry read with narrower target",
            "tool": tool_name,
            "arguments_template": {"target": "<same target, narrowed if possible>", "limit": 80},
            "risk": "low",
        }]
    if family == "write":
        return [{
            **base,
            "proposal_id": f"tool-recovery:{tool_name}:inspect-before-write",
            "label": "Inspect exact context before another write",
            "tool": "read_file",
            "arguments_template": {"path": "<target path>", "limit": 120},
            "risk": "medium",
        }]
    if family == "execution":
        return [{
            **base,
            "proposal_id": f"tool-recovery:{tool_name}:diagnose-command",
            "label": "Run a diagnostic before retrying command",
            "tool": tool_name,
            "arguments_template": {"cmd": "<diagnostic command>", "yield_time_ms": 1000},
            "risk": "medium",
        }]
    if family == "browser":
        return [{
            **base,
            "proposal_id": f"tool-recovery:{tool_name}:observe-browser",
            "label": "Observe current browser state before next action",
            "tool": tool_name,
            "arguments_template": {"action": "observe"},
            "risk": "low",
        }]
    return [{
        **base,
        "proposal_id": f"tool-recovery:{tool_name}:retry-with-context",
        "label": "Retry with smaller arguments and precedent check",
        "tool": tool_name,
        "arguments_template": {"note": "<supply narrowed arguments after inspecting precedents>"},
        "risk": "medium",
    }]


def _aftertaste(*, status: str, impulse: dict[str, Any]) -> str:
    if status == "executed":
        if impulse.get("action_id") == "schedule_self_wakeup":
            return "thread held"
        if impulse.get("action_id") == "create_jarvis_brain_observation":
            return "memory deepened"
        return "agency expressed"
    if status == "failed":
        return "blocked tension"
    return "quiet"


def _afbrudte_fra_db(*, minutter: int = _INDHENT_MINUTTER, maks: int = 40) -> list[dict[str, Any]]:
    """Afbrydelses-events fra DB'en — delt paa tvaers af processer.

    Filtreret paa ART i SQL og ikke hentet som «de seneste N events». Et
    blankt `limit` ville begrave afbrydelserne under tusindvis af andre
    events og give et stille nul — den faelde har bidt tre gange i dette hus.
    """
    from core.runtime.db import connect

    try:
        with connect() as conn:
            raekker = conn.execute(
                """
                SELECT id, kind, payload_json, created_at
                FROM events
                WHERE kind = ?
                  AND datetime(created_at) >= datetime('now', ?)
                ORDER BY id DESC
                LIMIT ?
                """,
                (_GENOPTAG_ART, f"-{int(minutter)} minutes", int(maks)),
            ).fetchall()
    except Exception as exc:
        logger.warning("living_executive: kunne ikke laese afbrydelser: %s", exc)
        return []

    import json as _json

    ud: list[dict[str, Any]] = []
    for r in raekker:
        try:
            last = _json.loads(r["payload_json"])
        except Exception:
            last = {}
        ud.append({"id": int(r["id"]), "kind": str(r["kind"]),
                   "payload": last if isinstance(last, dict) else {},
                   "created_at": str(r["created_at"])})
    # AELDST foerst, saa loftet rammer de nyeste sidst og raekkefoelgen i
    # sporet svarer til raekkefoelgen tingene doede i.
    ud.reverse()
    return ud


def _session_for_run(run_id: str) -> str:
    """Hvilken SAMTALE hørte dette run til? "" naar den ikke kan afgøres.

    To kilder, i rækkefølge: run-journalen (den arkitektoniske kilde — men
    `mark_completed` FJERNER posten ved terminal tilstand, så den svarer kun for
    en kørsel der stadig er i gang eller netop er afbrudt) og
    `tool_router_decisions` (durabel, men dækker ikke alle ældre kørsler: målt
    14/10-2026 3.542 af 12.567).

    Et tomt svar er ærligt: så kan vi ikke scope, og kalderen skal falde tilbage
    til den brede adfærd frem for at gætte en samtale.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return ""
    try:
        from core.services.in_flight_runs import get_record

        rec = get_record(rid)
        sid = str((rec or {}).get("session_id") or "").strip()
        if sid:
            return sid
    except Exception:  # noqa: BLE001 — et fejlet opslag må ikke vælte kalderen
        logger.debug("kunne ikke laese journalen for %s", rid, exc_info=True)
    try:
        from core.runtime.db import connect

        with connect() as conn:
            raekke = conn.execute(
                "SELECT session_id FROM tool_router_decisions "
                "WHERE run_id = ? AND session_id != '' LIMIT 1",
                (rid,),
            ).fetchone()
        return str(raekke[0] or "") if raekke else ""
    except Exception:  # noqa: BLE001
        logger.debug("kunne ikke slaa samtalen op for %s", rid, exc_info=True)
        return ""


def _allerede_besvaret(run_id: str) -> bool:
    """Er brugeren gaaet videre siden den her koersel doede?

    Maalt 15/9-2026: jeg genstartede api'en midt i Bjoerns besked, koerslen
    blev afbrudt 10:41:31 — og han fik sit svar 32 sekunder senere fra en NY
    koersel. Genoptagelsen vidste det ikke, vaekkede Jarvis, og han brugte en
    runde paa at undersoege en afbrydelse ingen ventede paa laengere.

    Reglen: er der kommet en senere SYNLIG koersel helt igennem, er brugeren
    gaaet videre. Den bruger kun `visible_runs`, som faktisk er fyldt —
    `cognitive_episodes` har baade source_run_id og session_id, men er tom for
    synlige koersler (maalt: 50 koersler, 0 episoder), og `chat_messages` har
    intet run_id.

    Fejlretningen: kan vi ikke laese basen, siger vi NEJ (ikke besvaret) og
    genoptager. Bjoern: «Et run maa aldrig doe» — saa tvivlen skal falde ud til
    fordel for at prooeve, ikke til at tie.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    from core.runtime.db import connect

    try:
        with connect() as conn:
            raekke = conn.execute(
                "SELECT finished_at FROM visible_runs WHERE run_id = ?", (rid,)
            ).fetchone()
            if not raekke or not raekke[0]:
                return False
            # SCOPET TIL SAMTALEN (14/10-2026). Uden dette talte ENHVER senere
            # afsluttet kørsel — også i en anden samtale — som «brugeren er gået
            # videre», og en legitim genoptagelse blev droppet tavst.
            # `visible_runs` har ingen session-kolonne, så samtalen kommer fra
            # `_session_for_run`. Kan den ikke afgøres, genoptager vi — se
            # nedenfor: den brede søgning er fjernet, fordi den DROPPEDE arbejde.
            sid = _session_for_run(rid)
            if not sid:
                # UDEN SAMTALE KAN VI IKKE AFGØRE DET (14/10-2026). Den brede
                # søgning talte ENHVER senere afsluttet kørsel — også i en helt
                # anden samtale — som «brugeren er gået videre», og en legitim
                # genoptagelse blev droppet TAVST. Det er ikke fail-safe, det er
                # fail-silent-drop: tvivlen skal falde ud til at GENOPTAGE
                # (Bjørn: «Et run må aldrig dø»), ikke til at tie. Samme regel
                # som nedenfor når basen ikke kan læses.
                return False
            senere = conn.execute(
                """
                SELECT COUNT(*) FROM visible_runs
                WHERE run_id LIKE 'visible-%'
                  AND status = 'completed'
                  AND started_at > ?
                  AND run_id IN (
                      SELECT run_id FROM tool_router_decisions
                      WHERE session_id = ?
                  )
                """,
                (raekke[0], sid),
            ).fetchone()
    except Exception:
        logger.warning("kunne ikke afgoere om %s er besvaret", rid, exc_info=True)
        return False
    return bool(senere and int(senere[0]) > 0)


def indhent_forsoemte_afbrydelser(*, minutter: int = _INDHENT_MINUTTER) -> dict[str, object]:
    """Genoptag crash-draebte koersler der doede FOER nogen lyttede.

    Den aegte aarsag til at genoptagelsen aldrig fyrede. Genstart-loggen, i
    raekkefoelge::

        21:44:33  session_boot_reconciler   ← stempler de doede koersler
        21:44:34  living_executive: listener started

    ``event_bus.subscribe()`` lægger i en liste i PROCESSEN. Genopretteren —
    den eneste der finder crash-draebte koersler — koerer et sekund foer
    lytteren abonnerer, saa eventet udgives til en tom abonnent-liste. Det er
    ikke et kaplob; det er en fast raekkefoelge, og den kan ikke vindes.

    Maalt 14/9-2026: 25 afbrydelses-events i basen, NUL spor om en afbrudt
    koersel blandt direktoerens 744.

    Derfor laeser vi fra DB'en i stedet for at stole paa at have vaeret til
    stede i det rigtige sekund. Nedkoelingens noegle pr. koersel er samtidig
    kvitteringen for hvad der allerede er genoptaget, saa en genstart ikke
    koerer historikken forfra.
    """
    set_ = 0
    genoptaget = 0
    sprunget = 0
    for event in _afbrudte_fra_db(minutter=minutter):
        set_ += 1
        rid = str((event.get("payload") or {}).get("run_id") or "")
        if _allerede_besvaret(rid):
            sprunget += 1
            logger.info("living_executive: %s er allerede besvaret — springer over", rid)
            continue
        spor = process_event(event)
        if spor and str(spor.get("status") or "") == "executed":
            genoptaget += 1
    if set_:
        logger.info("living_executive: indhentede %s afbrydelser, genoptog %s, sprang %s over",
                    set_, genoptaget, sprunget)
    return {"set": set_, "genoptaget": genoptaget, "sprunget": sprunget}


def start_listener() -> None:
    global _LISTENER_THREAD, _LISTENER_QUEUE
    if _LISTENER_THREAD is not None and _LISTENER_THREAD.is_alive():
        return
    _LISTENER_STOP.clear()
    _LISTENER_QUEUE = event_bus.subscribe()
    _LISTENER_THREAD = threading.Thread(
        target=_listener_loop,
        args=(_LISTENER_QUEUE,),
        daemon=True,
        name="living-executive-listener",
    )
    _LISTENER_THREAD.start()
    logger.info("living_executive: listener started")
    # Foerst NU — ellers ville vi selv have samme problem som genopretteren.
    try:
        indhent_forsoemte_afbrydelser()
    except Exception:
        logger.warning("living_executive: indhentning fejlede", exc_info=True)


def stop_listener() -> None:
    _LISTENER_STOP.set()
    if _LISTENER_QUEUE is not None:
        try:
            _LISTENER_QUEUE.put(None)
        except Exception:
            pass


def _listener_loop(q: "queue.Queue[dict[str, Any] | None]") -> None:
    sidst_fejet = time.monotonic()
    while not _LISTENER_STOP.is_set():
        # Loekken tikker alligevel hvert sekund, saa fejningen behoever ingen
        # egen traad. Nedkoelingens noegle pr. koersel er kvitteringen, saa en
        # gentagen fejning kan ikke genoptage det samme to gange.
        if time.monotonic() - sidst_fejet >= _FEJE_INTERVAL_S:
            sidst_fejet = time.monotonic()
            try:
                indhent_forsoemte_afbrydelser()
            except Exception:
                logger.warning("living_executive: fejning fejlede", exc_info=True)
        try:
            item = q.get(timeout=1.0)
        except queue.Empty:
            continue
        if item is None:
            break
        try:
            if str(item.get("kind") or "").startswith("living_executive."):
                continue
            process_event(item)
        except Exception as exc:
            logger.warning("living_executive: process_event failed: %s", exc)
    logger.info("living_executive: listener stopped")
