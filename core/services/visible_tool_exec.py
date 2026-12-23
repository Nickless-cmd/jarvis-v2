"""Shared tool-exec pump for the visible run (Boy-Scout extraction, 2026-07-19).

Both the first-pass and the agentic-loop tool-execution blocks in ``visible_runs.py``
were near-identical ~120-line pumps: announce each tool_call as a ``working_step``,
re-assert the load-bearing ContextVars (scope / session_id / owner-override) that do
NOT reliably survive the async-generator→executor boundary, snapshot the context, run
the batch in a worker thread (so a slow/hanging tool can't freeze the event loop), and
emit periodic heartbeats so a silent SSE window doesn't get the connection culled.

This helper IS that pump, as an async generator that YIELDS the working_step /
tool_call / heartbeat SSE strings and, on completion, fills ``out`` with the executed
result list + the updated step counter. The agentic-only reasoning-interceptor stays in
the caller (it may mutate the pending tool_calls before this runs).

Path B (``local_tool_exec``): when ``run.local_tool_exec`` is set, each announced call
is registered with ``local_tool_broker`` and emitted as a first-class ``tool_call``
event so the jarvis-code client runs it LOCALLY; the executor then WAITS on the broker
for the client's result instead of running the tool server-side. Default OFF → the
legacy server-side ``_execute_simple_tool_calls`` path is byte-identical to before.

Kept standalone: all imports from ``visible_runs`` are lazy (inside the function) so the
module-level ``from core.services.visible_tool_exec import run_tool_batch`` in
visible_runs.py does not create an import cycle.
"""
from __future__ import annotations

import asyncio
import contextvars as _ctxvars
import itertools
import logging
import time
from typing import AsyncIterator

logger = logging.getLogger(__name__)

# Unik, aldrig-genbrugt sekvens for runtime-ejede kalds-identiteter. Ligger paa
# modulniveau med vilje: en per-batch taeller (step_counter) nulstilles ved retry
# og kan derfor genskabe et id der allerede er udstedt (maalt 30/11-2026).
_RT_KALD_SEQ = itertools.count(1)

#: Hvor mange bølger én arbejdsrunde må afvikle (fase 5, 7/12-2026).
#:
#: Det er IKKE et bestillingsloft: modellen må bestille så mange kald den vil,
#: og de afvikles i bølger af `execution_budget`'s concurrency-grænse inden for
#: samme runde. Tallet er et værn mod en bølge der ikke gør fremgang — fx hvis
#: admission afviser alt — så en fejl i admissionen koster tolv bølger i stedet
#: for en uendelig løkke. 12 × 5 = 60 kald, hvilket er rigeligt over noget
#: observeret behov.
_MAX_BOELGER = 12


def _bruger_til_stede(run) -> bool:
    """Er der et menneske i den anden ende af den her tur?

    ## Hvorfor ikke bare `not run.autonomous`

    Det var svaret indtil nu, og det virker — men kun ved et sammentræf.
    Enhver system-startet tur går I DAG gennem `start_autonomous_run`, som
    sætter flaget. Den dag én ikke gør, vender kategorifejlen tilbage: 105
    blokerede rækker hvor «brugerens besked» i virkeligheden var «Du er i en
    drømmetilstand…» eller «Du bad dig selv: …», fodret ind i en detektor
    bygget til at læse BRUGERENS frustration.

    `origin` navngiver egenskaben direkte i stedet for at hvile på en
    korrelation. Vokabularet er `autonomous_sessions.ORIGINS`, og værdien blev
    allerede beregnet til at route sessionen — den landede bare ikke på
    kørslen før nu.

    Flaget beholdes som faldback for kørsler uden en oprindelse, så adfærden er
    uændret for alt der ikke sætter den.
    """
    # TILSTEDEVÆRELSE FØRST (19/10-2026). Kategorien blev tidligere afgjort af
    # `origin`: enhver kendt system-oprindelse betød «intet menneske». Det er
    # forkert for en vækning, der lander i Bjørns egen samtale — dér ER der et
    # menneske, og præmissen «ingen bruger til stede» var netop falsk i det
    # tilfælde funktionen blev bygget til.
    #
    # Spørgsmålet stilles nu til SESSIONEN, via samme definition som
    # værktøjspolitikken bruger (`presence_for_run`), så de to ikke kan svare
    # forskelligt. Kørslen sætter svaret i konteksten ved start — det er den
    # billige vej, og oprindelsen er kun faldback.
    try:
        from core.services.run_autonomy_context import user_present as _ctx_present
    except Exception:  # kørslen kan mangle konteksten — faldback nedenfor
        _ctx_present = None
    if _ctx_present is not None and _ctx_present():
        return True
    try:
        from core.tools.autonomous_tool_policy import presence_for_run
    except Exception:  # politik-modulet må ikke kunne vælte en tur
        presence_for_run = None
    if presence_for_run is not None and presence_for_run(run):
        return True
    try:
        from core.services.autonomous_sessions import ORIGINS
    except Exception:  # uden vokabularet falder vi tilbage til flaget
        ORIGINS = ()
    o = str(getattr(run, "origin", "") or "").strip().lower()
    if o in ORIGINS:
        return False          # en kendt system-oprindelse: intet menneske
    return not bool(getattr(run, "autonomous", False))


def _vis_argumenter(navn: str, args: dict) -> dict:
    """Argumenterne klienten faar — plus en sti den maa HENTE billedet paa.

    `analyze_image` baerer `image_path`, og det er den sti ventefladen gerne
    ville vise billedet fra. Men stien er Jarvis' egen, og `/visning/billede`
    viser kun det der ligger under `JARVIS_HOME` eller baerer et af hans
    skaermbilled-praefikser — beskaerer han et udsnit til `/tmp/ss_mid.png`,
    svarer ruten 403 og rammen staar tom (maalt paa telefonen 28/9-2026).

    `visnings_sti` giver den sti der VIRKER: originalen naar den maa vises (alt
    uploadet), ellers en hvidlistet kopi. `image_path` staar uroert, saa
    etiketten stadig viser det rigtige filnavn.

    Kaster aldrig: det her sker midt i streamen, og en manglende venteflade maa
    aldrig koste turen.
    """
    from core.services.tool_chip_payload import trim_arguments
    ud = trim_arguments(args)
    if navn != "analyze_image":
        return ud
    try:
        from core.services.vision_preview import visnings_sti
        sti = visnings_sti(str(ud.get("image_path") or ""))
        if sti:
            ud["visning_sti"] = sti
    except Exception:  # noqa: BLE001 — ventefladen er pynt, turen er ikke
        logger.warning("ingen visnings-sti til analyze_image", exc_info=True)
    return ud


def _etabler_kontekst(run, tool_scope: str, *, local: bool) -> list[tuple[object, object]]:
    """Etablér identitet, scope, execution-world og load-bearing ContextVars.

    Skal kaldes FØR `prepare_round`, `_operations_kontekst` og reservation —
    ellers kan `chat_scope_gate`, `workspace_context` og `run_autonomy_context`
    se forældet eller tom kontekst (fx no-op `chat_scope_gate` for `owner`).
    Returnerer reset-par til oprydning i `finally`.
    """
    tokens: list[tuple[object, object]] = []
    if tool_scope:
        try:
            from core.tools.tool_scoping import (
                reset_tool_scope as _reset_scope,
                set_tool_scope as _reassert_scope,
            )
        except ImportError:  # scoping-modulet er valgfrit; uden det er der intet at gendanne
            pass
        else:
            tokens.append((_reset_scope, _reassert_scope(tool_scope)))
    try:
        from core.tools.tool_scoping import (
            reset_local_exec as _reset_local,
            set_local_exec as _set_local,
        )
    except ImportError:  # samme modul som ovenfor; en importfejl maa ikke vaelte eksekveringen
        pass
    else:
        tokens.append((_reset_local, _set_local(bool(local))))
    try:
        from core.identity.workspace_context import (
            _current_state as _ws_state_var,
            set_session_id as _set_sid,
        )
    except ImportError:  # workspace-konteksten er ikke monteret i alle koerselsformer
        pass
    else:
        if getattr(run, "session_id", ""):
            tokens.append((_ws_state_var.reset, _set_sid(run.session_id)))
    try:
        from core.services.run_autonomy_context import set_run_identity as _set_rid
    except ImportError:  # autonomi-konteksten er valgfri for denne vej
        pass
    else:
        _set_rid(run.run_id, getattr(run, "origin", ""))
    try:
        from core.services import override_store as _ovs
    except ImportError:  # override-store er en sidegren; uden den er der intet at forny
        pass
    else:
        if getattr(run, "session_id", "") and _ovs.is_active(run.session_id):
            _ovs.touch(run.session_id)
    return tokens


