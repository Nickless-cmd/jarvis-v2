"""Detached (request-uafhængig) bruger-run → server-autoritativt via run_event_log.

Runnet kører i en baggrundstråd og tee'er sine v2-frames til run_event_log[run_id].
HTTP-forbindelser er bare abonnenter. Klient-disconnect aflyser IKKE runnet; det
kører færdigt, persisterer i DB og unregistrerer sig (via gen.aclose i finally).
Log keyed pr. RUN → ingen kollision mellem overlappende runs (A3's fejl elimineret).
"""
from __future__ import annotations

import logging
import threading
from uuid import uuid4


logger = logging.getLogger(__name__)


def _afregn_genoptaget_run(
    task_id: str, inner_run_id: str, *, generation: int, wrapper_run_id: str = "",
) -> None:
    """Close or retry the *same* task using the synchronous run journal.

    The visible_runs DB outcome is persisted in a background thread. Reading it
    here can race that write, leaving a completed task leased for another turn.

    ``inner_run_id`` er det id den første ``system_event(kind=run)``-ramme bar.
    I en DELT samtale kan den ramme tilhøre et ANDET run — og så er dens udfald
    ikke et bevis for at vores fortsættelse er færdig. Målt 14/10-2026: en
    kørende genoptagelse blev lukket fordi brugerens næste tur sluttede.
    Værnet nedenfor afviser et fremmed log-id; opgaven bliver da liggende og
    tages igen i stedet for at blive dræbt på et fremmed signal.
    """
    from core.services import run_event_log as rel
    from core.services.in_flight_runs import (
        current_owner, get_record, release_recovery_claim, settle_terminal,
    )
    from core.services.visible_runs_outcomes import run_er_terminal
    from core.services.visible_terminal_policy import is_non_retryable_recovery_reason

    ejerskab = rel.ramme_ejerskab(inner_run_id, wrapper_run_id)
    if ejerskab != rel.EJERSKAB_OWNED:
        # FOREIGN og UNKNOWN afvises BEGGE (ChatGPT's fjerde indvending,
        # 14/10-2026): et UKENDT id er ikke det samme som et EJET. Foer stod
        # der fail-open paa ukendte id'er — og det genskabte praecis den fejl
        # vaernet findes for. Tvivlen skal bevare opgaven, ikke lukke den.
        logger.error(
            "afregning: run %s er %s for %s — ikke vores fortsaettelse. "
            "Opgave %s bliver liggende; et fremmed eller ukendt 'faerdig' "
            "er ikke et bevis.",
            inner_run_id, ejerskab, wrapper_run_id or task_id, task_id,
        )
        return

    rec = get_record(inner_run_id)
    # OPGAVE-RELATIONEN (ChatGPT's tredje indvending, 14/10-2026). Ejerskabet
    # ovenfor siger «dette id er VORES run». Det siger IKKE «dette run baerer
    # VORES opgave» — og det er en anden paastand. Journal-posten goer: den
    # skrives ved oprettelsen med opgavens id og er DURABEL, i modsaetning til
    # ``_RUNS``/``_ALIASER`` der er proceslokale og forsvinder ved genstart.
    # Et runs «faerdig» maa ikke afgoere en ANDEN opgaves skaebne.
    if rec and str(rec.get("task_id") or "") not in ("", task_id):
        logger.error(
            "afregning: run %s baerer opgave %s — ikke %s. Et runs 'faerdig' "
            "maa ikke afgoere en anden opgaves skaebne; den bliver liggende.",
            inner_run_id, rec.get("task_id"), task_id,
        )
        return
    status = str((rec or {}).get("status") or "")
    if status in {"completed", "cancelled", "failed_terminal"} or (
        status not in {"recovering", "interrupted"}
        and run_er_terminal(inner_run_id) is True
    ):
        settle_terminal(
            task_id, status="completed", reason="recovery-run-terminal",
            expected_generation=generation, expected_owner=current_owner(),
        )
        logger.info("opgave %s lukket — fortsættelsen %s sluttede (%s)",
                    task_id, inner_run_id, status or "db-terminal")
    elif status in {"recovering", "interrupted"}:
        reason = str((rec or {}).get("exit_reason") or status)
        if is_non_retryable_recovery_reason(reason):
            settle_terminal(
                task_id, status="failed_terminal", reason=reason,
                expected_generation=generation, expected_owner=current_owner(),
            )
            logger.info("opgave %s stoppet efter ikke-genoptagelig fejl i %s",
                        task_id, inner_run_id)
            return
        if release_recovery_claim(
            task_id, generation, owner=current_owner(), reason=reason,
            retry_after_s=30.0,
        ):
            logger.info("opgave %s givet tilbage efter %s; samme krav genbruges",
                        task_id, reason)
    else:
        logger.warning("opgave %s kan ikke afregnes endnu: run %s status=%s",
                       task_id, inner_run_id, status or "mangler")


