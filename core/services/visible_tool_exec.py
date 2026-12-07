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


def _logisk_operation(tc: dict) -> str:
    """Identiteten på det ARBEJDE et kald udfører — ikke på kaldet selv.

    To kald med samme værktøj og samme argumenter er den samme operation, selv
    om de har forskellige ``id``. Forsøgs-grænsen hører her, så en gentagelse
    med et nyt id ikke åbner et frisk budget (8/12/2026).
    """
    import hashlib
    import json as _json

    navn = str((tc.get("function") or {}).get("name") or tc.get("name") or "")
    args = (tc.get("function") or {}).get("arguments")
    if isinstance(args, str):
        try:
            args = _json.loads(args)
        except (TypeError, ValueError):
            pass
    try:
        raa = _json.dumps(args, sort_keys=True, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        raa = str(args)
    return hashlib.sha256(f"{navn}\x00{raa}".encode("utf-8")).hexdigest()[:16]


def _noter_disposition(plan: dict, call_id: str, status: str, reason: str = "") -> None:
    """Én disposition pr. bestilt kald — den FØRSTE skrivning vinder.

    Runden ejer planen (8/12-2026). En bølge må SUPPPLERE den, aldrig
    overskrive et udfald der allerede er afgjort: ellers kunne et kald der blev
    dispatchet i bølge 1 blive skrevet til «deferred» af en senere bølge der
    ikke kunne se det, og runden ville svare om sit eget arbejde at det ikke
    skete.
    """
    cid = str(call_id or "")
    if not cid or cid in plan["disposition"]:
        return
    plan["disposition"][cid] = {"status": str(status or ""), "reason": str(reason or "")}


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

    Args:
        tool_calls: the round's native tool_calls (already possibly held/emptied by
            the caller's reasoning interceptor).
        run: the VisibleRun (reads run_id / session_id / autonomous / local_tool_exec).
        loop: the running event loop (executor is offloaded there).
        tool_scope: re-asserted into the ContextVars before copy_context.
        step_counter: current working-step counter; incremented per announced call.
        heartbeat_interval_s: 5.0 first-pass / 15.0 agentic — the silent-window beat.
        heartbeat_phase: "first_pass_tools" / "agentic_tools" — the heartbeat phase tag.
        out: mutable dict the helper fills with results + updated step_counter.
        heartbeat_extra: extra heartbeat fields (e.g. {"round": n}); inserted BEFORE
            elapsed_s/beat so the wire JSON key-order matches the pre-extraction blocks.
        exec_start: monotonic reference for elapsed_s (agentic passes its own start so
            the end-logger matches); None → captured right before the executor task.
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

    _live_output = bool(load_settings().live_tool_output_enabled) and not _local
    _output_buffer = BoundedOutputBuffer() if _live_output else None
    _sanitizers: dict[tuple[str, str], TerminalStreamSanitizer] = {}
    _active_trace_ids: list[str] = []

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

    # ── PreToolUse-hook ──────────────────────────────────────────────────
    # Her — foer annoncering og foer eksekvering — er det eneste sted «block»
    # KAN honoreres. Et blokeret kald udfoeres ikke, men faar sit eget resultat
    # paa sin egen plads, saa modellen faar at vide HVORFOR frem for at vente paa
    # et svar der aldrig kommer.
    _blokeret: dict[int, str] = {}
    # Plan mode håndhæves FØR announce-loopet. Det er særligt vigtigt for
    # Path B: et lokalt tool_call sendes til klienten i announce-loopet, og en
    # gate efter dette punkt ville være korrekt på serveren men for sen på
    # brugerens maskine.
    from core.services.plan_mode import tool_allowed as _plan_tool_allowed

    for _i, _tc0 in enumerate(tool_calls):
        _n0 = str((_tc0.get("function") or {}).get("name")
                  or _tc0.get("name") or "")
        _a0 = _parse_tc_args(_tc0)
        if not _plan_tool_allowed(
            _n0, _a0, session_id=getattr(run, "session_id", "") or ""
        ):
            _blokeret[_i] = (
                "Plan mode er read-only. Forlad Plan mode før dette "
                f"værktøj kan udføres: {_n0}."
            )
    try:
        from core.services import lifecycle_hooks as _lh
        if "PreToolUse" in _lh.WIRED_EVENTS and _lh.hooks_for("PreToolUse"):
            for _i, _tc0 in enumerate(tool_calls):
                _n0 = str((_tc0.get("function") or {}).get("name")
                          or _tc0.get("name") or "")
                _a0 = _parse_tc_args(_tc0)
                _dom = await _lh.fire_async(
                    "PreToolUse",
                    {"tool": _n0, "command": str(_a0.get("command") or ""),
                     "arguments": _a0, "session_id": getattr(run, "session_id", "") or ""},
                    user_id=str(getattr(run, "user_id", "") or ""))
                if _dom.get("action") == "block":
                    _blokeret[_i] = str(_dom.get("message") or "blokeret af hook")
    except Exception as _pre_exc:
        logger.warning("PreToolUse-hook fejlede: %r", _pre_exc)

    # Tilstedeværelsen måles ÉN gang for hele batchen (19/10-2026): den læser
    # samtalens historie, og to kald ville både koste og kunne svare forskelligt
    # midt i batchen. Flyttet op (7/12-2026): prepare-gaten skal bruge den FØR
    # annonceringen, ikke efter.
    _tilstede = _bruger_til_stede(run)
    _force_exec = (run.autonomous and not _tilstede) or bool(
        getattr(run, "trust_all", False))

    _kald_bestilt = [tc for i, tc in enumerate(tool_calls) if i not in _blokeret]

    # ── Rundens budget-ledger (fase 4, 8/12-2026) ─────────────────────
    # Aabnes ÉN gang pr. arbejdsrunde — ved boelge 0. Boelgerne ARVER noeglen,
    # saa deres forbrug laegges i samme regnskab: en ny boelge maa ikke nulstille
    # budgettet, og et kald maa ikke kunne dispatches to gange fordi boelge 2
    # troede den havde friske taellere.
    # ── Stabil kald-identitet FOER admission (8/12-2026) ──────────────────
    # Et kald uden `id` kunne foer glide gennem reservationen (den sprang det
    # over) og dermed dispatches UDEN at vaere reserveret — budgetomgaaelse via
    # en manglende egenskab. Identiteten tildeles derfor her, foer nogen
    # beslutning traeffes, og den er deterministisk pr. (runde, position), saa
    # en gentaget batch rammer SAMME raekke i ledgeren i stedet for at aabne et
    # frisk forsoegsbudget for den samme logiske operation.
    _rk = str(round_key or f"{run.run_id}:round:{int(step_counter)}")
    # ── RUNDENS EXECUTION-PLAN (8/12-2026) ──────────────────────────────
    # Bjørn: «Runden skal eje den samlede execution-plan og dispositionen for
    # samtlige bestilte kald. Bølgerne er alene en afviklingsmekanisme, ikke
    # selvstændige ejere af rundens resultat.»
    #
    # Før dette lå dispositionen i `_kald_uden_plads` og `_kald_deferred`, som
    # begge er LOKALE for hvert rekursionskald. Et kald kunne derfor forsvinde
    # mellem to bølger: bestilt, aldrig nævnt, og runden svarede «not executed»
    # om noget den selv havde bestilt. Planen fødes her ved `_dybde == 0`,
    # registrerer ALLE bestilte kald én gang med stabil identitet, og bæres
    # uændret gennem hver bølge.
    if _exec_plan is None:
        _exec_plan = {
            "run_id": str(run.run_id),
            "round_key": _rk,
            "bestilt": [],
            "navne": {},
            "disposition": {},
        }
    for _i_id, _tc_id in enumerate(tool_calls):
        if not str(_tc_id.get("id") or "").strip():
            _tc_id["id"] = f"{_rk}:call:{_i_id}"
        _cid_reg = str(_tc_id.get("id") or "")
        if _cid_reg and _cid_reg not in _exec_plan["bestilt"]:
            _exec_plan["bestilt"].append(_cid_reg)
            _exec_plan["navne"][_cid_reg] = str(
                (_tc_id.get("function") or {}).get("name")
                or _tc_id.get("name") or "")
    _kald_uden_plads: list[dict] = []
    _budget_aabent = False
    _budget_fejl: str = ""
    # Underboelger ARVER rundens ledger (8/12-2026). Foer blev ledgeren kun
    # aabnet ved `_dybde == 0`, og reservationen laa inde i samme gren — saa
    # boelge 2..N dispatchede UDEN at reservere. Maalt: 8 kald med budget 4
    # gav 3 dispatchet i ledgeren og 8 registrerede kald. Budgettet var
    # dermed kun haandhaevet i foerste boelge.
    if _dybde > 0:
        _budget_aabent = bool(round_key)
    # Bindes ÉN gang for hele funktionen: en import inde i `if _dybde == 0`-grenen
    # goer navnet LOKALT i funktionen, og underboelgerne ramte derfor
    # `UnboundLocalError` paa `_eb.resterende(...)` (maalt 8/12-2026).
    from core.services import execution_budget as _eb
    if _dybde == 0:
        try:
            try:
                _eb.aabn_runde(run.run_id, _rk, bestilt=len(_kald_bestilt))
            except Exception:
                # Runden findes allerede (retry af samme batch): genaabn
                # EKSPLISIT, saa taellerne bevares i stedet for at forsvinde.
                _eb.genaabn_runde(run.run_id, _rk)
            _budget_aabent = True
        except Exception as _bexc:
            # FEJL-LUKKET (8/12-2026). Foer fortsatte execution uden
            # budgethaandhaevelse naar ledgeren ikke kunne aabnes — saa var
            # budgettet fravalgt af en IO-fejl, ikke af ejeren. Nu dispatches
            # INTET: hvert bestilt kald faar en terminal disposition, og
            # runden fortsaetter uden sideeffekter.
            _budget_fejl = f"{type(_bexc).__name__}: {_bexc}"[:200]
            logger.warning(
                "budget-ledger kunne ikke aabnes — execution stoppes (fail-closed): %s",
                _budget_fejl,
            )
    # ── Admission FØR annoncering (P0, 7/12-2026) ───────────────────────────
    # Annoncerings-loopet nedenfor sender hvert navngivet kald til klienten som
    # en eksekverbar ordre (`tool_call`-SSE + broker.register). Klienten kører
    # den uden at spørge serveren igen. Snittet lå tidligere inde i executoren,
    # altså EFTER SSE'en var sendt: kald ud over loftet blev kørt lokalt med
    # sideeffekt, mens serveren kasserede resultatet og svarede «not executed».
    # Det er en skjult mutation. Nu afgøres admissionen først, og kun admittede
    # kald annonceres. De overskydende får disposition `deferred`.
    try:
        from core.services.simple_tool_executor import admit_round as _admit_round
        # Bølgestørrelsen er en CONCURRENCY-grænse, ikke et bestillingsloft
        # (fase 5, 7/12-2026). Den læses fra execution_budget, så ejeren kan
        # justere den uden deploy — og så loftet på 5 ikke længere er en
        # ARKITEKTONISK begrænsning på hvor mange kald modellen må BESTILLE.
        # Kald ud over bølgen afvikles i næste bølge inden for samme runde.
        try:
            from core.services.execution_budget import haarde_graenser as _hg
            _g = _hg()
            if _g.utilgaengelig:
                # Ejerens grænse kunne ikke læses. 0 betyder «ubegrænset» for
                # en KONFIGURERET grænse — men her betyder den «ukendt», og et
                # ukendt loft må ikke blive til intet loft (målt 8/12-2026:
                # loft 2 gav 4 dispatches da læsningen fejlede).
                raise RuntimeError("ejerens budget-graenser kunne ikke laeses")
            _CAP = int(_g.max_concurrent) or 5
        except Exception as _ge:  # budget utilgængeligt: STOP, ikke «uendeligt»
            logger.warning(
                "kunne ikke laese ejerens budget-graenser — execution stoppes "
                "(fail-closed): %s", _ge)
            _budget_fejl = f"graenser utilgaengelige: {type(_ge).__name__}"
            _CAP = 0
        # Budgettet er en ANDEN graense end concurrency (fase 4). Boelgen maa
        # ikke vaere stoerre end den plads rundens ledger har tilbage: 8 kald i
        # boelger af 3 maa ikke dispatche alle 8, naar ejeren autoriserede 4 —
        # saa var concurrency blevet brugt som budget.
        _budget_udtoemt = False
        if _budget_aabent:
            try:
                _plads = _eb.resterende(run.run_id, _rk)
                if _plads >= 0:
                    _CAP = min(_CAP, _plads)
                    # Budgetudtømning AFSLUTTER afviklingen (8/12/2026). Før
                    # blev `_CAP = 0`, admissionen afviste alt, og runden
                    # kaldte sig selv indtil `_MAX_BOELGER` — 12 bølger der
                    # hver især var dømt til at give nul resultater.
                    _budget_udtoemt = _plads == 0
            except Exception:
                logger.warning(
                    "kunne ikke laese resterende budget — bruger boelgestoerrelsen",
                    exc_info=True,
                )

        _kald_til_exec, _kald_deferred = _admit_round(
            _kald_bestilt,
            cap=_CAP,
            run_id=run.run_id,
            vej="lokal" if _local else "server",
        )
        if _budget_fejl:
            # FEJL-LUKKET (8/12-2026): ledgeren kunne ikke aabnes. Admissionen
            # har sagt hvad concurrency MAa, men uden en ledger kan intet
            # RESERVERES — og et kald der ikke kan reserveres maa ikke sendes
            # til en klient der koerer det uden at serveren kan afregne det.
            # Derfor tømmes listen HER, efter admissionen, saa den ikke
            # overskrives igen. Dispositionerne saettes efter udfoerelsen.
            _kald_til_exec = []
            _kald_deferred = []
        if _budget_udtoemt:
            # Resten af rundens kald får deres disposition nedenfor og
            # afvikles IKKE i flere bølger — der er ingen plads til dem.
            _kald_uden_plads.extend(_kald_til_exec)
            _kald_uden_plads.extend(_kald_deferred)
            _kald_til_exec = []
            _kald_deferred = []
        # ── Reservation FØR dispatch (fase 4) ────────────────────────
        # Admission siger hvad concurrency MAa; reservationen siger hvad ejeren
        # har AUTORISERET i alt. Den sker her — foer noget annonceres som en
        # eksekverbar ordre — saa et kald uden plads aldrig naar klienten.
        if _budget_aabent:
            _beholdt = []
            for _tc_r in _kald_til_exec:
                _cid_r = str(_tc_r.get("id") or "")
                # Identiteten er tildelt ovenfor, saa en tom vaerdi her er en
                # fejl — ikke en grund til at springe reservationen over.
                # Den logiske operation = værktøj + argumenter, ikke id'et.
                # Et nyt id for det samme arbejde må ikke åbne et frisk
                # forsøgsbudget (8/12/2026).
                _op_r = _logisk_operation(_tc_r)
                if _cid_r and _eb.reserver(run.run_id, _rk, _cid_r,
                                           operation_key=_op_r):
                    _beholdt.append(_tc_r)
                else:
                    _kald_uden_plads.append(_tc_r)
            _kald_til_exec = _beholdt
            try:
                _eb.noter_admitted(run.run_id, _rk, len(_kald_til_exec))
            except Exception:
                logger.debug("kunne ikke bogfoere admitted", exc_info=True)
    except Exception:
        # Fejl-lukket (review 7/12-2026): fejler admissionen, må vi IKKE falde
        # tilbage til den fulde liste — det var netop den vej der sendte kald 6+
        # til klienten som en eksekverbar ordre. Vi snitter selv med samme loft,
        # så en importfejl koster et udskudt kald, ikke en skjult mutation.
        # FEJL-LUKKET (review 8/12/2026). Denne gren snittede foer med
        # `_kald_bestilt[:_CAP]` — altsaa dispatchede op til loftet UDEN
        # reservation, netop naar ledgeren eller `reserver` kastede (fx
        # «database is locked» efter 5 s). Budgettet blev dermed valgt FRA af
        # en IO-fejl, og det var samtidig en statisk slice der overtog
        # budgettets rolle. Nu dispatches INTET: hvert bestilt kald faar
        # `blocked / budget_unavailable` nedenfor.
        logger.warning("admission eller reservation fejlede — intet dispatches")
        _budget_fejl = _budget_fejl or "admission eller reservation fejlede"
        _kald_til_exec = []
        _kald_deferred = []

    # Annoncerings-loopet nedenfor itererer den FULDE liste, så hook-blokerede
    # kald stadig kan vises som «stoppet af hook». Adgangen til at sende et kald
    # til klienten afgøres derfor ved opslag i dette sæt — ikke ved at listen
    # ændres. `id()` er sikkert her: det er præcis samme objekt-referencer.
    # ── Stop håndhæves FØR dispatch (8/12/2026) ─────────────────────────
    # Afbrydelsen blev tidligere KUN læst inde i venteløkken — altså efter at
    # kaldet var sendt til klienten som en eksekverbar ordre. En hurtig
    # executor betød at et tryk på stop aldrig blev set. Nu tjekkes der før
    # annoncering og før hver bølge, så stop gælder hele runden.
    if _kald_til_exec and er_afbrudt is not None and er_afbrudt():
        for _tc_a in _kald_til_exec:
            _noter_disposition(_exec_plan, str(_tc_a.get("id") or ""),
                               "cancelled", "stopped")
        _kald_uden_plads.extend(_kald_til_exec)
        _kald_til_exec = []
        _kald_deferred = []
        # Flaget skal NÅ KALDEREN. Uden det bryder `visible_runs` ikke sin
        # agentic-løkke: den ser en runde uden dispatchede kald og kører
        # videre som om intet skete (review 8/12-2026).
        out["afbrudt"] = True

    _admitted_ids = {id(tc) for tc in _kald_til_exec}

    # ── Prepare (alle gates) FØR annoncering (fase 3, 7/12-2026) ────────────
    # Admission siger hvad der MÅ dispatches. Prepare afgør om det KAN: dedup,
    # cache, plan_mode, chat_scope, autonom-policy, autonom-budget, commit-gate,
    # r2.5 og inbox-gate. Lå prepare efter annonceringen (den gjorde det indtil
    # 7/12-2026), kunne et kald der ville blive gate-blokeret server-side være
    # kørt lokalt først — gate-omgåelse, ikke bare dobbelt execution.
    _prepared = None
    _plan_by_id: dict[int, tuple[str, object]] = {}
    _prepare_fejlet = False
    try:
        from core.services.simple_tool_executor import prepare_round as _prepare_round

        _plan, _prep_controller = _prepare_round(
            _kald_til_exec,
            force=_force_exec,
            run_id=run.run_id,
            session_id=run.session_id,
            user_message=run.user_message,
            user_present=_tilstede,
        )
        _prepared = (_plan, _prep_controller)
        _plan_by_id = {id(tc): (k, p) for tc, (k, p, _cid) in zip(_kald_til_exec, _plan)}
    except Exception:
        # Fejl-lukket: kan gates ikke afgøres, må INTET annonceres som en
        # eksekverbar ordre — og intet eksekveres. Vi falder ikke tilbage til
        # «kør som før»; det var netop den vej der gav gate-omgåelse.
        logger.warning("prepare før annoncering fejlede — intet annonceres eksekverbart",
                       exc_info=True)
        _prepared = None
        _plan_by_id = {}
        _prepare_fejlet = True
        _kald_til_exec = []

    # ── Announce loop: one working_step per named call (+ Path B register/emit) ──
    for _tc_i, _tc in enumerate(tool_calls):
        if _tc_i in _blokeret:
            # Annoncér den som stoppet frem for slet ikke — ellers ser det ud som
            # om modellen aldrig bad om den.
            _bn = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
            if _bn:
                step_counter += 1
                yield _sse("working_step", {
                    "type": "working_step", "run_id": run.run_id, "action": _bn,
                    "detail": "stoppet af hook", "step": step_counter,
                    "status": "blocked",
                })
            continue
        _tc_name = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
        if _tc_name:
            if id(_tc) not in _admitted_ids:
                # Admissionen afviste kaldet. Det må IKKE annonceres som en
                # eksekverbar ordre — hverken til klienten (Path B) eller til
                # operator-kanalen. Vi viser det som udskudt, så både modellen
                # og brugeren kan se at det blev bestilt, men ikke dispatchet.
                step_counter += 1
                yield _sse("working_step", {
                    "type": "working_step",
                    "run_id": run.run_id,
                    "action": _tc_name,
                    "detail": _tool_label(_tc_name, _parse_tc_args(_tc)),
                    "step": step_counter,
                    "status": "deferred",
                    "er_vaerktoej": True,
                })
                continue
            _pk, _pp = _plan_by_id.get(id(_tc), ("run", None))
            if _prepare_fejlet or _pk != "run":
                # Gates/dedup/cache afgjorde kaldet FØR dispatch. Resultatet er
                # allerede terminalt og følger med i planen — kaldet må derfor
                # ikke sendes som en eksekverbar ordre. Linjen vises, så både
                # modellen og brugeren kan se hvad der afgjorde det.
                step_counter += 1
                _gate = ""
                if isinstance(_pp, dict):
                    _r = _pp.get("result")
                    if isinstance(_r, dict):
                        _gate = str(_r.get("gate_type") or _r.get("status") or "")
                yield _sse("working_step", {
                    "type": "working_step",
                    "run_id": run.run_id,
                    "action": _tc_name,
                    "detail": (
                        "admission kunne ikke afgøres"
                        if _prepare_fejlet
                        else f"afgjort før dispatch{(' · ' + _gate) if _gate else ''}"
                    ),
                    "step": step_counter,
                    "status": "settled",
                })
                continue
            step_counter += 1
            _tc_args = _parse_tc_args(_tc)
            # ── IDENTITETEN ER RUNTIME-EJET (målt 30/11-2026) ─────────────
            # Nogle providers leverer native tool_calls uden `id`. Uden en
            # identitet kunne annonceringen, eksekveringen og resultatet ikke
            # parres, og positions-parringen længere nede skrev en TOM
            # `call_id` — som `round_complete` filtrerer væk, så blokken
            # aldrig fik sin mekaniske afslutning. Vi tildeler derfor id'et
            # her, hvor kaldet FØDES, og skriver det TILBAGE i `_tc`, så
            # annoncering, exec og resultat bærer præcis samme id. Det er
            # runtime-ejerskab af identiteten, ikke et gæt bagud.
            _tool_id = str(_tc.get("id") or "")
            if not _tool_id:
                # Process-global taeller, ikke `step_counter`: den nulstilles
                # aldrig, saa et retry af samme batch (JARVIS_AGENTIC_ROUND_RETRY)
                # ikke kan genskabe et id der allerede er brugt (maalt 30/11-2026:
                # retry af en 3-kalds-batch kolliderede med sine egne id'er).
                _tool_id = f"rt-{run.run_id[-8:]}-{next(_RT_KALD_SEQ)}"
                _tc["id"] = _tool_id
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
                # Kaldet er nu sendt afsted — DET er dispatch-punktet, ikke
                # reservationen (review 8/12/2026). Reservationen bandt pladsen;
                # her bogfoeres det faktum at kaldet forlod serveren.
                if _budget_aabent:
                    try:
                        _eb.noter_dispatch(run.run_id, _rk, _tool_id)
                    except Exception:
                        logger.debug("kunne ikke bogfoere dispatch", exc_info=True)
            yield _sse("working_step", {
                "type": "working_step",
                "run_id": run.run_id,
                "action": _tc_name,
                "detail": _tool_label(_tc_name, _tc_args),
                "step": step_counter,
                "status": "running",
                # Kaldets eget id + argumenter, saa klienten kan vise linjen NU
                # frem for naar kaldet er faerdigt (Bjoern 17/9-2026: «ved tung
                # eller laengerevarende kommandoer vises tool result linje
                # foerst efter kommandoen er faerdig»). Uden id'et kunne den
                # tidlige linje ikke parres med sit resultat, og klienten ville
                # vise to linjer om samme kald.
                "tool_id": str(_tc.get("id") or ""),
                "arguments": _vis_argumenter(_tc_name, _tc_args),
                # ET ÆGTE VÆRKTØJSKALD — ikke et livstegn.
                #
                # `working_step` bærer to slags ting: dette, og «Thinking via
                # …» / «Tænker videre · runde N» fra visible_runs (action:
                # "thinking"). Klienten viste et live-kort for hver, og
                # livstegnene får aldrig et tool_use der kan rydde dem — ti
                # runder blev til ti kort der åd skærmen (Bjørn 12/9-2026).
                #
                # Klienten kan gætte på at action != "thinking", og gør det
                # som fallback. Men et gæt på en magisk streng holder kun
                # indtil nogen tilføjer et tredje livstegn med et andet navn.
                "er_vaerktoej": True,
            })
            if _local:
                # Path B: register the pending call BEFORE the executor waits on it
                # (race-safe: register precedes wait) and hand it to the local
                # jarvis-code client as a first-class tool_call event. The client runs
                # it and POSTs the result to /chat/tool_results → broker.resolve.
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

    # ── Re-assert load-bearing ContextVars BEFORE copy_context (VERBATIM) ──
    # loop.run_in_executor does NOT propagate ContextVars to the worker thread; and
    # scope/session_id do NOT reliably survive to this point across the async-generator
    # boundary (role/user_id do, scope does not). Without re-asserting from the known
    # run scope + session_id + refreshing the owner-override, execute_tool's role/scope
    # gate denies operator_* mid-run ("3-4 calls then block"). See the original comments
    # in visible_runs.py (~1879-1931 / ~3810-3836) for the full incident history.
    if tool_scope:
        try:
            from core.tools.tool_scoping import set_tool_scope as _reassert_scope
            _reassert_scope(tool_scope)
        except Exception:
            pass
    try:
        from core.identity.workspace_context import set_session_id as _set_sid
        if getattr(run, "session_id", ""):
            _set_sid(run.session_id)
    except Exception:
        pass
    # Run-id og origin af SAMME grund (15/9-2026): sat i _stream_visible_run,
    # maalt tomt i skill_invoke 16:35 — de overlevede ikke hertil, praecis som
    # session_id ovenfor. Uden dem kobles skill_invoked ikke til koerslen, og
    # skill-undtagelsen falder tilbage paa gatens globale origin.
    try:
        from core.services.run_autonomy_context import set_run_identity as _set_rid
        _set_rid(run.run_id, getattr(run, "origin", ""))
    except Exception:
        pass
    try:
        from core.services import override_store as _ovs
        if getattr(run, "session_id", "") and _ovs.is_active(run.session_id):
            _ovs.touch(run.session_id)
    except Exception:
        pass
    _ctx_for_exec = _ctxvars.copy_context()

    # ── Run the batch in a worker thread (never freeze the event loop) ──
    # Path B substitutes only the invocation: _execute_local_tool_calls waits on the
    # broker for the client's result; the prep/finalize (dedup/cache/gate/format) and
    # the run_in_executor + heartbeat scaffolding are unchanged.
    _exec_fn = _execute_local_tool_calls if _local else _execute_simple_tool_calls

    async def _await_tools() -> list[dict]:
        return await loop.run_in_executor(
            None,
            lambda: _ctx_for_exec.run(
                _exec_fn,
                _kald_til_exec,
                # En vækning i Bjørns samtale har et menneske der kan svare, så
                # godkendelses-gaten skal være levende — ellers arvede kørslen
                # rettighederne uden at arve spørgsmålet.
                #
                # MEN ER SAMTALEN SAT TIL `trust`, ER SPØRGSMÅLET ALLEREDE
                # BESVARET (21/10-2026, Bjørn: «et wakeup skal fortsætte som det
                # allerede er sat i sessionen»). Målt samme dag: en vækning i en
                # trust-samtale rejste et kort som ingen sad og svarede på, og
                # var derfor tandløs netop dér hvor adgangen var givet. Uden
                # dette led når godkendelsen ALDRIG `_runtime_trust_all`, fordi
                # `_prepare_call` kun sætter flaget på `force` eller en
                # controller — og en vækning har ingen controller. Kommandoen
                # blev derfor aldrig kørt; den blev godkendt i first-pass uden
                # at have et resultat. Destruktivt er uændret: `_exec_bash`
                # springer aldrig den gate over, uanset flaget.
                force=_force_exec,
                run_id=run.run_id,
                session_id=run.session_id,
                user_message=run.user_message,
                user_present=_tilstede,
                **({"output_buffer": _output_buffer} if _output_buffer is not None else {}),
                **({"prepared": _prepared} if (_local and _prepared is not None) else {}),
            ),
        )

    _tool_task = asyncio.ensure_future(_await_tools())
    _start = exec_start if exec_start is not None else time.monotonic()
    _beats = 0
    _tool_exc: BaseException | None = None
    #: Stop-grenen RETURNEREDE foer (review 8/12/2026). Dermed blev
    #: blok-fletningen, id-stemplingen og rundens plan-lukning sprunget over:
    #: udsatte, budget-afviste og gate-afgjorte kald fik hverken resultat
    #: eller disposition. Flaget lader os forlade venteloekken og stadig
    #: afslutte runden ordentligt.
    _stoppet = False
    # Vent i SMAA spring og bank i store. Hjerteslaget skal stadig falde hvert
    # heartbeat_interval_s — det er klientens livstegn — men afbrydelsen skal
    # kunne ses imellem slagene.
    _puls = 0.075 if _live_output else min(1.0, heartbeat_interval_s)
    _ventet = 0.0
    while not _tool_task.done():
        try:
            await asyncio.wait_for(asyncio.shield(_tool_task), timeout=_puls)
        except asyncio.TimeoutError:
            if er_afbrudt is not None and er_afbrudt():
                # Brugeren trykkede stop. Traaden loeber faerdig for sig selv —
                # vi holder op med at vente, og runnet afsluttes som afbrudt.
                #
                # ET DISPATCHET KALD FAAR ET UDFALD, OGSAA NAAR VI STOPPER
                # (7/12-2026). Foer stod der `out["results"] = []`: hvert kald
                # der allerede var sendt til klienten eller operator-kanalen
                # forsvandt uden disposition, og traaden koerte videre uden at
                # nogen samlede op. Tom liste er ikke «intet skete» — det er
                # «vi ved det ikke», og for en mutation er forskellen den
                # samme som mellem en afbrudt og en gennemfoert skrivning.
                _results = [
                    {
                        "tool_name": str(
                            (_tc.get("function") or {}).get("name")
                            or _tc.get("name") or ""),
                        "call_id": str(_tc.get("id") or ""),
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
                    }
                    for _tc in tool_calls
                    if str(_tc.get("id") or "") in set(_active_trace_ids)
                ]
                out["afbrudt"] = True
                for _r_a in _results:
                    _noter_disposition(_exec_plan, str(_r_a.get("call_id") or ""),
                                       "unknown_outcome", "stopped")
                for _tc_k in _kald_deferred:
                    _noter_disposition(_exec_plan, str(_tc_k.get("id") or ""),
                                       "cancelled", "stopped")
                _kald_deferred = []
                for _tool_id in _active_trace_ids:
                    cancel_call(_tool_id)
                _stoppet = True
                break
            for _payload in _drain_output():
                yield _sse("tool_output_delta", _payload)
            _ventet += _puls
            if _ventet < heartbeat_interval_s:
                continue
            _ventet = 0.0
            # Tools still running — keep the stream alive + touch cross-process liveness.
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
    # Fang kastet frem for at lade det springe PostToolUse over. Undtagelsen
    # rejses igen til sidst, saa kalderen ser praecis det samme som foer —
    # forskellen er KUN at hook-parringen holder.
    if _stoppet:
        # Kaldene er allerede markeret `unknown_outcome`. Vi venter IKKE paa
        # traadene — det var netop de 59 sekunder stop-knappen kostede foer.
        pass
    elif _tool_exc is None:
        try:
            _results = await _tool_task
        except BaseException as _exc:      # noqa: BLE001 — rejses igen nedenfor
            _tool_exc = _exc
    if _tool_exc is not None:
        _results = [{"tool_name": "", "status": "error",
                     "result_text": f"[udfoerelsen kastede] {_tool_exc!r}"[:2000]}]
        # Et kast beviser ikke at intet skete: de kald der var sendt afsted,
        # kan vaere udfoert. De maa ikke ende som «deferred».
        for _tc_e in _kald_til_exec:
            _noter_disposition(_exec_plan, str(_tc_e.get("id") or ""),
                               "unknown_outcome", "exception")
        _kald_til_exec = []

    # ── Fail-closed: ledgeren kunne ikke aabnes ──────────────────────────
    # Intet blev dispatchet (admissionen slap intet igennem), saa hvert
    # BESTILT kald skal have en terminal disposition. Ellers ser en manglende
    # ledger ud som «modellen bad om ingenting».
    if _budget_fejl:
        for _tc_f in _kald_bestilt:
            _nf = str((_tc_f.get("function") or {}).get("name") or _tc_f.get("name") or "")
            _besked_f = (
                "[ikke koert — budget utilgaengeligt] Execution-budgettet kunne "
                f"ikke aabnes ({_budget_fejl}). Kaldet blev IKKE dispatchet og har "
                "ingen sideeffekt. Proev igen naar ledgeren er tilgaengelig."
            )
            _cid_f = str(_tc_f.get("id") or "")
            _noter_disposition(_exec_plan, _cid_f, "blocked", "budget_unavailable")
            _results.append({
                "tool_name": _nf,
                "arguments": _parse_tc_args(_tc_f),
                "result": {"status": "blocked", "block_reason": "budget_unavailable",
                           "error": _besked_f},
                "result_text": _besked_f,
                "result_text_full": _besked_f,
                "status": "blocked",
                "call_id": _cid_f,
            })

    # Kald uden budget-plads faar en TERMINAL disposition — ikke en ny boelge.
    # Uden dette ville boelge-rekursionen forsoege dem igen og igen, indtil
    # _MAX_BOELGER stoppede runden, og de ville aldrig faa et svar.
    # I en UNDERBOELGE er et udsat kald terminalt: der er ingen boelge efter
    # den der maa tage det, og hovedrunden har allerede naaet sin graense.
    # Derfor faar de deres disposition HER, saa resultatlisten er komplet.
    # ── Udsatte kald: terminal disposition, ejet af RUNDEN (8/12/2026) ────
    # Blokken var før delt i to (én for underbølger, én for hovedrunden), fordi
    # dispositionen blev ejet af den bølge der tilfældigvis ramte grænsen. Nu
    # skrives den i rundens plan, og resultatet lægges i resultatlisten — samme
    # vej uanset hvilken bølge der opdagede at der ikke var plads.
    if _kald_uden_plads:
        for _tc_u in _kald_uden_plads:
            _cid_u = str(_tc_u.get("id") or "")
            _nu = str((_tc_u.get("function") or {}).get("name") or _tc_u.get("name") or "")
            _allerede = _exec_plan["disposition"].get(_cid_u) or {}
            _status_u = str(_allerede.get("status") or "deferred")
            _grund_u = str(_allerede.get("reason") or "budget_exhausted")
            if _status_u == "cancelled":
                _besked_u = (
                    "[stoppet] Kørslen blev afbrudt før kaldet blev dispatchet. "
                    "Det har ingen sideeffekt."
                )
            elif _status_u == "unknown_outcome":
                # Kaldet KAN være sendt. At sige «ingen sideeffekt» her er den
                # farligste slags løgn: den inviterer modellen til at prøve en
                # mutation igen oven på en der måske allerede gik igennem.
                _besked_u = (
                    "[ukendt udfald] Kaldet kan være dispatchet før afbrydelsen. "
                    "Det kan være udført — undersøg tilstanden før du gentager "
                    "en mutation."
                )
            else:
                _besked_u = (
                    "[udsat — budget] Kaldet blev bestilt, men rundens autoriserede "
                    "execution-budget er brugt. Det blev IKKE dispatchet og har ingen "
                    "sideeffekt. Bed om det igen i en ny runde."
                )
            _noter_disposition(_exec_plan, _cid_u, _status_u, _grund_u)
            _results.append({
                "tool_name": _nu,
                "arguments": _parse_tc_args(_tc_u),
                "result": {"status": _status_u, "defer_reason": _grund_u,
                           "error": _besked_u},
                "result_text": _besked_u,
                "result_text_full": _besked_u,
                "status": _status_u,
                "call_id": _cid_u,
            })
        _kald_uden_plads = []

    # ── Afregning EFTER KALD-ID, ikke efter position (8/12-2026) ──────────
    # Foer blev `_kald_til_exec` og `_results` zippet positionsvis. Det holder
    # kun saa laenge de to lister har praecis samme form — og de har ikke:
    # resultatlisten kan vaere kortere (kast), laengere (udsatte kald) eller
    # forskudt (et kald der fejlede foer det gav et resultat). En forskydning
    # afregnede det FORKERTE kald: et gennemfoert kald kunne staa uafgjort, og
    # et gate-afvist kunne se udfoert ud.
    #
    # Reglen er nu: kun kald der FAKTISK blev dispatchet afregnes, og de
    # matches paa deres eget id. Et kald uden resultat forbliver uafgjort —
    # det er sandheden, ikke en fejl der skal skjules.
    if _budget_aabent:
        _res_efter_id: dict[str, dict] = {}
        for _r_s in _results:
            if not isinstance(_r_s, dict):
                continue
            _cid_r2 = str(_r_s.get("call_id") or "")
            if _cid_r2:
                _res_efter_id[_cid_r2] = _r_s
        for _tc_s in _kald_til_exec:
            _cid_s = str(_tc_s.get("id") or "")
            if not _cid_s:
                continue
            _res_s = _res_efter_id.get(_cid_s)
            if _res_s is None:
                # Dispatchet, men intet resultat: uafgjort. Vi afregner IKKE —
                # et uafgjort kald maa ikke se gennemfoert ud.
                _noter_disposition(_exec_plan, _cid_s, "unknown_outcome", "no_result")
                continue
            _st_s = str(_res_s.get("status") or "")
            if _st_s in ("blocked", "deferred", "not_executed"):
                # Gate-afvist eller udsat: kaldet blev reserveret, men aldrig
                # udfoert. Det afregnes som afvist, ikke som et gennemfoert
                # kald — og det frigiver ikke plads til en ny dispatch.
                _st_s = f"ikke_udfoert:{_st_s}"
            _noter_disposition(_exec_plan, _cid_s, _st_s or "unknown")
            try:
                _eb.afregn(run.run_id, _rk, call_id=_cid_s, udfald=_st_s or "unknown")
            except Exception:
                logger.warning("afregning af %s fejlede", _cid_s, exc_info=True)

    # ── Boelge 2..N: de udskudte kald (Fase 5, 7/12-2026) ───────────────────
    # Indtil nu fik et kald ud over boelgestoerrelsen en paen `deferred`-status og
    # forsvandt derefter: modellen havde bestilt det, klienten fik det aldrig, og
    # svaret lod «not executed». Et BESTILT kald maa ikke forsvinde — det skal
    # afvikles i en ny boelge INDEN FOR SAMME arbejdsrunde: samme round_key,
    # samme turhoved, ingen ny inferens.
    #
    # Boelgen koerer gennem PRAECIS denne funktion (rekursion, ikke et bart
    # executor-kald). Det er ikke kosmetik: et bart kald ville give et kald der
    # hverken blev annonceret i UI'et, registreret i brokeren (saa Path B-klienten
    # aldrig fik det) eller kunne stoppes — og uden heartbeat ville en lang boelge
    # se doed ud for klienten.
    #
    # Parringen holder: de udskudte er HALEN af de ikke-blokerede kald, saa deres
    # resultater hoerer efter boelge 1's — praecis der `_results.extend` laegger
    # dem, foer blokeret-flettet og `call_id`-stemplingen nedenfor.
    #
    # Springes over ved stop eller kast: en boelge efter en afbrudt koersel ville
    # dispatche mutationer ind i en koersel brugeren har forladt.
    if (er_afbrudt is not None and er_afbrudt() and _kald_deferred):
        # Stop gælder HELE runden, ikke kun den bølge hvor det blev set.
        for _tc_x in _kald_deferred:
            _noter_disposition(_exec_plan, str(_tc_x.get("id") or ""),
                               "cancelled", "stopped")
        _kald_uden_plads.extend(_kald_deferred)
        _kald_deferred = []

    if _kald_deferred and _tool_exc is None and not _prepare_fejlet and _dybde < _MAX_BOELGER:
        _boelge_out: dict = {"results": []}
        async for _chunk in run_tool_batch(
            _kald_deferred,
            run=run,
            loop=loop,
            tool_scope=tool_scope,
            step_counter=step_counter,
            heartbeat_interval_s=heartbeat_interval_s,
            heartbeat_phase=heartbeat_phase,
            out=_boelge_out,
            heartbeat_extra=heartbeat_extra,
            exec_start=exec_start,
            er_afbrudt=er_afbrudt,
            _dybde=_dybde + 1,
            round_key=_rk,
            _exec_plan=_exec_plan,
        ):
            yield _chunk
        _boelge_results = _boelge_out.get("results") or []
        if _boelge_results:
            _results.extend(_boelge_results)
            step_counter = int(_boelge_out.get("step_counter") or step_counter)
        # `elif` her gjorde at den NORMALE afbrydelse — hvor kald allerede var
        # dispatchet, saa underboelgen havde resultater — aldrig blev
        # propageret, og naeste agentic-runde koerte videre (review 8/12/2026).
        if _boelge_out.get("afbrudt"):
            out["afbrudt"] = True
            for _tc_z in _kald_deferred:
                _noter_disposition(_exec_plan, str(_tc_z.get("id") or ""),
                                   "cancelled", "stopped")
            _kald_deferred = []
            # Afbrydelsen skal naa HOVEDRUNDEN (8/12-2026). Foer blev den
            # lokal i underboelgen: hovedrunden fortsatte som om intet var
            # hændt, og de resterende kald fik ingen disposition.
            out["afbrudt"] = True
            logger.warning(
                "boelge %d blev afbrudt — afbrydelsen propageres til hovedrunden",
                _dybde + 1,
            )
        else:
            # Nul resultater = ingen fremgang. Uden dette vaern ville en boelge
            # hvis admission afviser alt gentage sig selv til _MAX_BOELGER og
            # brænde runden paa kald der aldrig kunne køre.
            logger.warning(
                "boelge %d gav nul resultater for %d udskudte kald — stopper",
                _dybde + 1, len(_kald_deferred),
            )

    # Flet de blokerede ind paa deres OPRINDELIGE plads. Raekkefoelgen betyder
    # noget: resultaterne laeses parvis med kaldene laengere oppe.
    if _blokeret:
        _flettet, _it = [], iter(_results)
        for _i, _tc in enumerate(tool_calls):
            _n = str((_tc.get("function") or {}).get("name") or _tc.get("name") or "")
            if _i in _blokeret:
                _besked = _blokeret[_i]
                _flettet.append({
                    "tool_name": _n, "arguments": _parse_tc_args(_tc),
                    "result": {"status": "blocked", "error": _besked},
                    "result_text": f"[blokeret af hook] {_besked}",
                    "result_text_full": f"[blokeret af hook] {_besked}",
                    "status": "blocked",
                })
            else:
                try:
                    _flettet.append(next(_it))
                except StopIteration:
                    break
        _results = _flettet

    # ── PostToolUse-hook ─────────────────────────────────────────────────
    # Kun `inject` giver mening her: vaerktoejet HAR koert, saa der er intet at
    # blokere. Injektionen haeftes paa resultat-teksten, saa modellen ser den
    # sammen med det den bad om.
    #
    # PARRINGEN ER EN INVARIANT (fase 12). `PreToolUse` er allerede fyret naar
    # vi naar hertil, saa `PostToolUse` SKAL fyre — ogsaa hvis vaerktoejs-
    # opgaven kastede. `asyncio.wait_for` ovenfor fanger kun `TimeoutError`, saa
    # enhver anden undtagelse ville springe denne blok over og efterlade en
    # hook-forfatter med et aabent «pre» der aldrig lukkes.
    #
    # MAALT: det er ALDRIG sket i produktion (nul kast paa syv dage), saa det er
    # en strukturel invariant, ikke en observeret fejl. Den koster tre linjer.
    try:
        from core.services import lifecycle_hooks as _lh2
        if "PostToolUse" in _lh2.WIRED_EVENTS and _lh2.hooks_for("PostToolUse"):
            for _r in _results:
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
        # Parringen er holdt; nu maa fejlen fortsaette sin vej som foer.
        for _tool_id in _active_trace_ids:
            surface_result(
                _tool_id,
                status="error",
                result_text=f"[udfoerelsen kastede] {_tool_exc!r}"[:2000],
            )
    # Haeft modellens eget kald-id paa hvert resultat (17/9-2026). Resultaterne
    # ligger paa kaldenes plads — blokerede er flettet ind ovenfor netop for at
    # holde den raekkefoelge — men de bar ikke id'et videre. Uden det kan den
    # linje der blev vist da kaldet STARTEDE ikke finde sit eget resultat, og
    # klienten ville faa to linjer om samme kald.
    # Positionsstempling er FJERNET (review 8/12/2026). Den gav et resultat uden
    # identitet det id der laa paa samme POSITION — praecis den sammenblanding
    # afregningen skulle væk fra. Mangler et resultat sit id, er det en fejl der
    # skal ses, ikke repareres med et gæt.
    _uden_id = [r for r in _results
                if isinstance(r, dict) and not str(r.get("call_id") or "")]
    if _uden_id:
        logger.warning(
            "exec: %d resultater uden call_id — de kan ikke afregnes",
            len(_uden_id),
        )
    # ── Runden lukker sin plan (8/12/2026) ──────────────────────────────
    # Efter ALLE bølger: ethvert bestilt kald skal have PRÆCIS én disposition.
    # Kald der hverken blev dispatchet, udsat af admissionen eller blokeret af
    # en gate ville ellers forsvinde mellem to bølger — bestilt, aldrig nævnt.
    if _dybde == 0:
        _har_resultat = {
            str(_r_p.get("call_id") or "")
            for _r_p in _results if isinstance(_r_p, dict)
        }
        for _cid_p in _exec_plan["bestilt"]:
            if _cid_p in _har_resultat:
                continue
            _noter_disposition(_exec_plan, _cid_p, "deferred", "not_dispatched")
            _disp_p = _exec_plan["disposition"].get(_cid_p) or {}
            _status_p = str(_disp_p.get("status") or "deferred")
            _grund_p = str(_disp_p.get("reason") or "")
            _besked_p = (
                f"[ikke dispatchet — {_grund_p or 'ingen plads'}] Kaldet blev "
                "bestilt, men nåede ikke at blive dispatchet i denne runde. "
                "Det har ingen sideeffekt."
            )
            _results.append({
                "tool_name": str(_exec_plan["navne"].get(_cid_p) or ""),
                "arguments": {},
                "result": {"status": _status_p, "defer_reason": _grund_p,
                           "error": _besked_p},
                "result_text": _besked_p,
                "result_text_full": _besked_p,
                "status": _status_p,
                "call_id": _cid_p,
            })
        _mangler = [c for c in _exec_plan["bestilt"] if c not in _exec_plan["disposition"]]
        if _mangler:
            logger.warning(
                "exec-plan: %d bestilte kald uden disposition: %s",
                len(_mangler), _mangler[:5],
            )
        out["exec_plan"] = _exec_plan

    # Undtagelsen rejses FOER resultatet skrives (review 8/12/2026). Et tomt
    # resultat maa ikke naa kalderen foer fejlen — men planen er allerede lukket
    # ovenfor, saa hvert bestilt kald har sin disposition i `out["exec_plan"]`.
    # Foer stod `raise` foer afslutningen, og et kast efterlod kald uden
    # disposition; for en mutation er «vi ved det ikke» ikke «intet skete».
    if _tool_exc is not None:
        raise _tool_exc
    out["results"] = _results
    out["step_counter"] = step_counter