def _nulstil_kontekst(tokens: list[tuple[object, object]]) -> None:
    """Rul ContextVar-tokens tilbage i omvendt rækkefølge (sikker i async-gen)."""
    for reset_fn, tok in reversed(tokens):
        try:
            reset_fn(tok)
        except Exception:  # et token kan vaere ryddet af en anden context; reset maa ikke kaste i finally
            pass


def _oploes_tc(tc: dict, parse_args) -> tuple[str, dict]:
    """Opløs det egentlige værktøjsnavn og indre argumenter, inkl. `call_loaded_tool`."""
    from core.services import execution_budget as _eb

    raa_navn = str((tc.get("function") or {}).get("name") or tc.get("name") or "")
    raa_args = parse_args(tc)
    navn, args = _eb._oploes_vaerktoej(raa_navn, raa_args)
    return navn, (args if isinstance(args, dict) else {})


def _logisk_operation(tc: dict, *, run=None, tool_scope: str = "") -> str:
    """Identiteten på det ARBEJDE et kald udfører — bundet til owner/workspace,
    target/world og mandat/intent, overlever `round_key` (Trin 3).
    """
    op_key, _scope, _eff, _navn, _idem = _operations_kontekst(tc, run=run, tool_scope=tool_scope)
    return op_key


def _operations_kontekst(
    tc: dict, *, run=None, tool_scope: str = "",
) -> tuple[str, dict[str, str], str, str, str]:
    """Udled `(operation_key, scope_dict, effect_class, tool_name, idempotency_key)`.

    `idempotency_key` læses fra værktøjsargumenterne — det er den ENESTE
    autoritative kilde: nøglen skal være den tjenesten selv ser, ikke en vi
    opfinder i ledgeren. Uden den her ville `reserver`'s idem-gren aldrig se
    en nøgle fra produktionen (målt 8/12-2026: grenen var død kode i drift).

    Pakker `call_loaded_tool` ud først og genbruger
    `execution_budget.byg_operationsnoegle` + `execution_budget.effektklasse`.
    Indeholder aldrig `round_key` eller `call_id`.
    """
    import json as _json
    from core.services import execution_budget as _eb

    _fn_tc = tc.get("function") or {}
    raa_navn = str(_fn_tc.get("name") or tc.get("name") or "")
    raa_args = _fn_tc.get("arguments") if "arguments" in _fn_tc else tc.get("arguments")
    if isinstance(raa_args, str):
        try:
            raa_args = _json.loads(raa_args) if raa_args.strip() else {}
        except (TypeError, ValueError):
            pass
    navn, args = _eb._oploes_vaerktoej(raa_navn, raa_args)

    owner = str(getattr(run, "user_id", "") or "") if run is not None else ""
    try:
        from core.identity.workspace_context import (
            current_user_id as _ctx_uid,
            current_workspace_name as _ctx_ws,
        )
        if not owner:
            owner = str(_ctx_uid() or "")
        workspace = str(_ctx_ws() or "")
    except Exception:
        workspace = ""

    target = ""
    session_id = ""
    mandate = ""
    if run is not None:
        _loc = bool(getattr(run, "local_tool_exec", False))
        _orig = str(getattr(run, "origin", "") or "").strip()
        target = f"{'local' if _loc else 'server'}:{_orig}"
        session_id = str(getattr(run, "session_id", "") or "")
        mandate = str(
            getattr(run, "mandate_id", "")
            or getattr(run, "intent_id", "")
            or getattr(run, "run_id", "")
            or ""
        )

    op_key, scope = _eb.byg_operationsnoegle(
        navn,
        args,
        owner=owner,
        workspace=workspace,
        target=target,
        session_id=session_id,
        mandate=mandate,
        tool_scope=str(tool_scope or ""),
    )
    eff = _eb.effektklasse(navn, args if isinstance(args, dict) else None)
    # Nøglen kommer fra det kald tjenesten faktisk modtager. En tom værdi er
    # svaret «ingen nøgle» — ikke en anledning til at digte en.
    idem = ""
    if isinstance(args, dict):
        idem = str(args.get("idempotency_key") or "").strip()
    return op_key, scope, eff, str(navn or ""), idem


_FASE_ORDEN: dict[str, int] = {
    "bestilt": 0,
    "admitted": 1,
    "reserveret": 2,
    "dispatchet": 3,
    "afregnet": 4,
    "disposition": 5,
}


def _noter_disposition(plan: dict, call_id: str, status: str, reason: str = "") -> None:
    """Én disposition pr. bestilt kald — den FØRSTE skrivning vinder.

    Runden ejer planen (8/12-2026). En bølge må SUPPLERE den, aldrig
    overskrive et udfald der allerede er afgjort: ellers kunne et kald der blev
    dispatchet i bølge 1 blive skrevet til «deferred» af en senere bølge der
    ikke kunne se det, og runden ville svare om sit eget arbejde at det ikke
    skete.
    """
    cid = str(call_id or "")
    if not cid or cid in plan["disposition"]:
        return
    plan["disposition"][cid] = {"status": str(status or ""), "reason": str(reason or "")}
    faser = plan.get("faser")
    if isinstance(faser, dict):
        faser[cid] = "disposition"