def _hold_recovery_lease(task_id: str, generation: int, owner: str, stop) -> None:
    """Hold et langt levende run claimet, indtil det selv afregner opgaven.

    ## Sporet (14/10-2026)

    Tråden var tavs i BEGGE ender: dens fødsel, hver fornyelse og dens død
    fandtes ikke i loggen. Da et lejemaal udløb midt i et kørende run
    (`visible-a8323914`, 20:17:38 → genoptaget igen 20:25:09), kunne jeg derfor
    ikke skelne tre vidt forskellige forløb fra hinanden:

    * tråden blev aldrig født (betingelsen i `start_user_run_detached` svigtede),
    * den fornyede i det stille, indtil runnet selv sluttede, eller
    * den døde i sit FØRSTE tick uden at nå at forny noget.

    Advarslen nedenfor blev slaaet 0 gange i hele loggen den dag — og det er
    netop tvetydigt, fordi fraværet af en advarsel baade betyder «alt gik
    godt» og «løkken kørte aldrig». Uden spor er målingen en rekonstruktion;
    med det er den et faktum. Log-linjerne ændrer ingen adfærd.
    """
    from core.services.in_flight_runs import get_record, renew_recovery_lease

    # EJERSKABS-TJEK VED FOEDSEL (15/10-2026). Traaden blev foedt
    # BETINGELSESLOEST naar `recovery_task_id` var sat — ogsaa naar posten for
    # laengst var givet tilbage. Maalt 15/10: en genoptagelse (`78dee41e`) blev
    # foedt 07:01:27 paa en opgave der var givet tilbage fire sekunder foer
    # (status `recovering`, ejer ryddet). Dens foerste fornyelse kunne derfor
    # ikke andet end at fejle, og advarslen fyrede korrekt med 0 fornyelser —
    # men traaden var DOEDSDOMT FRA FOEDSELEN, og det saa ud som en fejl i
    # fornyelsen i stedet for i foedslen.
    #
    # `renew_recovery_lease` kraever `status == "running"` OG matchende owner
    # OG generation. Vi spoerger derfor om PRAECIS det samme her, foer loekken
    # begynder: er posten ikke vores, er der intet at holde, og traaden skal
    # ikke foedes. Det goer forloebet entydigt — «traaden blev aldrig foedt» og
    # «traaden doede i sit foerste tick» er to vidt forskellige ting, og de maa
    # ikke se ens ud i loggen.
    rec = get_record(task_id)
    if rec is None:
        logger.warning(
            "lease-traad IKKE foedt for opgave %s: posten findes ikke "
            "(generation %d, owner=%s)", task_id, generation, owner or "-",
        )
        return
    if (
        str(rec.get("recovery_owner") or "") != str(owner)
        or int(rec.get("recovery_generation") or 0) != int(generation)
        or str(rec.get("status") or "") != "running"
    ):
        logger.warning(
            "lease-traad IKKE foedt for opgave %s: kravet er ikke vores "
            "(status=%s, ejer=%s, generation=%s — vi er owner=%s, generation=%d). "
            "Posten er givet tilbage eller overtaget; intet at holde.",
            task_id, rec.get("status") or "-", rec.get("recovery_owner") or "-",
            rec.get("recovery_generation"), owner or "-", generation,
        )
        return

    logger.info("lease-traad startet for opgave %s (generation %d, owner=%s)",
                task_id, generation, owner or "-")
    fornyelser = 0
    while not stop.wait(30.0):
        try:
            if not renew_recovery_lease(
                task_id, generation, owner=owner, lease_seconds=120.0,
            ):
                logger.warning(
                    "opgave %s mistede sit recovery-lejemaal "
                    "(fornyelser i alt: %d, generation %d, owner=%s)",
                    task_id, fornyelser, generation, owner or "-",
                )
                return
            fornyelser += 1
            logger.info("lease fornyet for opgave %s (#%d, generation %d)",
                        task_id, fornyelser, generation)
        except Exception:
            logger.warning("kunne ikke forny recovery-lejemaal for %s", task_id,
                           exc_info=True)
    logger.info("lease-traad stoppet for opgave %s (fornyelser i alt: %d)",
                task_id, fornyelser)


#: Hvor længe et detached run må stå uden sin FØRSTE frame, før fødsels-vagten
#: erklærer det aldrig-født og lukker det. Kan overstyres med
#: `JARVIS_RUN_BIRTH_DEADLINE_S`.
#: (Ingen env-læsning her: et modul-import efter kode er E402, og en konstant
#: læst ved import kan ikke overstyres under kørsel alligevel. Testene
#: monkeypatcher `_FOEDSELSFRIST_S` direkte.)
_FOEDSELSFRIST_S = 120.0