class _RoundExecPlan:
    """Rundeejet execution-plan med fremadgående faser og præcis én disposition pr. kald.

    Bygger direkte videre på `_exec_plan`-dicten så `out["exec_plan"]` bevarer
    sin kontrakt (`run_id`, `round_key`, `bestilt`, `navne`, `disposition`),
    suppleret med fremadgående faser (`faser`) og ét resultat pr. `call_id`.
    """

    def __init__(self, *, run_id: str, round_key: str,
                 existing: dict | None = None) -> None:
        if existing is not None:
            self.data = existing
            self.data.setdefault("run_id", str(run_id))
            self.data.setdefault("round_key", str(round_key))
            self.data.setdefault("bestilt", [])
            self.data.setdefault("navne", {})
            self.data.setdefault("faser", {})
            self.data.setdefault("disposition", {})
        else:
            self.data = {
                "run_id": str(run_id),
                "round_key": str(round_key),
                "bestilt": [],
                "navne": {},
                "faser": {},
                "disposition": {},
            }
        self._calls: dict[str, dict] = {}
        self._op_keys: dict[str, str] = {}
        self._results: dict[str, dict] = {}
        self._dispatched: set[str] = set()
        self._deferred_announced: set[str] = set()

    def bind_operation(self, call_id: str, op_key: str) -> None:
        cid = str(call_id or "")
        if cid and op_key:
            self._op_keys[cid] = str(op_key)

    def registrer(self, tc: dict, idx: int) -> tuple[str, bool]:
        """Tildel stabil identitet og registrér kaldet én gang ved rundens fødsel.

        Returnerer `(call_id, ny)` hvor `ny` er False hvis samme `call_id`
        optræder mere end én gang i samme batch (dublet-id overskriver ikke).
        """
        if not str(tc.get("id") or "").strip():
            tc["id"] = f"{self.data['round_key']}:call:{idx}"
        cid = str(tc.get("id") or "")
        if cid in self._calls:
            return cid, False
        self._calls[cid] = tc
        if cid not in self.data["bestilt"]:
            self.data["bestilt"].append(cid)
            self.data["navne"][cid] = str(
                (tc.get("function") or {}).get("name") or tc.get("name") or ""
            )
            self.data["faser"][cid] = "bestilt"
        return cid, True

    def fremryk(self, call_id: str, fase: str) -> None:
        """Fremryk fase — kun fremad, aldrig baglæns."""
        cid = str(call_id or "")
        if not cid or fase not in _FASE_ORDEN:
            return
        nu = self.data["faser"].get(cid, "bestilt")
        if _FASE_ORDEN[fase] > _FASE_ORDEN.get(nu, -1):
            self.data["faser"][cid] = fase
        if fase == "dispatchet":
            self._dispatched.add(cid)

    def er_dispatchet(self, call_id: str) -> bool:
        cid = str(call_id or "")
        return cid in self._dispatched

    def har_disposition(self, call_id: str) -> bool:
        return str(call_id or "") in self.data["disposition"]

    def saet_disposition(self, call_id: str, status: str, reason: str = "",
                         *, result: dict | None = None) -> bool:
        """Skriv disposition én gang (første skrivning vinder) og gem resultat."""
        cid = str(call_id or "")
        if not cid:
            return False
        if result is not None and cid not in self._results:
            if not str(result.get("call_id") or ""):
                result = {**result, "call_id": cid}
            self._results[cid] = result
        if cid in self.data["disposition"]:
            return False
        _noter_disposition(self.data, cid, status, reason)
        return True

    def _syntetisk_resultat(self, cid: str, status: str, reason: str,
                            parse_args) -> dict:
        tc = self._calls.get(cid) or {}
        navn = str(self.data["navne"].get(cid) or "")
        args = parse_args(tc) if tc else {}

        def _pak(st: str, besked: str, inner: dict) -> dict:
            return {
                "tool_name": navn, "arguments": args,
                "result": {"status": st, **inner, "error": besked},
                "result_text": besked, "result_text_full": besked,
                "status": st, "call_id": cid,
            }

        if status == "blocked" and reason == "budget_unavailable":
            return _pak(
                "blocked",
                "[ikke koert — budget utilgaengeligt] Execution-budgettet kunne "
                "ikke aabnes. Kaldet blev IKKE dispatchet og har ingen sideeffekt. "
                "Proev igen naar ledgeren er tilgaengelig.",
                {"block_reason": "budget_unavailable"},
            )
        if status == "blocked" and reason == "dispatch_record_failed":
            return _pak(
                "blocked",
                "[ikke koert — dispatch kunne ikke bogfoeres] Kaldet blev IKKE "
                "dispatchet og har ingen sideeffekt. Proev igen naar ledgeren "
                "kan registrere dispatch.",
                {"block_reason": "dispatch_record_failed", "not_dispatched": True},
            )
        if status == "partial":
            return _pak(
                "partial",
                "[delvist udfald] Kaldet fejlede efter dispatch med observeret "
                "delvis virkning — undersøg tilstanden før genudførelse.",
                {"outcome_state": "partial", "partial_effect": True,
                 "defer_reason": reason or "partial"},
            )
        if status == "cancelled" and not self.er_dispatchet(cid):
            return _pak(
                "cancelled",
                "[stoppet] Kørslen blev afbrudt før kaldet blev dispatchet. "
                "Det har ingen sideeffekt.",
                {"defer_reason": reason or "stopped"},
            )
        if reason == "unknown_outcome_unresolved":
            return _pak(
                status,
                "[ukendt udfald — afventer afklaring] Et tidligere forsøg på denne "
                "operation har ukendt udfald og kan allerede være udført. Undersøg "
                "tilstanden og afklar udfaldet før genudførelse.",
                {"outcome_unknown": True, "defer_reason": reason},
            )
        if status == "unknown_outcome" or self.er_dispatchet(cid):
            return _pak(
                "unknown_outcome",
                "[ukendt udfald] Kaldet blev dispatchet, men returnerede intet "
                "gyldigt resultat. Det kan være udført — undersøg tilstanden før "
                "du gentager en mutation.",
                {"outcome_unknown": True, "defer_reason": reason or "no_result"},
            )
        if reason == "budget_exhausted":
            besked = (
                "[udsat — budget] Kaldet blev bestilt, men rundens autoriserede "
                "execution-budget er brugt. Det blev IKKE dispatchet og har ingen "
                "sideeffekt. Bed om det igen i en ny runde."
            )
        else:
            besked = (
                f"[ikke dispatchet — {reason or 'ingen plads'}] Kaldet blev "
                "bestilt, men nåede ikke at blive dispatchet i denne runde. "
                "Det har ingen sideeffekt."
            )
        return _pak(status, besked, {"defer_reason": reason})

    def luk(self, parse_args) -> tuple[dict, list[dict]]:
        """Luk planen: verificér at hvert bestilt ID har præcis én disposition og ét resultat.

        Sikrer desuden at `duplicate_suppressed` aldrig skjuler et andet kalds
        ukendte udfald på samme logiske operation.
        """
        for cid in self.data["bestilt"]:
            if cid not in self.data["disposition"]:
                if self.er_dispatchet(cid):
                    self.saet_disposition(cid, "unknown_outcome", "no_result")
                else:
                    self.saet_disposition(cid, "deferred", "not_dispatched")
            if cid not in self._results:
                disp = self.data["disposition"][cid]
                self._results[cid] = self._syntetisk_resultat(
                    cid, str(disp.get("status") or "deferred"),
                    str(disp.get("reason") or ""), parse_args,
                )
        # `duplicate_suppressed` må aldrig skjule et andet kalds ukendte/delvise udfald.
        ukendte_ops = {
            self._op_keys[c]
            for c, d in self.data["disposition"].items()
            if c in self._op_keys
            and str(d.get("status") or "") in ("unknown_outcome", "partial")
        }
        if ukendte_ops:
            for cid in self.data["bestilt"]:
                disp = self.data["disposition"].get(cid) or {}
                if (str(disp.get("status") or "") == "duplicate_suppressed"
                        and self._op_keys.get(cid) in ukendte_ops):
                    self.data["disposition"][cid] = {
                        "status": "duplicate_suppressed",
                        "reason": "primary_unknown_outcome",
                    }
                    res = dict(self._results.get(cid) or {})
                    besked = (
                        "[ukendt udfald på primærkald] Dublet af en operation med "
                        "ukendt udfald — det tidligere forsøg kan allerede være "
                        "udført. Undersøg tilstanden før genudførelse."
                    )
                    inner = dict(res.get("result") or {}) if isinstance(res.get("result"), dict) else {}
                    inner["primary_outcome_unknown"] = True
                    inner["message"] = besked
                    res["result"] = inner
                    res["result_text"] = besked
                    res["result_text_full"] = besked
                    res["call_id"] = cid
                    self._results[cid] = res
        mangler = [c for c in self.data["bestilt"] if c not in self.data["disposition"]]
        if mangler:
            logger.warning(
                "exec-plan: %d bestilte kald uden disposition: %s",
                len(mangler), mangler[:5],
            )
        return self.data, [self._results[cid] for cid in self.data["bestilt"]]