def _foedselsvagt(
    *,
    run_id: str,
    sid: str,
    task_id: str,
    generation: int,
    owner: str,
    birth: "threading.Event",
    stop: "threading.Event",
) -> None:
    """Luk et run der blev ANONNCERET men aldrig født.

    ## Hullet (målt 14/10-2026)

    `visible-b52c63a8` blev annonceret kl. 18:01:24 — «detached-run …
    fortsaetter opgave …» — og dispatcheren kvitterede «genoptog». Derefter:
    ingen frame, ingen fejl, ingen række i `visible_runs`. Klienten pollede det
    64 gange på fire minutter (503/404) og slap først da søskende-sweepet lukkede
    posten seks minutter senere.

    *Hvorfor* fødslen udebliver er ikke bevist — kun at den gør. Vagten her
    måler derfor det ene der ER et faktum: et run der står ÅBENT uden sin første
    frame. Den spørger ikke hvorfor; den lukker. Det holder uanset mekanismen,
    og det er hele pointen — en vagt der hviler på en ubevist årsag ville tie
    netop når årsagen er en anden.
    """
    frist = float(_FOEDSELSFRIST_S)
    if birth.wait(frist):
        return          # født — vagten har intet at gøre
    if stop.is_set():
        return          # turen sluttede af sig selv i vinduet
    try:
        import core.services.run_event_log as rel
    except Exception:  # noqa: BLE001 — uden journalen kan intet lukkes, og et
        # run der IKKE kan ses maa ikke lukkes i blinde. Saa hellere lade det staa.
        return
    if not rel.is_open(run_id):
        return          # allerede afsluttet — der er intet at lukke
    logger.error(
        "foedselsvagt: %s blev annonceret men aldrig foedt — %.0fs uden en "
        "eneste frame (opgave=%s session=%s). Lukker runnet og frigiver klienten.",
        run_id, frist, task_id[:24] or "-", sid[:28],
    )
    try:
        import core.services.run_event_log as rel

        rel.append(run_id, rel.synthetic_terminal_frame(
            run_id, sid, reason="run_never_born"))
    except Exception:
        logger.warning("foedselsvagt: kunne ikke sende terminal-frame for %s", run_id)
    try:
        import core.services.run_event_log as rel

        rel.mark_done(run_id)
    except Exception:
        logger.warning("foedselsvagt: kunne ikke markere %s som done", run_id)
    if not task_id:
        return
    try:
        from core.services.in_flight_runs import settle_terminal

        settle_terminal(
            task_id, status="failed_terminal", reason="run-never-born",
            expected_generation=generation, expected_owner=owner,
        )
        logger.error("foedselsvagt: opgave %s lukket som failed_terminal "
                     "(runnet blev aldrig foedt)", task_id[:24])
    except Exception:
        logger.warning("foedselsvagt: kunne ikke lukke opgave %s", task_id,
                       exc_info=True)


def start_user_run_detached(
    *,
    message: str,
    original_message: str | None = None,
    session_id: str,
    approval_mode: str = "ask",
    thinking_mode: str = "think",
    force_user_id: str | None = None,
    tool_scope: str = "",
    provider_override: str = "",
    model_override: str = "",
    eff_model: str = "",
    eff_provider: str = "",
    lane: str = "",
    run_id: str | None = None,
    local_tool_exec: bool = False,
    research_mode: bool = False,
    plan_mode: bool | None = None,
    # Genoptagelse (opgave 4): hvilken OPGAVE denne kørsel fortsætter, og
    # hvilken generation af kravet den hører til. Uden dem ville fortsættelsen
    # være en ny, løsrevet kørsel, og journalen kunne ikke se at opgaven blev
    # taget op igen.
    recovery_task_id: str = "",
    recovery_generation: int = 0,
    recovery_attempt: int = 0,
    # Fladen turen blev skrevet fra ("desk" | "mobil"). Baeres med saa en
    # notifikation om turen kan finde tilbage til den enhed han sad ved.
    surface: str = "",
    # HVEM startede turen — tom for brugerens egen. Bæres ned i `run`-framen.
    origin: str = "",
    # Brugerens egne ord uden indsat tekst (None = hele beskeden er hans egen).
    consent_text: str | None = None,
) -> str:
    """Start et server-autoritativt run. Returnerer run_id (klienten abonnerer
    via run_event_log gennem /chat/stream/v2 eller /chat/runs/{id}/subscribe)."""
    import contextvars as _ctxvars
    import threading

    import core.services.run_event_log as rel
    from core.services.visible_runs_sse_v2 import translate_to_v2

    sid = (session_id or "").strip()
    # ÉT scope pr. SESSION (16/11-2026) — også for de kørsler der ikke kommer fra
    # en klient. En agent-vækning og en genoptagelse starter HER med
    # `tool_scope=""` (ubegrænset), så de brød sessionens faste scope: målt
    # 19:16-19:23 samme dag sendte tre vækninger i code-sessionen 112-113
    # værktøjer mod 44-52 ellers, og hvert skift gav 66-72k miss. `resolve_scope`
    # lader et tomt scope arve det gemte; et eksplicit scope vinder som før.
    # Her og ikke hos hver kalder, ellers mangler den næste oprindelse den igen.
    try:
        from core.services.session_tool_scope import resolve_scope
        tool_scope = resolve_scope(sid, tool_scope)
    except Exception as _scope_exc:  # scope-opslaget er en optimering: fejler det, kører turen med kaldets eget scope
        logger.warning("detached-run: kunne ikke fastgøre scope for %s: %s", sid[:24], _scope_exc)
    # Verify before creating a stream or taking a lease. Every SSE advance
    # inherits this private context, including workers spawned after a yield.
    recovery_ctx = None
    if recovery_task_id and force_user_id:
        from core.services.visible_runs_sections.recovery_context import bind_recovery
        recovery_ctx = _ctxvars.copy_context()
        recovery_ctx.run(bind_recovery, sid, force_user_id, tool_scope, local_tool_exec)
    if not run_id:
        run_id = f"visible-{uuid4().hex}"
        rel.create(run_id, sid)  # synkront FØR retur → straks synlig i live_run_ids
    # ellers: run_id er allerede claimet+oprettet atomisk af claim_or_create
    # Fladen saettes EFTER begge veje, saa den ogsaa haenger paa et claimet run.
    rel.set_surface(run_id, surface)

    if recovery_task_id:
        logger.info("detached-run %s fortsaetter opgave %s (generation %d, forsoeg %d)",
                    run_id, recovery_task_id, recovery_generation, recovery_attempt)
        # Og skriv kaeden ned, ikke kun ud. Indtil 30/9-2026 var log-linjen
        # ovenfor det ENESTE `recovery_attempt` naaede: `start_visible_run`
        # tager ingen recovery-parametre, saa den journalfoerte hver
        # genoptagelse som forsoeg 0. Baade loftet i `claim_due_recovery` og
        # dommen i `visible_terminal_policy` talte derfor forfra ved hvert led,
        # og kaederne kunne laegge sig i forlaengelse af hinanden uden ende.
        from core.services.in_flight_runs import stempl_genoptagelse
        stempl_genoptagelse(
            run_id=run_id,
            session_id=sid,
            task_id=recovery_task_id,
            recovery_attempt=recovery_attempt,
            recovery_generation=recovery_generation,
        )
    visible_args = {
        "message": message,
        "session_id": session_id,
        "approval_mode": approval_mode,
        "thinking_mode": thinking_mode,
        "force_user_id": force_user_id,
        "tool_scope": tool_scope,
        "provider_override": provider_override,
        "model_override": model_override,
        "local_tool_exec": local_tool_exec,
        "surface": surface,
        # Opgavens id foelger med ind i den INDRE koersel (14/10-2026). Uden
        # den journalfoerer den sig under sit eget id, og afregningen kan ikke
        # se at den hoerer til opgaven — se `start_visible_run`s docstring.
        "recovery_task_id": recovery_task_id,
    }
    if research_mode:
        from core.services.research_orchestrator import research_enabled, stream_research_run
        legacy_iter = stream_research_run(
            original_query=original_message,
            visible_run_id=run_id,
            **visible_args,
        ) if research_enabled() else None
    else:
        legacy_iter = None
    if legacy_iter is None:
        from core.services.visible_runs import start_visible_run
        # Kun når den er sat: research-stien tager ikke parameteren.
        legacy_iter = start_visible_run(
            **visible_args, **({"origin": origin} if origin else {}),
            **({"consent_text": consent_text} if consent_text is not None else {}))
    terminal_origin = None
    verified_producer = ""
    try:
        from core.services.flade_render_ack_state import enabled as _render_enabled
        from core.services.visible_stream_gate_wrapper import verified_stream_run
        verified_producer = verified_stream_run(legacy_iter, session_id=sid, principal=str(force_user_id or ''))
        if verified_producer and _render_enabled():
            from core.services.flade_terminal_provenance import origin as _make_terminal_origin, register_detached
            terminal_origin = _make_terminal_origin(run_id, sid, object(), producer_run=verified_producer)
            register_detached(terminal_origin)
    except Exception:
        terminal_origin = None  # Unknown producer must never mint terminal evidence.
    from core.services.plan_mode import (
        session_plan_mode as _session_plan_mode,
        wrap_stream as _plan_wrap_stream,
    )
    # Recovery/auto-continuation har ingen klient-request at læse flaget fra.
    # I den vej er den persistente sessionsværdi sandheden; databasefejl
    # lukker konservativt for mutationer frem for at genvinde skriveadgang.
    _plan_enabled = (
        _session_plan_mode(sid, fail_closed=True)
        if plan_mode is None else bool(plan_mode)
    )
    legacy_iter = _plan_wrap_stream(legacy_iter, enabled=_plan_enabled)

    # Ny tur: den forrige turs udfald maa ikke kunne arves (auto_continuation).
    # Fejler rydningen, arves udfaldet og en fortsættelse kan fyre oven på en NY
    # brugerbesked — derfor logges fejlen; turen maa ikke vaelte af den.
    try:
        from core.services.auto_continuation import glem_session_udfald
        glem_session_udfald(sid)
    except Exception as _exc:
        logger.warning("detached-run: kunne ikke rydde udfalds-tilstand for %s: %s",
                       sid[:24], _exc)
    # Og i tilstands-hjernen: den forrige turs «færdig»/«fejlede» er ikke
    # længere nyheden, når der tales videre i samtalen. Samme regel: fejlen
    # bærer forrige turs dom ind i den nye tur, så den logges.
    try:
        from core.runtime.opmaerksomhed import glem_session
        glem_session(sid)
    except Exception as _exc:
        logger.warning("detached-run: kunne ikke rydde tilstands-hjernen for %s: %s",
                       sid[:24], _exc)

    def _in_thread() -> None:
        import asyncio as _asyncio

        loop = _asyncio.new_event_loop()
        lease_stop = threading.Event()
        # 14/10-2026: fødsels-vagten. Et run der annonceres uden at blive født
        # stod åbent i minutter og holdt klienten i 503/404. `birth` sættes af
        # den første frame; udebliver den, lukker vagten runnet og frigiver
        # klienten i stedet for at lade den polle et run der ikke findes.
        birth = threading.Event()
        watchdog_stop = threading.Event()
        try:
            from core.services.in_flight_runs import current_owner as _co
            _owner = _co()
        except Exception:
            _owner = ""
        threading.Thread(
            target=_foedselsvagt,
            kwargs={
                "run_id": run_id, "sid": sid, "task_id": recovery_task_id,
                "generation": recovery_generation, "owner": _owner,
                "birth": birth, "stop": watchdog_stop,
            },
            name="jarvis-birth-watchdog", daemon=True,
        ).start()
        if recovery_task_id:
            threading.Thread(
                target=_hold_recovery_lease,
                args=(recovery_task_id, recovery_generation, _owner, lease_stop),
                name="jarvis-recovery-lease", daemon=True,
            ).start()

        async def _consume() -> None:
            gen = translate_to_v2(
                legacy_iter,
                run_id=run_id,
                model=eff_model,
                provider=eff_provider,
                lane=lane,
                session_id=sid,
                origin=origin,
                ping_interval_s=5.0,
                **({'terminal_origin': terminal_origin} if terminal_origin else {}),
            )
            aliaseret = False
            # Kørslens EGET id (ikke wrapperens). Det er dét id udfaldet
            # skrives under i `visible_runs`, og dermed det der kan spørges om
            # turen faktisk blev færdig.
            indre_run_id = ""
            try:
                async for frame in gen:
                    try:
                        rel.append(run_id, frame)
                    except Exception:
                        pass
                    # FØRSTE FRAME = RUNNET ER FØDT. Fødsels-vagten venter på
                    # netop dette signal og lukker runnet hvis det udebliver.
                    birth.set()
                    # Runnets eget id kommer i system_event(kind=run) — det er
                    # det id klienten genoptager med. Se run_event_log._ALIASER.
                    if not aliaseret and '"run"' in frame and "system_event" in frame:
                        eget = rel.run_id_fra_ramme(frame)
                        # EJERSKAB FOER ALIAS (ChatGPT's fjerde indvending,
                        # 14/10-2026). Stod aliaseringen her ukritisk, gjorde
                        # en fremmed ramme sig selv til «vores» — og saa ville
                        # ejerskabs-tjekket ved afregningen vaere CIRKULAERT:
                        # det ville bekraefte et alias som rammen selv havde
                        # sat. En ramme der beviseligt er fremmed maa derfor
                        # ikke faa lov at binde vores stream.
                        if eget and rel.ramme_ejerskab(eget, run_id) == rel.EJERSKAB_FOREIGN:
                            logger.warning(
                                "detached-run: ramme med FREMMED id %s afvist — "
                                "binder ikke alias for %s", eget, run_id,
                            )
                        elif eget:
                            rel.alias(eget, run_id)
                            indre_run_id = eget
                            aliaseret = True
                            # Gør parret VARIGT (29/11-2026). `rel.alias` lever
                            # kun i denne proces' hukommelse, så en korrelation
                            # mellem `svar_tempo_maalinger` (nøglet på wrapperen)
                            # og `visible_runs`/cache-telemetrien (nøglet på det
                            # indre id) måtte ellers gættes på tidsafstand.
                            # Samme gren som ejerskabs-tjekket godkendte, så et
                            # fremmed id aldrig kan skrive sig ind i parret.
                            try:
                                from core.runtime import db_run_alias as _alias_db
                                _alias_db.gem_alias(run_id, eget)
                            except Exception:
                                logger.warning(
                                    "detached-run: kunne ikke gemme alias %s -> %s",
                                    run_id, eget, exc_info=True,
                                )
            finally:
                try:
                    await gen.aclose()  # -> _stream_visible_run finally -> unregister
                except Exception:  # lukning er best-effort — terminalen haandteres nedenfor
                    pass
                # Fail closed: intet herunder (afregning, mark_done, push) må
                # ske, før en tilbageholdt terminal faktisk er gemt.
                rel.wait_for_terminal_commit(run_id)
                # ── OPGAVEN LUKKES NÅR FORTSÆTTELSEN ER FÆRDIG ────────────
                # Målt 17/9-2026 i produktionen: den samme opgave blev
                # genoptaget TRE gange — 21:48:12, 21:50:13, 21:52:14 — og hver
                # gang svarede Jarvis færdigt på det samme spørgsmål. Afstanden
                # var præcis lejemålets 120 sekunder, og dét var hele
                # forklaringen: `recovery_task_id` blev kun LOGGET. Kravet stod
                # som «running» i journalen, ingen lukkede det, lejemålet
                # udløb, og opgaven var forfalden igen. Tre betalte ture på ét
                # spørgsmål.
                #
                # Kun når turen FAKTISK blev terminal. Fejlede fortsættelsen,
                # skal opgaven blive liggende og tages igen — det er
                # genoptagelsens hele formål.
                if recovery_task_id:
                    try:
                        _afregn_genoptaget_run(
                            recovery_task_id, indre_run_id or run_id,
                            generation=recovery_generation,
                            # Vores EGET log-id: det eneste der afgør om et
                            # indre id er vores run eller en anden samtales.
                            wrapper_run_id=run_id,
                        )
                    except Exception:
                        logger.warning("kunne ikke lukke opgave %s", recovery_task_id,
                                       exc_info=True)
                # Ryd den globale active-visible-run-singleton for DENNE session.
                # Den detached-sti er nu single-flight via run_event_log
                # (claim_or_create), men start_visible_run's gamle globale slot
                # bliver IKKE ryddet pålideligt: translate_to_v2 breaker på 'done'
                # uden at udtømme legacy_iter, så _stream_visible_run's finally
                # (unregister) aldrig kører — slottet bliver hængende "active".
                # Næste besked inden for 120s ramte så den gamle midway-nudge-
                # interception (nudge_system_enabled defaulter True) → _midway_ack
                # → TOM stream → desktop "Forbindelse afbrudt" (rod-årsag fundet
                # 2026-06-19). Single-flight garanterer at intet andet run for
                # sessionen er aktivt når dette run er done → sikkert at rydde.
                try:
                    from core.services.visible_runs import (
                        _get_active_visible_run_state,
                        _set_active_visible_run,
                    )
                    _st = _get_active_visible_run_state() or {}
                    if str(_st.get("session_id") or "") == sid:
                        _set_active_visible_run({})
                except Exception:
                    pass
                # Frigiv først sessionen EFTER kravet er afregnet. Ellers kan
                # dispatcheren se et udløbet krav og intet aktivt run i vinduet
                # herimellem og starte samme betalte fortsættelse igen.
                try:
                    rel.mark_done(run_id)
                except Exception:
                    pass
                # visible_runs afregner det INDRE run i den durable journal
                # foer terminal SSE. Kun recovery-dispatcheren maa starte en
                # fortsaettelse. En ekstra sti her brugte wrapperens ydre id;
                # ved journalfejl startede den direkte og koebte en tur mere,
                # mens dispatcheren senere genoptog den oprindelige opgave.
                try:
                    from core.services.push_dispatcher import on_run_done
                    on_run_done(run_id)
                except Exception:
                    pass
                # Tilstands-hjernen: et svar ingen så til ende er «færdig — se
                # svaret»; en tur der fejlede er «noget gik galt». Samme grace
                # og samme «så nogen det?»-tjek som pushet ovenfor.
                try:
                    from core.runtime.opmaerksomhed import noter_afsluttet
                    noter_afsluttet(run_id, indre_run_id, sid)
                except Exception:
                    logger.warning("opmaerksomhed: kunne ikke notere %s", run_id, exc_info=True)
                try:
                    rel.prune()
                except Exception:
                    pass

        try:
            loop.run_until_complete(_consume())
        except BaseException:
            # DEN TAVSE SLUGER (Bjoern 13/9-2026). Her loeber HELE svaret. Foer
            # stod der `except Exception: mark_done()` og ikke ét ord mere — saa
            # naar noget gik galt herinde, fik brugeren 200 OK, en valgt udbyder,
            # et run-id, og derefter absolut stilhed. Ingen fejl, intet svar,
            # ingen raekke i visible_runs. Eneste udvej var at skrive «Forsæt» og
            # slaa terningen igen; maalt 24 gange paa ét doegn.
            #
            # `BaseException`, ikke `Exception`: en CancelledError herinde er
            # netop den slags der forsvandt sporloest.
            logger.exception(
                "detached-run KRAKKEDE run_id=%s session=%s — svaret naaede aldrig brugeren",
                run_id, sid,
            )
            # Og saa skal klienten VIDE det. Uden en terminal frame bliver
            # telefonen staaende i «arbejder» til den giver op af sig selv.
            try:
                rel.append(run_id, rel.synthetic_terminal_frame(
                    run_id, sid, reason="detached_run_crashed"))
            except Exception:
                logger.warning("kunne ikke sende terminal-frame for %s", run_id)
            try:
                rel.mark_done(run_id)
            except Exception:
                logger.warning("kunne ikke markere %s som done", run_id)
        finally:
            lease_stop.set()
            watchdog_stop.set()
            loop.close()

    from core.services.ptc_owner_presence import bind_producer
    _ctx = recovery_ctx if recovery_ctx is not None else _ctxvars.copy_context()
    _ctx.run(bind_producer, sid, force_user_id, verified_producer if (
        tool_scope == "code" and not local_tool_exec and not research_mode
        and not recovery_task_id and origin in ("", "interactive")
    ) else "")
    threading.Thread(target=lambda: _ctx.run(_in_thread), name="jarvis-user-run", daemon=True).start()
    return run_id