async def run_tool_batch(
    tool_calls: list[dict],
    *,
    run,
    loop,
    tool_scope: str,
    step_counter: int,
    heartbeat_interval_s: float,
    heartbeat_phase: str,
    out: dict,
    heartbeat_extra: dict | None = None,
    exec_start: float | None = None,
    er_afbrudt=None,
    _dybde: int = 0,
    round_key: str | None = None,
    _exec_plan: dict | None = None,
) -> AsyncIterator[str]:
    """Announce → execute → heartbeat pump for one tool batch.

    Yields the SSE strings (working_step, tool_call [Path B only], heartbeat). On
    completion fills ``out`` with ``{"results": [...], "step_counter": int}``.

    ``er_afbrudt`` er et kald der siger om brugeren har trykket stop. Uden det
    kunne et stop foerst opdages NAAR hele batchen var faerdig: maalt 12/9-2026
    svarede serveren 200 OK paa Bjoerns to tryk 22:51:28 og :30, og runnet
    stoppede foerst 22:52:27 — 59 sekunder senere, fordi loekken hernede kun
    ventede paa vaerktoejerne. Traaden kan ikke draebes (run_in_executor), men
    vi kan holde op med at VENTE paa den; saa svarer stop-knappen inden for et
    sekund i stedet for inden for en vaerktoejskoersel.
    """
    from core.services.visible_runs import (
        _sse, _parse_tc_args, _tool_label, touch_active_visible_run,
    )
    from core.services.simple_tool_executor import (
        _execute_simple_tool_calls, _execute_local_tool_calls,
    )

    _local = bool(getattr(run, "local_tool_exec", False))
    from core.runtime.settings import load_settings
    from core.services.tool_execution_trace import (
        BoundedOutputBuffer, cancel_call, start_call, surface_result,
    )
    from core.services.terminal_sanitize import TerminalStreamSanitizer
    from core.services import execution_budget as _eb

    _live_output = bool(load_settings().live_tool_output_enabled) and not _local
    _output_buffer = BoundedOutputBuffer() if _live_output else None
    _sanitizers: dict[tuple[str, str], TerminalStreamSanitizer] = {}

    def _drain_output() -> list[dict]:
        if _output_buffer is None:
            return []
        grouped: list[dict] = []
        for delta in _output_buffer.drain():
            key = (delta.tool_use_id, delta.stream)
            sanitizer = _sanitizers.setdefault(key, TerminalStreamSanitizer())
            chunk = sanitizer.feed(delta.chunk)
            item = grouped[-1] if grouped and (
                grouped[-1]["tool_use_id"], grouped[-1]["stream"]
            ) == key else None
            if item is None:
                item = {
                    "run_id": run.run_id,
                    "tool_use_id": delta.tool_use_id,
                    "stream": delta.stream,
                    "seq": delta.seq,
                    "chunk": "",
                    "truncated": False,
                }
                grouped.append(item)
            item["seq"] = int(delta.seq)
            item["chunk"] += chunk
            item["truncated"] = bool(item["truncated"] or delta.truncated)
        return [payload for payload in grouped
                if payload["chunk"] or payload["truncated"]]

    # ── Stabil kald-identitet og rundens execution-plan (Trin 1) ──────────
    # Én rundeejet plan registrerer samtlige bestilte kald ved rundens fødsel.
    # Gentagne call_id'er i samme input-batch deduplikeres her, så det udførte
    # udfald aldrig kan overskrives af et sekundært opslag på samme id.
    _rk = str(
        round_key
        or (_exec_plan or {}).get("round_key")
        or f"{run.run_id}:round:0"
    )
    _round_plan = _RoundExecPlan(
        run_id=str(run.run_id), round_key=_rk, existing=_exec_plan,
    )
    _unike_kald: list[dict] = []
    for _i_id, _tc_id in enumerate(tool_calls):
        _cid_reg, _ny = _round_plan.registrer(_tc_id, _i_id)
        if _ny:
            _unike_kald.append(_tc_id)

    _tool_exc: BaseException | None = None
    _final_results: list[dict] = []
    _all_trace_ids: list[str] = []
    _ctx_tokens: list[tuple[object, object]] = []
    _budget_aabent = False

    try:
        # ── Trin 1: Etablér identitet, scope, execution-world og ContextVar FØRST ──
        _ctx_tokens = _etabler_kontekst(run, tool_scope, local=_local)

        # PTC-subkald skal forbruge af DENNE rundes budget, ikke åbne sit eget.
        # Uden bindingen kunne et program få et frisk budget ved at kalde
        # `run_code` — netop den omgåelse reservationsmodellen hindrer.
        try:
            from core.services.run_autonomy_context import (
                reset_round_key as _reset_rk,
                set_round_key as _set_rk,
            )
            _ctx_tokens.append((_reset_rk, _set_rk(_rk)))
        except Exception:
            # Uden round_key-konteksten falder run_code tilbage til en
            # dedikeret PTC-runde (fail-closed i noter_dispatch), ikke til
            # en omgåelse af budgettet.
            pass

        # ── Trin 2: Opløs det egentlige værktøj (inkl. `call_loaded_tool`) og bind op-nøgle ──
        for _tc_op in _unike_kald:
            _cid_op = str(_tc_op.get("id") or "")
            if _cid_op:
                try:
                    _op_init, _sc_init, _ef_init, _n_init, _idem_init = _operations_kontekst(
                        _tc_op, run=run, tool_scope=tool_scope,
                    )
                    _round_plan.bind_operation(_cid_op, _op_init)
                except Exception:
                    logger.debug("kunne ikke binde operationsnoegle for %s", _cid_op, exc_info=True)

        # ── Trin 3a: Mandat, Plan mode og PreToolUse-hook (på opløst værktøj) ──
        _blokeret: dict[str, str] = {}
        from core.services.plan_mode import tool_allowed as _plan_tool_allowed

        for _tc0 in _unike_kald:
            _cid0 = str(_tc0.get("id") or "")
            _n0, _a0 = _oploes_tc(_tc0, _parse_tc_args)
            if not _plan_tool_allowed(
                _n0, _a0, session_id=getattr(run, "session_id", "") or ""
            ):
                _blokeret[_cid0] = (
                    "Plan mode er read-only. Forlad Plan mode før dette "
                    f"værktøj kan udføres: {_n0}."
                )
        try:
            from core.services import lifecycle_hooks as _lh
            if "PreToolUse" in _lh.WIRED_EVENTS and _lh.hooks_for("PreToolUse"):
                for _tc0 in _unike_kald:
                    _cid0 = str(_tc0.get("id") or "")
                    _n0, _a0 = _oploes_tc(_tc0, _parse_tc_args)
                    _dom = await _lh.fire_async(
                        "PreToolUse",
                        {"tool": _n0, "command": str(_a0.get("command") or ""),
                         "arguments": _a0, "session_id": getattr(run, "session_id", "") or ""},
                        user_id=str(getattr(run, "user_id", "") or ""))
                    if _dom.get("action") == "block":
                        _blokeret[_cid0] = str(_dom.get("message") or "blokeret af hook")
        except Exception as _pre_exc:
            logger.warning("PreToolUse-hook fejlede: %r", _pre_exc)

        for _tc_b in _unike_kald:
            _cid_b = str(_tc_b.get("id") or "")
            if _cid_b not in _blokeret:
                continue
            _bn, _ba = _oploes_tc(_tc_b, _parse_tc_args)
            _besked_b = _blokeret[_cid_b]
            _round_plan.saet_disposition(
                _cid_b, "blocked", "hook_blocked",
                result={
                    "tool_name": _bn,
                    "arguments": _ba,
                    "result": {"status": "blocked", "error": _besked_b},
                    "result_text": f"[blokeret af hook] {_besked_b}",
                    "result_text_full": f"[blokeret af hook] {_besked_b}",
                    "status": "blocked",
                    "call_id": _cid_b,
                },
            )
            if _bn:
                step_counter += 1
                yield _sse("working_step", {
                    "type": "working_step", "run_id": run.run_id, "action": _bn,
                    "detail": "stoppet af hook", "step": step_counter,
                    "status": "blocked",
                })

        _tilstede = _bruger_til_stede(run)
        _force_exec = (run.autonomous and not _tilstede) or bool(
            getattr(run, "trust_all", False))

        _koen: list[dict] = [
            tc for tc in _unike_kald if str(tc.get("id") or "") not in _blokeret
        ]

        # ── Rundens budget-ledger: åbnes ÉN gang pr. arbejdsrunde ─────────
        _budget_fejl: str = ""
        if _koen:
            _aabn_kw: dict = {"bestilt": len(_koen)}
            _prid = str(getattr(run, "parent_run_id", "") or "").strip()
            _sbid = str(getattr(run, "shared_budget_id", "") or "").strip()
            if _prid:
                _aabn_kw["parent_run_id"] = _prid
            if _sbid:
                _aabn_kw["shared_budget_id"] = _sbid
            # Kun autonome kørsler må arve det autonome adaptiv-loft fra
            # `run_autonomy_context` — ikke-autonome runs må aldrig påvirkes.
            if bool(getattr(run, "autonomous", False)):
                _adaptiv_kald, _ = _eb.autonom_justering()
                if _adaptiv_kald is not None and _adaptiv_kald > 0:
                    _aabn_kw["adaptiv"] = _adaptiv_kald
            try:
                try:
                    _eb.aabn_runde(run.run_id, _rk, **_aabn_kw)
                except _eb.RundeFindes:
                    if _eb.haarde_graenser().utilgaengelig:
                        raise RuntimeError("ejerens budget-graenser kunne ikke laeses")
                    _eb.genaabn_runde(run.run_id, _rk)
                _budget_aabent = True
            except Exception as _bexc:
                _budget_fejl = f"{type(_bexc).__name__}: {_bexc}"[:200]
                logger.warning(
                    "budget-ledger kunne ikke aabnes — execution stoppes (fail-closed): %s",
                    _budget_fejl,
                )

        if _budget_fejl:
            for _tc_f in _koen:
                _round_plan.saet_disposition(
                    str(_tc_f.get("id") or ""), "blocked", "budget_unavailable",
                )
            _koen = []

        # ── Bølgeløkke (erstatter rekursion) ──────────────────────────────
        _boelge_nr = 0
        _iter_nr = 0
        _max_iter = max(_MAX_BOELGER * 4, len(_unike_kald) + 4)
        while _koen and _boelge_nr < _MAX_BOELGER and _iter_nr < _max_iter and _tool_exc is None:
            _iter_nr += 1

            # Stop ved bølgegrænsen / før første dispatch annullerer HELE køen.
            if er_afbrudt is not None and er_afbrudt():
                out["afbrudt"] = True
                for _tc_c in _koen:
                    _round_plan.saet_disposition(
                        str(_tc_c.get("id") or ""), "cancelled", "stopped",
                    )
                _koen = []
                break

            _wave_exec: list[dict] = []
            _wave_rest: list[dict] = []
            _wave_budget_fejl = ""
            _wave_budget_udtoemt = False

            try:
                from core.services.simple_tool_executor import admit_round as _admit_round
                try:
                    from core.services.execution_budget import haarde_graenser as _hg
                    _g = _hg()
                    if _g.utilgaengelig:
                        raise RuntimeError("ejerens budget-graenser kunne ikke laeses")
                    from core.services.execution_budget import DEFAULT_MAX_CONCURRENT as _DMC
                    _CAP = int(_g.max_concurrent) or _DMC
                except Exception as _ge:
                    logger.warning(
                        "kunne ikke laese ejerens budget-graenser — execution stoppes "
                        "(fail-closed): %s", _ge)
                    _wave_budget_fejl = f"graenser utilgaengelige: {type(_ge).__name__}"
                    _CAP = 0

                if _budget_aabent and not _wave_budget_fejl:
                    try:
                        _plads = _eb.resterende(run.run_id, _rk)
                        if _plads >= 0:
                            _CAP = min(_CAP, _plads)
                            _wave_budget_udtoemt = _plads == 0
                    except Exception:
                        logger.warning(
                            "kunne ikke laese resterende budget — bruger boelgestoerrelsen",
                            exc_info=True,
                        )

                if _wave_budget_fejl:
                    for _tc_f in _koen:
                        _round_plan.saet_disposition(
                            str(_tc_f.get("id") or ""), "blocked", "budget_unavailable",
                        )
                    _koen = []
                    break

                if _wave_budget_udtoemt:
                    for _tc_u in _koen:
                        _round_plan.saet_disposition(
                            str(_tc_u.get("id") or ""), "deferred", "budget_exhausted",
                        )
                    _koen = []
                    break

                _wave_exec, _wave_rest = _admit_round(
                    _koen,
                    cap=_CAP,
                    run_id=run.run_id,
                    vej="lokal" if _local else "server",
                )
                for _tc_ad in _wave_exec:
                    _round_plan.fremryk(str(_tc_ad.get("id") or ""), "admitted")
            except Exception:
                logger.warning("admission fejlede — intet dispatches")
                for _tc_f in _koen:
                    _round_plan.saet_disposition(
                        str(_tc_f.get("id") or ""), "blocked", "budget_unavailable",
                    )
                _koen = []
                break

            # Opdatér køen til de resterende kald (overskydende efter denne bølge).
            _koen = list(_wave_rest)

            # Emitér `deferred` working_step for overskydende kald i bølge 1
            # (bevarer synlighed af køede kald på wire'en).
            for _tc_d in _wave_rest:
                _cid_d = str(_tc_d.get("id") or "")
                _dn = str((_tc_d.get("function") or {}).get("name") or _tc_d.get("name") or "")
                if _dn and _cid_d not in _round_plan._deferred_announced:
                    _round_plan._deferred_announced.add(_cid_d)
                    step_counter += 1
                    yield _sse("working_step", {
                        "type": "working_step",
                        "run_id": run.run_id,
                        "action": _dn,
                        "detail": _tool_label(_dn, _parse_tc_args(_tc_d)),
                        "step": step_counter,
                        "status": "deferred",
                        "er_vaerktoej": True,
                    })

            # Stop-tjek før prepare/annoncering for denne bølge.
            if er_afbrudt is not None and er_afbrudt():
                out["afbrudt"] = True
                for _tc_c in _wave_exec + _koen:
                    _round_plan.saet_disposition(
                        str(_tc_c.get("id") or ""), "cancelled", "stopped",
                    )
                _koen = []
                break

            # ── Trin 3b: Prepare (mandat, gates, dedup, cache) FØR reservation ──
            _prepared = None
            _plan_by_id: dict[int, tuple[str, object]] = {}
            _prepare_fejlet = False
            try:
                from core.services.simple_tool_executor import prepare_round as _prepare_round
                _plan, _prep_controller = _prepare_round(
                    _wave_exec,
                    force=_force_exec,
                    run_id=run.run_id,
                    session_id=run.session_id,
                    user_message=run.user_message,
                    user_present=_tilstede,
                )
                _prepared = (_plan, _prep_controller)
                _plan_by_id = {id(tc): (k, p) for tc, (k, p, _cid) in zip(_wave_exec, _plan)}
            except Exception:
                logger.warning("prepare før reservation fejlede — intet reserveres eller annonceres",
                               exc_info=True)
                _prepared = None
                _plan_by_id = {}
                _prepare_fejlet = True
                for _tc_pf in _wave_exec:
                    _cid_pf = str(_tc_pf.get("id") or "")
                    _pn_pf = str((_tc_pf.get("function") or {}).get("name") or _tc_pf.get("name") or "")
                    _round_plan.saet_disposition(
                        _cid_pf, "blocked", "prepare_failed",
                    )
                    if _pn_pf:
                        step_counter += 1
                        yield _sse("working_step", {
                            "type": "working_step",
                            "run_id": run.run_id,
                            "action": _pn_pf,
                            "detail": "afgjort før dispatch · kunne ikke afgøres",
                            "step": step_counter,
                            "status": "settled",
                        })
                _wave_exec = []

            if _prepare_fejlet:
                for _tc_pf2 in _koen:
                    _round_plan.saet_disposition(
                        str(_tc_pf2.get("id") or ""), "deferred", "prepare_failed",
                    )
                _koen = []
                try:
                    _exec_fn_empty = _execute_local_tool_calls if _local else _execute_simple_tool_calls
                    await loop.run_in_executor(
                        None,
                        lambda: _exec_fn_empty(
                            [],
                            force=_force_exec,
                            run_id=run.run_id,
                            session_id=run.session_id,
                            user_message=run.user_message,
                            user_present=_tilstede,
                        ),
                    )
                except Exception:
                    pass
                break

            # Afregn short-circuit-kald (gate-afviste, dubletter, cachede) FØR reservation.
            # De må ALDRIG reservere budget eller øge `reserved`/`forsog` i ledgeren.
            _wave_autoriseret: list[dict] = []
            for _tc in _wave_exec:
                _tc_name = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
                _pk, _pp = _plan_by_id.get(id(_tc), ("run", None))
                if _pk != "run":
                    _cid_p = str(_tc.get("id") or "")
                    _gate = ""
                    _st_p = "gate_blocked"
                    if isinstance(_pp, dict):
                        _st_p = str(_pp.get("status") or "gate_blocked")
                        _r = _pp.get("result")
                        if isinstance(_r, dict):
                            _gate = str(_r.get("gate_type") or _r.get("status") or "")
                        _pp_out = {**_pp, "call_id": _cid_p} if _cid_p else dict(_pp)
                        _round_plan.saet_disposition(
                            _cid_p, _st_p, _gate or _st_p, result=_pp_out,
                        )
                    else:
                        _round_plan.saet_disposition(_cid_p, "blocked", "prepare_short_circuit")
                    if _tc_name:
                        step_counter += 1
                        yield _sse("working_step", {
                            "type": "working_step",
                            "run_id": run.run_id,
                            "action": _tc_name,
                            "detail": f"afgjort før dispatch{(' · ' + _gate) if _gate else ''}",
                            "step": step_counter,
                            "status": "settled",
                        })
                    continue
                _wave_autoriseret.append(_tc)

            if not _wave_autoriseret:
                continue

            # ── Trin 4: Reservér budget KUN for autoriserede kald der skal udføres ──
            _wave_reserveret: list[dict] = _wave_autoriseret
            if _budget_aabent:
                try:
                    _beholdt: list[dict] = []
                    for _tc_r in _wave_autoriseret:
                        _cid_r = str(_tc_r.get("id") or "")
                        _op_r, _scope_r, _eff_r, _navn_r, _idem_r = _operations_kontekst(
                            _tc_r, run=run, tool_scope=tool_scope,
                        )
                        _round_plan.bind_operation(_cid_r, _op_r)
                        if _cid_r and _eb.reserver(
                            run.run_id, _rk, _cid_r,
                            operation_key=_op_r,
                            effect_class=_eff_r,
                            operation_scope=_scope_r,
                            # Navnet afgoer om en identisk idempotensnoegle er
                            # bevis eller blot en streng (8/12-2026), og noeglen
                            # selv kommer fra det kald tjenesten modtager.
                            tool_name=_navn_r,
                            idempotency_key=_idem_r,
                        ):
                            # Samme autoritative binding som netop blev
                            # reserveret skal nå den eksisterende
                            # `tool.completed`-payload. Prepared-tokenet er den
                            # faktiske server-gateway-input; originalens
                            # modelargumenter røres ikke.
                            _pk_r, _pp_r = _plan_by_id.get(id(_tc_r), ("run", None))
                            if _pk_r == "run" and isinstance(_pp_r, dict):
                                from core.services.execution_receipt_context import (
                                    stamp_receipt_context as _stamp_receipt_context,
                                )
                                _pp_r["arguments"] = _stamp_receipt_context(
                                    _pp_r.get("arguments")
                                    if isinstance(_pp_r.get("arguments"), dict) else {},
                                    call_id=_cid_r,
                                    operation_key=_op_r,
                                    owner=_scope_r.get("owner", ""),
                                    workspace=_scope_r.get("workspace", ""),
                                    execution_target=_scope_r.get("target", ""),
                                    mandate=_scope_r.get("mandate", ""),
                                    run_id=run.run_id,
                                    round_key=_rk,
                                )
                            _round_plan.fremryk(_cid_r, "reserveret")
                            _beholdt.append(_tc_r)
                        else:
                            _op_st: dict = {}
                            try:
                                _op_st = _eb.operation_tilstand(
                                    run.run_id, call_id=_cid_r, operation_key=_op_r,
                                )
                            except Exception:
                                _op_st = {}
                            if _op_st.get("uafklaret_ukendt"):
                                _st_u = (
                                    "unknown_outcome"
                                    if _op_st.get("samme_call_id_brugt")
                                    else "blocked"
                                )
                                _round_plan.saet_disposition(
                                    _cid_r, _st_u, "unknown_outcome_unresolved",
                                )
                            else:
                                _round_plan.saet_disposition(
                                    _cid_r, "deferred", "budget_exhausted",
                                )
                    _wave_reserveret = _beholdt
                    try:
                        _eb.noter_admitted(run.run_id, _rk, len(_wave_reserveret))
                    except Exception:
                        logger.debug("kunne ikke bogfoere admitted", exc_info=True)
                except Exception:
                    logger.warning("reservation fejlede — intet dispatches (fail-closed)")
                    for _tc_f in _wave_autoriseret + _koen:
                        _round_plan.saet_disposition(
                            str(_tc_f.get("id") or ""), "blocked", "budget_unavailable",
                        )
                    _koen = []
                    break

            if not _wave_reserveret:
                if _budget_aabent:
                    try:
                        if _eb.resterende(run.run_id, _rk) == 0:
                            for _tc_u in _koen:
                                _round_plan.saet_disposition(
                                    str(_tc_u.get("id") or ""), "deferred", "budget_exhausted",
                                )
                            _koen = []
                            break
                    except Exception:
                        pass
                continue

            _boelge_nr += 1

            # ── Trin 5: Registrér dispatch sikkert (fail-closed) og annoncer ──
            _active_trace_ids: list[str] = []
            _wave_til_exec: list[dict] = []
            _stoppet_i_boelge = False
            for _w_idx, _tc in enumerate(_wave_reserveret):
                _tc_name = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
                # Stop tjekkes FØR HVER dispatch inde i bølgen (Trin 2).
                if er_afbrudt is not None and er_afbrudt():
                    out["afbrudt"] = True
                    _stoppet_i_boelge = True
                    for _tc_rest in _wave_reserveret[_w_idx:] + _koen:
                        _round_plan.saet_disposition(
                            str(_tc_rest.get("id") or ""), "cancelled", "stopped",
                        )
                    _koen = []
                    break
                if not _tc_name:
                    _wave_til_exec.append(_tc)
                    continue
                _tc_args = _parse_tc_args(_tc)
                _tool_id = str(_tc.get("id") or "")
                if not _tool_id:
                    _tool_id = f"rt-{run.run_id[-8:]}-{next(_RT_KALD_SEQ)}"
                    _tc["id"] = _tool_id
                if _local:
                    # Fail-closed: dispatch SKAL registreres FØR ekstern sideeffekt
                    # (broker-registrering / klient-tool_call) kan opstå.
                    if _budget_aabent:
                        try:
                            _disp_ok = bool(_eb.noter_dispatch(run.run_id, _rk, _tool_id))
                        except Exception as _dexc:
                            logger.warning(
                                "dispatch-bogfoering fejlede for %s — kaldet sendes IKKE "
                                "(fail-closed): %s",
                                _tool_id, _dexc,
                            )
                            _disp_ok = False
                        if not _disp_ok:
                            _round_plan.saet_disposition(
                                _tool_id, "blocked", "dispatch_record_failed",
                            )
                            continue
                    _round_plan.fremryk(_tool_id, "dispatchet")
                step_counter += 1
                if _tool_id:
                    start_call(
                        _tool_id,
                        tool=_tc_name,
                        run_id=run.run_id,
                        session_id=getattr(run, "session_id", "") or "",
                        title=str(
                            _tc_args.get("description")
                            or _tc_args.get("titel")
                            or _tool_label(_tc_name, _tc_args)
                        ),
                        command=str(
                            _tc_args.get("command")
                            or _tc_args.get("path")
                            or _tc_args.get("file_path")
                            or ""
                        ),
                    )
                    _active_trace_ids.append(_tool_id)
                    _all_trace_ids.append(_tool_id)
                yield _sse("working_step", {
                    "type": "working_step",
                    "run_id": run.run_id,
                    "action": _tc_name,
                    "detail": _tool_label(_tc_name, _tc_args),
                    "step": step_counter,
                    "status": "running",
                    "tool_id": str(_tc.get("id") or ""),
                    "arguments": _vis_argumenter(_tc_name, _tc_args),
                    "er_vaerktoej": True,
                })
                if _local:
                    _call_id = str(_tc.get("id") or "")
                    try:
                        from core.services import local_tool_broker
                        local_tool_broker.register(
                            _call_id,
                            session_id=getattr(run, "session_id", "") or "",
                            name=_tc_name,
                        )
                    except Exception:
                        pass
                    yield _sse("tool_call", {
                        "type": "tool_call",
                        "run_id": run.run_id,
                        "session_id": getattr(run, "session_id", "") or "",
                        "call_id": _call_id,
                        "name": _tc_name,
                        "arguments": _tc_args,
                    })
                _wave_til_exec.append(_tc)

            if not _wave_til_exec:
                if _stoppet_i_boelge:
                    break
                continue

            _wave_prepared = _prepared
            if _prepared is not None and len(_wave_til_exec) != len(_wave_exec):
                _til_ids = {id(tc) for tc in _wave_til_exec}
                _wave_prepared = (
                    [item for tc, item in zip(_wave_exec, _prepared[0]) if id(tc) in _til_ids],
                    _prepared[1],
                )
            _wave_exec = _wave_til_exec

            # Re-assert ContextVars før copy_context (yields mellem bølger kan krydse kontekst).
            _etabler_kontekst(run, tool_scope, local=_local)
            _ctx_for_exec = _ctxvars.copy_context()

            _exec_fn = _execute_local_tool_calls if _local else _execute_simple_tool_calls
            _server_dispatched: set[str] = set()

            def _on_server_dispatch(_cid_d: str) -> bool:
                if _budget_aabent:
                    try:
                        _ok_d = bool(_eb.noter_dispatch(run.run_id, _rk, _cid_d))
                    except Exception as _sdexc:
                        logger.warning(
                            "server dispatch-bogfoering fejlede for %s — kaldet udfoeres IKKE "
                            "(fail-closed): %s",
                            _cid_d, _sdexc,
                        )
                        return False
                    if not _ok_d:
                        logger.warning(
                            "server dispatch-bogfoering afvist for %s — kaldet udfoeres IKKE "
                            "(fail-closed)",
                            _cid_d,
                        )
                        return False
                _server_dispatched.add(_cid_d)
                _round_plan.fremryk(_cid_d, "dispatchet")
                return True

            async def _await_tools(
                _calls=_wave_exec, _prep=_wave_prepared, _ctx=_ctx_for_exec,
            ) -> list[dict]:
                _extra: dict = {}
                if _output_buffer is not None:
                    _extra["output_buffer"] = _output_buffer
                if _prep is not None:
                    _extra["prepared"] = _prep
                if not _local:
                    _extra["er_afbrudt"] = er_afbrudt
                    _extra["on_dispatch"] = _on_server_dispatch
                return await loop.run_in_executor(
                    None,
                    lambda: _ctx.run(
                        _exec_fn,
                        _calls,
                        force=_force_exec,
                        run_id=run.run_id,
                        session_id=run.session_id,
                        user_message=run.user_message,
                        user_present=_tilstede,
                        **_extra,
                    ),
                )

            _tool_task = asyncio.ensure_future(_await_tools())
            _start = exec_start if exec_start is not None else time.monotonic()
            _beats = 0
            _stoppet = False
            _wave_results: list[dict] = []
            _puls = 0.075 if _live_output else min(1.0, heartbeat_interval_s)
            _ventet = 0.0
            while not _tool_task.done():
                try:
                    await asyncio.wait_for(asyncio.shield(_tool_task), timeout=_puls)
                except asyncio.TimeoutError:
                    if er_afbrudt is not None and er_afbrudt():
                        out["afbrudt"] = True
                        for _tid in _active_trace_ids:
                            _tc_m = _round_plan._calls.get(_tid) or {}
                            if _budget_aabent:
                                try:
                                    _eb.noter_ukendt_udfald(run.run_id, _rk, _tid, grund="stopped")
                                except Exception:
                                    logger.debug("kunne ikke persistere ukendt udfald", exc_info=True)
                            _round_plan.saet_disposition(
                                _tid, "unknown_outcome", "stopped",
                                result={
                                    "tool_name": str(
                                        (_tc_m.get("function") or {}).get("name")
                                        or _tc_m.get("name") or ""),
                                    "call_id": _tid,
                                    "arguments": {},
                                    "result": {
                                        "status": "unknown_outcome",
                                        "outcome_unknown": True,
                                        "error": ("[ukendt udfald] Kaldet var dispatchet da "
                                                  "koerslen blev afbrudt. Det KAN vaere "
                                                  "udfoert. Gentag ikke en mutation — "
                                                  "undersoeg tilstanden foerst."),
                                    },
                                    "result_text": ("[ukendt udfald] dispatchet ved afbrydelse "
                                                    "— kan vaere udfoert"),
                                    "status": "unknown_outcome",
                                },
                            )
                            cancel_call(_tid)
                        for _tc_k in _koen:
                            _round_plan.saet_disposition(
                                str(_tc_k.get("id") or ""), "cancelled", "stopped",
                            )
                        _koen = []
                        _stoppet = True
                        break
                    for _payload in _drain_output():
                        yield _sse("tool_output_delta", _payload)
                    _ventet += _puls
                    if _ventet < heartbeat_interval_s:
                        continue
                    _ventet = 0.0
                    _beats += 1
                    try:
                        touch_active_visible_run(run.run_id)
                    except Exception:
                        pass
                    _hb: dict = {
                        "type": "heartbeat",
                        "run_id": run.run_id,
                        "phase": heartbeat_phase,
                    }
                    if heartbeat_extra:
                        _hb.update(heartbeat_extra)
                    _hb["elapsed_s"] = int(time.monotonic() - _start)
                    _hb["beat"] = _beats
                    yield _sse("heartbeat", _hb)
                except BaseException as _exc:  # noqa: BLE001 — rejses igen efter oprydning
                    _tool_exc = _exc
                    break
            for _payload in _drain_output():
                yield _sse("tool_output_delta", _payload)

            if _stoppet:
                break
            elif _tool_exc is None:
                try:
                    _wave_results = await _tool_task
                except BaseException as _exc:  # noqa: BLE001 — rejses igen nedenfor
                    _tool_exc = _exc

            if _tool_exc is not None:
                for _tc_e in _wave_exec:
                    _cid_e = str(_tc_e.get("id") or "")
                    if _round_plan.er_dispatchet(_cid_e):
                        if _budget_aabent:
                            try:
                                _eb.noter_ukendt_udfald(
                                    run.run_id, _rk, _cid_e,
                                    grund=f"exception:{type(_tool_exc).__name__}",
                                )
                            except Exception:
                                logger.debug("kunne ikke persistere ukendt udfald", exc_info=True)
                        _round_plan.saet_disposition(_cid_e, "unknown_outcome", "exception")
                    elif not _local and not _server_dispatched:
                        # Monkeypatchet stub kastede før on_dispatch: konservative ukendt udfald.
                        _round_plan.saet_disposition(_cid_e, "unknown_outcome", "exception")
                break

            # ── Trin 6: Afregning EFTER KALD-ID og dokumenteret udfald ──
            _uden_id = [r for r in _wave_results
                        if isinstance(r, dict) and not str(r.get("call_id") or "")]
            if _uden_id:
                logger.warning(
                    "exec: %d resultater uden call_id — de kan ikke afregnes",
                    len(_uden_id),
                )
            _res_efter_id: dict[str, dict] = {}
            for _r_s in _wave_results:
                if not isinstance(_r_s, dict):
                    continue
                _cid_r2 = str(_r_s.get("call_id") or "")
                if _cid_r2:
                    _res_efter_id[_cid_r2] = _r_s

            for _tc_s in _wave_exec:
                _cid_s = str(_tc_s.get("id") or "")
                if not _cid_s:
                    continue
                _res_s = _res_efter_id.get(_cid_s)
                if _res_s is None:
                    if _budget_aabent and _round_plan.er_dispatchet(_cid_s):
                        try:
                            _eb.noter_ukendt_udfald(run.run_id, _rk, _cid_s, grund="no_result")
                        except Exception:
                            logger.debug("kunne ikke persistere ukendt udfald", exc_info=True)
                    elif _budget_aabent and not _local and not _server_dispatched:
                        # Monkeypatchet stub der ikke kaldte on_dispatch: sørg for spor før ukendt udfald.
                        if _on_server_dispatch(_cid_s):
                            try:
                                _eb.noter_ukendt_udfald(run.run_id, _rk, _cid_s, grund="no_result")
                            except Exception:
                                logger.debug("kunne ikke persistere ukendt udfald", exc_info=True)
                    _round_plan.saet_disposition(_cid_s, "unknown_outcome", "no_result")
                    continue
                if _res_s.get("cancelled_before_dispatch"):
                    out["afbrudt"] = True
                    _stoppet_i_boelge = True
                    _round_plan.saet_disposition(_cid_s, "cancelled", "stopped", result=_res_s)
                    continue
                _st_s = str(_res_s.get("status") or "")
                _inner_s = _res_s.get("result") if isinstance(_res_s.get("result"), dict) else {}
                if _inner_s.get("not_dispatched") or _inner_s.get("block_reason") == "dispatch_record_failed":
                    _round_plan.saet_disposition(
                        _cid_s,
                        "blocked",
                        str(_inner_s.get("block_reason") or "dispatch_record_failed"),
                        result=_res_s,
                    )
                    continue
                _foer_dispatch_status = _st_s in (
                    "gate_blocked", "duplicate_suppressed",
                    "deferred", "cancelled", "not_executed",
                )
                if _foer_dispatch_status and not _round_plan.er_dispatchet(_cid_s):
                    _round_plan.saet_disposition(_cid_s, _st_s, _st_s, result=_res_s)
                    continue
                if not _local and _cid_s not in _server_dispatched:
                    _pk_s, _ = _plan_by_id.get(id(_tc_s), ("run", None))
                    if _pk_s == "run":
                        if not _on_server_dispatch(_cid_s):
                            _round_plan.saet_disposition(
                                _cid_s, "unknown_outcome", "dispatch_record_failed", result=_res_s,
                            )
                            continue
                # Bevar `partial` og `unknown_outcome` (inkl. klient-rapporterede
                # fejl/partial) som egne tilstande — afregn dem ALDRIG som rene fejl.
                _outcome_s = str(
                    _res_s.get("outcome_state")
                    or _inner_s.get("outcome_state")
                    or ""
                ).strip()
                _eff_uafklaret = ""
                if _outcome_s == "partial" or _st_s == "partial" or _inner_s.get("partial_effect"):
                    _eff_uafklaret = "partial"
                elif (
                    _outcome_s == "unknown_outcome"
                    or _st_s == "unknown_outcome"
                    or _inner_s.get("outcome_unknown")
                ):
                    _eff_uafklaret = "unknown_outcome"
                if _eff_uafklaret:
                    if _budget_aabent:
                        try:
                            _eb.noter_ukendt_udfald(
                                run.run_id, _rk, _cid_s,
                                grund=str(_inner_s.get("outcome_reason") or _eff_uafklaret),
                                tilstand=_eff_uafklaret,
                            )
                        except Exception:
                            logger.debug("kunne ikke persistere %s", _eff_uafklaret, exc_info=True)
                    _round_plan.saet_disposition(
                        _cid_s,
                        _eff_uafklaret,
                        str(_inner_s.get("outcome_kind") or _st_s or _eff_uafklaret),
                        result=_res_s,
                    )
                    continue
                if not _st_s and _res_s.get("result") == "ok":
                    _st_s = "ok"
                # Dokumenteret udfald efter dispatch (herunder `blocked` fra
                # `execute_tool` og `approval_needed`): afregnes med identitet
                # så ledger-rækker ikke efterlades permanent uafgjorte.
                if _budget_aabent and _round_plan.er_dispatchet(_cid_s):
                    _udfald_s = _eb.afregnings_udfald_for_status(_st_s)
                    try:
                        _eb.afregn(
                            run.run_id, _rk, call_id=_cid_s,
                            udfald=_udfald_s,
                        )
                        _round_plan.fremryk(_cid_s, "afregnet")
                    except Exception:
                        logger.warning("afregning af %s fejlede", _cid_s, exc_info=True)
                    if _udfald_s == "ok":
                        try:
                            _eb.anvend_verifier_reconciliation(
                                run.run_id,
                                _cid_s,
                                _round_plan._op_keys.get(_cid_s, ""),
                                _res_s,
                                verified_by=str(getattr(run, "user_id", "") or _cid_s),
                            )
                        except Exception:
                            logger.warning(
                                "verifier-reconciliation fra %s fejlede",
                                _cid_s,
                                exc_info=True,
                            )
                _round_plan.saet_disposition(
                    _cid_s,
                    _st_s or "unknown",
                    ("tool_blocked" if _st_s == "blocked" else ""),
                    result=_res_s,
                )

            # ── Reaktionen skal lande med det samme (10/12-2026) ─────────────
            # `react_to_message` skriver til DB, og Desk hentede den først ved
            # næste poll — op til 3 s, og før turen var slut. Bjørn: «Emojien
            # lander stadig først når turen er slut». Værktøjets eget resultat
            # bærer nu message_id og emoji, så vi kan sende den direkte.
            # Ukendte event-navne wrappes af v2-relayen som `system_event` med
            # kind = navnet, så dette kræver ingen ændring i relayen.
            for _res_k in _wave_results:
                if not isinstance(_res_k, dict):
                    continue
                if str(_res_k.get("tool_name") or "") != "react_to_message":
                    continue
                _inner_k = _res_k.get("result")
                if not isinstance(_inner_k, dict):
                    continue
                if str(_inner_k.get("status") or "") != "ok":
                    continue
                _mid_k = str(_inner_k.get("message_id") or "")
                if not _mid_k:
                    continue
                yield _sse("reaction", {
                    "type": "reaction",
                    "run_id": run.run_id,
                    "message_id": _mid_k,
                    "reaction": str(_inner_k.get("reaction") or ""),
                    "revision": int(_inner_k.get("revision") or 0),
                })
                for _tc_k2 in _koen:
                    _round_plan.saet_disposition(
                        str(_tc_k2.get("id") or ""), "cancelled", "stopped",
                    )
                _koen = []
                break

        # Eventuelt resterende kald i køen efter løkken.
        for _tc_rem in _koen:
            _rem_cid = str(_tc_rem.get("id") or "")
            if _tool_exc is not None:
                _round_plan.saet_disposition(_rem_cid, "deferred", "wave_exception")
            elif out.get("afbrudt"):
                _round_plan.saet_disposition(_rem_cid, "cancelled", "stopped")
            else:
                _round_plan.saet_disposition(_rem_cid, "deferred", "max_waves")

        # Luk planen før PostToolUse, så hooks ser de endelige resultater.
        _plan_dict, _final_results = _round_plan.luk(_parse_tc_args)

        # ── PostToolUse-hook ──────────────────────────────────────────────
        try:
            from core.services import lifecycle_hooks as _lh2
            if "PostToolUse" in _lh2.WIRED_EVENTS and _lh2.hooks_for("PostToolUse"):
                _hook_items = (
                    [{"tool_name": "", "status": "error",
                      "result_text": f"[udfoerelsen kastede] {_tool_exc!r}"[:2000]}]
                    if _tool_exc is not None
                    else _final_results
                )
                for _r in _hook_items:
                    if not isinstance(_r, dict):
                        continue
                    _d = await _lh2.fire_async(
                        "PostToolUse",
                        {"tool": str(_r.get("tool_name") or ""),
                         "status": str(_r.get("status") or ""),
                         "result_text": str(_r.get("result_text") or "")[:4000],
                         "session_id": getattr(run, "session_id", "") or ""},
                        user_id=str(getattr(run, "user_id", "") or ""))
                    if _d.get("action") == "inject" and _d.get("message"):
                        _r["result_text"] = (
                            f"{_r.get('result_text') or ''}\n\n[HOOK] {_d['message']}")
        except Exception as _post_exc:
            logger.warning("PostToolUse-hook fejlede: %r", _post_exc)

        if _tool_exc is not None:
            for _tool_id in _all_trace_ids:
                surface_result(
                    _tool_id,
                    status="error",
                    result_text=f"[udfoerelsen kastede] {_tool_exc!r}"[:2000],
                )
    finally:
        # ── Trin 7: Luk rundens plan med korrekt disposition for ALLE kald ──
        # Også på exception-, CancelledError- og GeneratorExit-veje.
        for _cid_fin in _round_plan.data["bestilt"]:
            if _round_plan.har_disposition(_cid_fin):
                continue
            if _round_plan.er_dispatchet(_cid_fin):
                if _budget_aabent:
                    try:
                        _eb.noter_ukendt_udfald(
                            run.run_id, _rk, _cid_fin, grund="interrupted",
                        )
                    except Exception:
                        logger.debug("kunne ikke persistere afbrudt udfald", exc_info=True)
                _round_plan.saet_disposition(_cid_fin, "unknown_outcome", "interrupted")
            elif out.get("afbrudt"):
                _round_plan.saet_disposition(_cid_fin, "cancelled", "stopped")
            elif _tool_exc is not None:
                _round_plan.saet_disposition(_cid_fin, "deferred", "wave_exception")
            else:
                _round_plan.saet_disposition(_cid_fin, "cancelled", "interrupted")
        _plan_dict, _final_results = _round_plan.luk(_parse_tc_args)
        out["exec_plan"] = _plan_dict
        _nulstil_kontekst(_ctx_tokens)

    if _tool_exc is not None:
        raise _tool_exc
    out["results"] = _final_results
    out["step_counter"] = step_counter