_AFSLUTTEDE_RUN_STATUS = frozenset({
    "completed", "failed", "cancelled", "interrupted",
})


def _har_aktiv_recovery_forpligtelse(run_id: str) -> bool:
    """Vil recovery-journalen stadig genoptage dette run?

    ``recovering`` i ``visible_runs`` er IKKE i sig selv et afsluttet run: rækken
    siger at runnet skrev et udfald der KAN genoptages, og journalen i
    ``in_flight_runs`` bærer forpligtelsen. Er forpligtelsen der stadig (status
    ``recovering``/``running`` og genoptagelses-budgettet ikke brugt op), må en
    ny besked ikke lukke loggen og starte et konkurrerende run — det ville tabe
    genoptagelsen og kunne udføre allerede kørte værktøjskald igen.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    try:
        from core.services.in_flight_runs import _genoptagelse_opbrugt, get_record

        rec = get_record(rid)
    except Exception:  # kan journalen ikke læses, antager vi forpligtelsen består
        return True
    if not rec:
        return False
    if str(rec.get("status") or "") not in {"recovering", "running"}:
        return False
    return not _genoptagelse_opbrugt(rec)


def _runnet_er_afsluttet(run_id: str) -> bool:
    """Er runnet faktisk afsluttet — ikke bare uden en aktiv stream?

    Tre tilstande skelnes, fordi de kræver hver sin handling:

    * **Afsluttet run** (``completed``/``failed``/``cancelled``/``interrupted``):
      terminalt udfald gemt, intet at genoptage → en ny besked skal have sit EGET
      run.
    * **Aktiv recovery-forpligtelse** (``recovering`` med levende post i
      ``in_flight_runs``): arbejdet er IKKE færdigt — genoptagelsen venter. En ny
      besked må ikke lukke loggen; den skal leveres til det eksisterende arbejde.
    * **Afsluttet stream uden forpligtelse** (``recovering`` hvor journalen er
      væk, opgivet eller budgettet brugt op): reelt afsluttet → frisk run.

    Returnerer ``False`` når rækken ikke kan læses: en læsefejl må ikke give et
    konkurrerende run.
    """
    rid = str(run_id or "").strip()
    if not rid:
        return False
    try:
        from core.runtime.db import connect

        with connect() as conn:
            row = conn.execute(
                "SELECT status FROM visible_runs WHERE run_id = ?", (rid,)
            ).fetchone()
    except Exception:  # kan vi ikke se rækken, antager vi den lever (uændret adfærd)
        return False
    if not row:
        return False
    status = str(row[0] or "").strip().lower()
    if status in _AFSLUTTEDE_RUN_STATUS:
        return True
    if status == "recovering":
        return not _har_aktiv_recovery_forpligtelse(rid)
    return False


class DeliveryRejected(Exception):
    """Neither live steering nor the durable queue accepted a persisted message."""


def start_or_attach_user_run(
    *,
    message: str,
    session_id: str,
    nudge_enabled: bool = True,
    reject_unaccepted: bool = False,
    **kw,
) -> tuple[str, bool]:
    """Single-flight pr. session for server-autoritative runs.

    Jarvis' visible-run-motor er single-flight pr. session (active-run-singleton
    + nudge-interception). To SAMTIDIGE detached runs i samme session klobber
    hinandens slot → begge fejler (det første run = 0 frames, bliver aldrig done;
    verificeret rod-årsag 2026-06-19). run_event_log er den pålidelige autoritet
    fordi ``create()`` er synkron og registrerer FØR det ~14s prompt-assembly —
    modsat active-run-slotten der først sættes sent og derfor har et race-vindue.

    Hvis sessionen allerede har et LIVE detached run: spawn IKKE et nyt. Injicér
    beskeden som high-importance nudge (så Jarvis ser den når den kørende tur
    fortsætter) og returnér det kørende run_id — klienten abonnerer da på det
    igangværende svar. Ellers start et frisk run.

    Returnerer ``(run_id, attached)`` hvor ``attached`` er True hvis vi hægtede os
    på et eksisterende run i stedet for at starte et nyt.
    """
    import core.services.run_event_log as rel

    sid = (session_id or "").strip()
    if bool(kw.get("research_mode")):
        try:
            from core.services.research_store import active_for_session, add_steer
            active = active_for_session(sid)
            if active:
                add_steer(str(active["id"]), message)
                if str(active.get("tier") or "") == "orchestrated":
                    nudge_enabled = False
        except Exception:  # research-store er en berigelse: fejl maa ikke vaelte turen
            pass
    # En AEGTE brugerbesked nulstiller kaeden og markerer at han er paa
    # tasterne. Fortsaettelser gaar uden om denne funktion (de kalder
    # start_user_run_detached direkte), saa de taeller ikke med her.
    # Fejler markeringen, staar kaeden u-nulstillet og en fortsaettelse kan fyre
    # oven paa brugerens nye besked — derfor logges fejlen, den sluges ikke.
    try:
        from core.services.auto_continuation import noter_brugerbesked
        noter_brugerbesked(sid)
    except Exception as _exc:
        logger.warning("detached-run: kunne ikke notere brugerbesked for %s: %s",
                       sid[:24], _exc)
    # ATOMISK claim (rod-fix mod rapid-resend-race): find-eller-opret under laas.
    claimed, is_new = rel.claim_or_create(sid)
    if not is_new and _runnet_er_afsluttet(claimed):
        # Run-loggen stod stadig aaben for et run der ER afsluttet (terminalt
        # udfald gemt, eller `recovering` uden aktiv genoptagelses-forpligtelse).
        # En ny besked maa ikke steer'es ind i en doed koe og faa tom leverance:
        # luk loggen og tag et friskt run. Er forpligtelsen derimod AKTIV, er
        # `_runnet_er_afsluttet` False, og beskeden leveres til det eksisterende
        # arbejde — ikke til et konkurrerende run.
        try:
            rel.mark_done(claimed)
        except Exception:
            logger.warning("kunne ikke lukke afsluttet run %s", claimed[:24],
                           exc_info=True)
        claimed, is_new = rel.claim_or_create(sid, exclude={claimed})
    if not is_new:
        # STYR, i stedet for kun at sige det til side (opgave 5). Turen kører
        # stadig, og brugerens nye besked hører til DEN opgave. Kan den ikke
        # leveres — fx fordi segmentet netop er ved at dø — lægges den i
        # opgavens durable kø, så fortsættelsen får den med.
        try:
            from core.services.visible_runs import append_visible_run_steer
            leveret = bool(append_visible_run_steer(claimed, (message or "").strip()))
        except Exception:  # steer-stien er best-effort; den durable kø er næste forsøg
            leveret = False
        if not leveret:
            try:
                from core.services.in_flight_runs import queue_steer
                leveret = bool(queue_steer(claimed, (message or "").strip()))
            except Exception:
                leveret = False
                logger.warning("kunne ikke koe brugerens besked for %s", claimed,
                               exc_info=True)
        if not leveret:
            # Hverken steer eller den durable kø tog imod beskeden. Den ligger
            # allerede persisteret i chat_messages, saa den er ikke tabt — men
            # vi maa IKKE starte et konkurrerende run for at "redde" den:
            # single-flight, lease og genoptagelses-forpligtelsen ejer den
            # beslutning. Log og lad det koerende arbejde tage den.
            logger.warning(
                "detached-run: beskeden kunne ikke leveres til %s (steer og "
                "durable kø afvist) — den ligger i chat_messages; intet "
                "konkurrerende run startes",
                claimed[:24],
            )
            # `attached=True` lover at beskeden blev accepteret eller kølagt.
            # Begge veje afviste den, så det løfte kan ikke holdes: returnér
            # False så klienten ser en ikke-leverance i stedet for tavs succes.
            if reject_unaccepted:
                raise DeliveryRejected(claimed)
            return claimed, False
        if nudge_enabled:
            try:
                from core.services.outbound_nudges import push_nudge
                push_nudge(
                    source="user_midway_followup",
                    kind="other",
                    message=(message or "").strip(),
                    importance="high",
                    parent_session_id=sid,
                    # Korrelér nudgen til det LIVE run vi hægtede os på. Før refererede
                    # dette en udefineret `existing` → NameError slugt af bare-except →
                    # nudgen mistede sin parent-reference. `claimed` er run_id'et
                    # claim_or_create returnerede (det kørende run).
                    parent_message_id=claimed,
                )
            except Exception:  # nudgen er en ekstra kanal; beskeden ligger persisteret
                pass
        return claimed, True

    run_id = start_user_run_detached(message=message, session_id=session_id, run_id=claimed, **kw)
    return run_id, False
