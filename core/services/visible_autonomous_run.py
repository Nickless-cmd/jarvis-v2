"""Autonome (heartbeat-startede) synlige runs: starter og observation.

Boy Scout-udskillelse (2026-10-07) fra ``core/services/visible_runs.py`` (7.539 linjer): den naermeste
sammenhaengende enhed ved aendringen i ``_stream_visible_run`` - starteren af et autonomt run
(``start_autonomous_run``) og dets udfaldsobservation (``_observe_autonomous_run``). Koden er uaendret bortset fra
at navne der bor i ``visible_runs`` (``VisibleRun``, ``event_bus``, ``load_settings``, ``_stream_visible_run``,
``get_last_visible_run_outcome``) slaas op paa ``visible_runs`` ved KALDET, saa monkeypatches paa det modul
(``monkeypatch.setattr(visible_runs, "load_settings", ...)``) virker som foer. ``visible_runs`` re-eksporterer
begge symboler under de gamle navne.
"""
from __future__ import annotations

import logging
from typing import Callable
from uuid import uuid4

import core.services.visible_runs as _vr  # noqa: E402  (cirkulaer-sikkert: kun brugt ved kald)

logger = logging.getLogger(__name__)


def _trust_for_session(session_id: str) -> bool:
    """Samtalens tilladelses-niveau — fail-closed til `ask`.

    Samme læsning som `autonomous_stream_run._trust_for_session`. To
    run-oprettelser må ikke kunne svare forskelligt om hvad en vækning arver.
    """
    try:
        from core.services.session_permission import trust_for_session

        return bool(trust_for_session(session_id))
    except Exception:  # noqa: BLE001 — en læsefejl må ikke åbne adgang
        logger.debug("kunne ikke læse permissions for %s", session_id, exc_info=True)
        return False


def _trust_for_autonomous(session_id: str) -> bool:
    """Arv for et AUTONOMT run — en silo låner ejerens niveau (9/11-2026).

    Se `session_permission.trust_for_autonomous`: en `auto-*`-silo er født
    `ask` og har ingen bruger bag sig, så dens eget svar er meningsløst.
    Fail-closed til `ask`.
    """
    try:
        from core.services.session_permission import trust_for_autonomous

        return bool(trust_for_autonomous(session_id))
    except Exception:  # noqa: BLE001 — en læsefejl må ikke åbne adgang
        logger.debug("kunne ikke læse autonom-permissions for %s",
                     session_id, exc_info=True)
        return False


def _samtalens_model(session_id: str, provider: str, model: str) -> tuple[str, str]:
    """Samtalens valgte model hvis den findes OG er et gyldigt par; ellers `provider/model`.

    Parret valideres som alle andre modeller her (`model_pair_resolver.resolve_safe`):
    en død eller ukendt pin må ikke kile vækningen fast, så den falder tilbage til den
    billige lane i stedet for at fejle. Kaster aldrig.
    """
    try:
        from core.services.session_model_pin import choice_for_conversation

        valgt = choice_for_conversation(session_id)
        if valgt is None:
            return provider, model
        from core.services.model_pair_resolver import resolve_safe

        p, m, problem = resolve_safe(valgt[0], valgt[1])
        if problem:
            logger.warning("samtalens model %s/%s kan ikke bruges (%s) — vækningen "
                           "bruger baggrundsmodellen", valgt[0], valgt[1], problem)
            return provider, model
        logger.info("autonomt run i %s bruger samtalens model %s/%s",
                    str(session_id)[:28], p, m)
        return p, m
    except Exception:  # noqa: BLE001 — et modelvalg må aldrig kunne vælte en vækning
        logger.warning("samtalens model kunne ikke afgøres — bruger baggrundsmodellen",
                       exc_info=True)
        return provider, model


def _observe_autonomous_run(*, run, session_id: str, outcome: str,
                            frames: int = 0, error: str = "") -> None:
    """#10 (Phase A): gør autonome runs (dream/idle/proaktiv) synlige som ENHED i Den
    Intelligente Central. Før fangede INGEN cluster en autonom run der fejlede/loopede/brændte
    tokens — ingen trace, ingen flag. Nu observe pr. run-udfald. Self-safe. Phase B/C (gradering
    + akkumuleret deterministisk læring pr. run-type) er den adaptive del — bygges bevidst senere."""
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "autonomous", "nerve": "autonomous_run",
            "run_id": getattr(run, "run_id", ""), "session_id": str(session_id or ""),
            "provider": getattr(run, "provider", ""), "model": getattr(run, "model", ""),
            "outcome": outcome, "frames": int(frames or 0),
            "error": str(error or "")[:160],
        })
    except Exception:
        pass
    # Selv-awareness: Jarvis er ellers BLIND for sine egne autonome runs medmindre
    # han aktivt leder. Drop en nudge i brønden (→ outbound_nudges → hans prompt-
    # awareness) så han bliver bevidst når et run slutter — hvad det gjorde, status,
    # fejl-id (run_id) og en review-invitation. Fejl/afbrud ALTID; completed kun når
    # der faktisk skete noget (frames>0), så trivielle ticks ikke oversvømmer brønden.
    # Redesign 4. sep 2026: "run færdig" er TELEMETRI (event + Central), ikke en
    # besked til Bjørn — 89 % af brøndens 506 nudges/uge var denne linje, 0 blev
    # sendt. Kun fejl/afbrud bliver en proaktiv kandidat (medium → digest når
    # Bjørn har været væk), leveret af proactivity_bridge.
    try:
        _focus = (f"routine:{getattr(run, 'task_id', '') or getattr(run, 'run_id', '')}"
                  if str(getattr(run, "origin", "") or "").lower() == "routine"
                  else str(getattr(run, "user_message", "") or "")[:160])
        _rid = str(getattr(run, "run_id", "") or "")
        try:
            from core.eventbus.bus import event_bus as _eb_ar
            _eb_ar.publish("runtime.autonomous_run_finished", {
                "run_id": _rid, "outcome": str(outcome or ""), "frames": int(frames or 0),
                "error": str(error or "")[:200], "focus": _focus,
            })
        except Exception:
            pass
        if outcome == "failed":
            _msg = (f"Autonom run ✗ FEJLET [err_id={_rid}]: {_focus} — "
                    f"{str(error or 'ukendt fejl')[:120]} — reviewe?")
        elif outcome in ("interrupted", "looped", "burned"):
            _msg = f"Autonom run ⏸ {outcome} [id={_rid}]: {_focus} — reviewe?"
        else:
            _msg = ""
        if _msg:
            from core.services.proactive_candidates import add_candidate
            add_candidate(source="autonomous_run", kind="autonomous_run_failure",
                          text=_msg, priority="medium")
    except Exception:
        pass
    # #3 supervision: vurdér runnet (korrelér + fang løgn/loop/forbindelsesfejl) + flag.
    try:
        from core.services.autonomous_supervisor import supervise
        supervise(getattr(run, "run_id", ""), outcome, error=str(error or ""))
    except Exception:
        pass


def _session_ejer_tilladt(session_id: str, force_user_id: str = "") -> bool:
    """False kun naar sessionens STEMPLEDE ejer er en anden end runets ejer.

    Laeser `chat_sessions.owner_user_id` direkte (ikke `is_owner_session`).
    Alt tvivlsomt slipper igennem: ukendt session, tom/'system'-ejer, silo.
    Alias-bevidst sammenligning (`ejerstempel_tilhoerer_bruger`), saa ejerens
    egne id-formater ikke afvises.
    """
    sid = str(session_id or "").strip()
    if not sid:
        return True
    try:
        from core.services.autonomous_sessions import is_system_session

        if is_system_session(sid) or sid.startswith("plugin-"):
            return True
        from core.runtime import db_core

        with db_core.connect() as conn:
            row = conn.execute(
                "SELECT owner_user_id FROM chat_sessions WHERE session_id=?",
                (sid,),
            ).fetchone()
        if not row:
            return True
        session_owner = str(row[0] or "").strip()
        if not session_owner or session_owner == "system":
            return True
        run_owner = str(force_user_id or "").strip()
        if not run_owner:
            from core.identity.owner_resolver import owner_user_id as _owner_id

            run_owner = str(_owner_id() or "").strip()
        if not run_owner:
            return True
        from core.identity.session_access import ejerstempel_tilhoerer_bruger

        if ejerstempel_tilhoerer_bruger(session_owner, run_owner):
            return True
        logger.warning(
            "autonomt run afvist: session=%s ejes af %s, runets ejer er %s",
            sid, session_owner, run_owner,
        )
        return False
    except Exception:  # noqa: BLE001 — tjekket maa aldrig vaelte en kalder
        logger.debug("ejer-tjek fejlede for %s — slipper igennem", sid, exc_info=True)
        return True


def start_autonomous_run(message: str, session_id: str | None = None, follow: bool = False,
                         origin: str | None = None, task_id: str = "",
                         max_tool_calls: int = 0, max_seconds: float = 0.0,
                         tool_scope: str = "", force_user_id: str = "",
                         permission_session: str = "",
                         started_callback: Callable[..., None] | None = None,
                         completion_callback: Callable[..., None] | None = None,
                         required_admission: Callable[..., bool] | None = None) -> bool:
    """Trigger an autonomous (heartbeat-initiated) visible run in a background thread.

    The run executes the visible model with tools available, persists results to
    the given session (or the dedicated autonomous session), and auto-denies any
    tool that requires user approval (no user is present). Fire-and-forget.

    follow=True: publicér runnets v2-SSE-frames til run_follow-bufferen, så
    jarvis-desk kan token-streame dem live via /chat/sessions/{id}/follow (i
    stedet for at "dumpe" beskeden ind når den er færdig). Bruges af
    operator_wakeup_fired (kører i api-processen → samme proces som follow-
    endpointet → in-memory buffer virker).

    Returnerer ``True`` naar runnet blev FOEDT, og ``False`` naar det blev
    afvist (run-guarden, gut-gaten). Kaldere der ignorerer svaret er upaavirkede
    — men den der SKAL vide det (indbakke-vaekkeren) kan nu rulle sit spor
    tilbage i stedet for at tro at et afvist run kører (14/10-2026).
    """
    import threading

    from core.services.routine_trigger_adapters import (
        SYSTEM_PRODUCERS,
        UnmigratedRoutineSource,
        cutover_allows,
        enqueue_system,
    )
    managed_origin = str(origin or "").strip()
    if required_admission is None and managed_origin in SYSTEM_PRODUCERS and cutover_allows("system", managed_origin):
        enqueue_system(
            managed_origin,
            f"legacy-call-{uuid4().hex}",
            trigger_inputs={"prompt": str(message or "")},
        )
        return True
    if required_admission is None and managed_origin in {"scheduled", "recurring"} and (
        cutover_allows(managed_origin, str(task_id or ""))
    ):
        raise UnmigratedRoutineSource(
            "scheduled and recurring cutover requires the structured source id"
        )

    # Rotér pr. oprindelse+dag (2026-07-06): et autonomt run uden eksplicit session
    # lander IKKE længere i den ene udødelige "Autonomous"-silo (8373 beskeder, kontekst-
    # fejl, usynlig), men i en afgrænset, kategoriseret `auto-{origin}-{dato}`-session.
    # Eksplicit session_id (discord/telegram/continuation) vinder altid — uændret.
    try:
        from core.services.autonomous_sessions import normalize_origin
        _origin = normalize_origin(origin)
    except Exception:
        _origin = "autonomous"
    if not (session_id or "").strip():
        try:
            from core.services.autonomous_sessions import resolve_autonomous_session
            resolved_session = resolve_autonomous_session(_origin)
        except Exception:
            # fail-safe: hvis rotationen svigter, brug et dato-stemplet fallback frem for
            # at genoplive den udødelige silo.
            from core.services.chat_sessions import create_chat_session
            from core.services.session_owner import intern_ejer
            resolved_session = create_chat_session(title="Autonomous", ejer=intern_ejer())["id"]
    else:
        resolved_session = session_id.strip()

    # En vaekning i en code-samtale skal beholde samtalens scope. De fleste
    # autonome kaldere kender kun session-id'et og sender derfor tomt scope;
    # foer betoed det, at foerste pas arvede ``code`` fra konteksten, mens
    # agent-loopet laeste runnets tomme felt og aabnede hele kataloget.
    tool_scope = str(tool_scope or "").strip().lower()
    if not tool_scope:
        try:
            from core.services.chat_sessions import session_kind
            if str(session_kind(resolved_session) or "").strip().lower() == "code":
                tool_scope = "code"
        except Exception as exc:  # En ukendt/legacy-session bevarer tomt scope.
            logger.debug("kunne ikke udlede autonomt tool-scope: %s", exc)

    # EJER-TJEK (12/11-2026): et autonomt run maa ikke skrive i en ANDEN
    # brugers stemplede samtale. Slipper igennem: ukendt session, tom/'system'-
    # ejer (legacy), system-silo. Afviser med False (aldrig exception).
    if not _session_ejer_tilladt(resolved_session, force_user_id):
        return False

    # FÆLLES CROSS-PROCES-VAGT (13/10-2026). Se `core/services/run_guard.py`.
    #
    # Kilden er den DELTE journal, ikke run-loggen. Daemonerne kører i
    # jarvis-runtime (8011) og Bjørns tur i jarvis-api (8080), så en lokal log
    # kan ikke se den anden — og uden dette startede et wakeup sit EGET run
    # oveni hans tur. Målt 13/10-2026: to runs `running` i samme session med 31
    # sekunders mellemrum. Kilden tages RÅ: `normalize_origin` kollapser
    # ukendte navne til "autonomous", og så ville «inbox» og et vilkårligt
    # autonomt run blive uskelnelige.
    try:
        from core.services.run_guard import blokeringsgrund

        _vagt = blokeringsgrund(str(origin or ""), resolved_session)
    except Exception:  # noqa: BLE001 — self-safe: kan vagten ikke laeses, starter runnet
        _vagt = ""
    if _vagt:
        logger.info(
            "autonomt run afvist af run-guarden: %s (session=%s origin=%s) — "
            "forpligtelsen bliver i indbakken til sessionen er ledig",
            _vagt, resolved_session[:24], origin,
        )
        # 14/10-2026: log-linjen LOVEDE noget koden ikke gjorde. Målt: nul nye
        # `inbox_items` i vinduet. Nu lægges forpligtelsen faktisk i indbakken,
        # bundet til den samtale den hørte til — så vækkeren kan vække DEN når
        # sessionen er ledig, og posten står i prompten indtil da.
        #
        # MEN IKKE FOR EN VÆKNING (19/10-2026). Kilden ligger ALLEREDE i
        # indbakken og bliver løftet igen ved næste idle-runde — så en
        # parkering skriver en DUBLET der beskriver at løfte den første.
        # Målt i drift: fire sådanne poster på fem dage (2996, 3325, 4097,
        # 4601), alle med `oprettende_run_id=''` → `verificeret_ejer='ukendt'`
        # → `kraever_handling=0`. `kandidater()` kræver `jarvis`, så posten
        # kan hverken gate eller løftes: en død post der lover handling for
        # evigt. Gaten påvirkes ikke — det er støj, ikke et sikkerhedshul.
        #
        # `wakeup` har samme form: en self-wakeup er booket og fyrer igen af
        # sig selv, så dens prompt skal heller ikke kopieres ind i indbakken.
        # En `recurring`/`scheduled`-fyring er derimod ÉN aflevering — den
        # ville gå tabt uden parkeringen, og den parkeres derfor som før.
        _raa_origin = str(origin or "").strip().lower()
        if _raa_origin in {"inbox", "wakeup"}:
            logger.info(
                "visible_autonomous_run: afvist %s-vaekning parkeres IKKE — "
                "kilden ligger allerede i indbakken og loeftes igen",
                _raa_origin,
            )
            return False
        try:
            from core.services.run_guard import parker_forpligtelse

            parker_forpligtelse(
                origin=str(origin or ""),
                session_id=resolved_session,
                beskrivelse=str(message or "")[:400],
            )
        except Exception:  # noqa: BLE001 — self-safe: en post maa ikke vaelte starteren
            logger.debug("visible_autonomous_run: kunne ikke parkere forpligtelsen",
                         exc_info=True)
        return False

    # Spec D / D1-konsument (første ægte autoritet): når Centralen EJER agendaen (flag ON), kommer et
    # retningsløst autonomt runs RETNING fra Centralens valgte næste-intention — Jarvis handler på SIN
    # EGEN dagsorden, ikke en generisk check-in. Fylder KUN tomrummet (eksplicit besked vinder altid).
    # Default OFF → uændret. Self-safe.
    if not (message or "").strip():
        try:
            from core.services.central_agenda import authoritative_next_intention
            _intent = authoritative_next_intention()
            if _intent and _intent.get("text"):
                message = str(_intent["text"])
        except Exception:
            pass

    settings = _vr.load_settings()
    # Bjørn-regel (2026-07-16): den BETALTE deepseek.com-API er KUN til visible lane.
    # Autonome/baggrunds-runs kører på baggrunds-modellen (default ollama/
    # deepseek-v4.1-flash:cloud). resolve_autonomous_model honorerer stadig lært præference
    # + eksplorations-armen OVENPÅ baggrunds-basen, men hard-guarder mod at lande på den
    # betalte deepseek-provider (lukkede også HTTP-400 ':cloud'-tag-til-deepseek.com-lækken).
    from core.services.central_router_adapt import resolve_autonomous_model as _resolve_auto
    _auto_provider, _auto_model = _resolve_auto(
        autonomous_provider=settings.autonomous_model_provider,
        autonomous_model=settings.autonomous_model_name)
    # SAMTALENS MODEL (12/11-2026). Lander runnet i en rigtig samtale, svarer det med
    # den model brugeren valgte dér — ikke baggrundsmodellen. `auto-*`-siloer
    # (heartbeat, drømme, rutiner) bliver på den billige lane. Se
    # `session_model_pin.choice_for_conversation`.
    _auto_provider, _auto_model = _samtalens_model(
        resolved_session, _auto_provider, _auto_model)

    # MODEL-PARRET SKAL OGSAA TJEKKES HER (10/9-2026). `resolve_safe` blev
    # bygget da `ollama/glm-5.2` viste sig at give 162 tomme svar ud af 162 —
    # men den blev kun koblet paa `start_visible_run`. Den AUTONOME sti gik
    # udenom, og det er praecis dér de tomme koersler kom fra. Fundet fordi
    # afregnings-skyggen blev ved med at melde uenighed paa netop det par.
    #
    # Forskellen fra den synlige sti: her er der INGEN at vise en fejl til.
    # Kan parret ikke afgoeres, beholdes det oprindelige og det siges hoejt —
    # at afvise ville lukke autonomt arbejde helt ned paa en tvivl.
    try:
        from core.services.model_pair_resolver import resolve_safe as _resolve_par
        _p2, _m2, _problem = _resolve_par(_auto_provider, _auto_model)
        if _problem:
            logger.warning("autonomt model-par uafklaret (%s/%s): %s — beholder "
                           "parret", _auto_provider, _auto_model, _problem)
        else:
            if (_p2, _m2) != (_auto_provider, _auto_model):
                logger.info("autonomt model-par oversat: %s/%s -> %s/%s",
                            _auto_provider, _auto_model, _p2, _m2)
            _auto_provider, _auto_model = _p2, _m2
    except Exception:
        logger.warning("autonomt model-par-tjek fejlede — lader parret gaa",
                       exc_info=True)
    # PRE-FLIGHT GUT-GATE (12/10-2026). Gaten lå før på `runtime.autonomous_run_started` — et
    # event der fyrer EFTER runnet er begyndt, så den kunne aldrig stoppe noget. Her er
    # beslutningspunktet: bliver runnet afvist, fødes det ikke, og der publiceres intet
    # started-event. Fail-open: kan gaten ikke kaldes, starter runnet som før.
    try:
        from core.services.gut_engine import preflight_allows
    except Exception:  # gaten er rådgivende — kan den ikke importeres, starter runnet
        preflight_allows = None  # type: ignore[assignment]
    if preflight_allows is not None and not preflight_allows(message):
        logger.info("autonomt run stoppet af gut-gaten (pre-flight): %s",
                    (message or "")[:80])
        return False

    # EJEREN PAA RUN-OBJEKTET (8/11-2026). `force_user_id` er tom for alle
    # autonome producenter — heartbeat, dream, recurring, wakeup kalder alle
    # uden den. Ejeren blev bundet i ContextVar nedenfor, men det sker EFTER
    # dette objekt og naar derfor aldrig `run.user_id` eller journalen.
    #
    # Maalt konsekvens: `in_flight_runs` skrev `force_user_id: ""` for hvert
    # autonomt run, og `verificeret_jarvis_run` afviser netop den form («er
    # den tom, er der intet bevis»). Derfor kunne en autonom koersel aldrig
    # laegge sin rapport i ownerens indbakke — den blev afvist hver gang.
    #
    # Bindingen hoerer her og ikke hos hver kalder: naeste oprindelse ville
    # ellers mangle den igen. En EKSPLICIT vaerdi vinder altid, saa et run
    # discord_gateway har bundet til Michelle forbliver hendes.
    if not str(force_user_id or "").strip():
        try:
            from core.identity.owner_resolver import owner_user_id as _owner_id

            force_user_id = str(_owner_id() or "").strip()
        except Exception:  # noqa: BLE001 — uden ejer falder vi tilbage til tom,
            # som er den gamle adfaerd: runnet koerer, men kan ikke rapportere.
            logger.warning("autonomt run: kunne ikke afgoere ejeren — "
                           "rapporten kan ikke leveres", exc_info=True)

    run = _vr.VisibleRun(
        run_id=f"autonomous-{uuid4().hex}",
        lane=settings.primary_model_lane,
        provider=_auto_provider,
        model=_auto_model,
        user_message=(message or "").strip() or "Autonomous heartbeat check-in",
        session_id=resolved_session,
        autonomous=True,
        # PERMISSIONS-ARVEN (21/10-2026). Se `autonomous_stream_run`: samme
        # læsning af samtalens niveau, samme grund. To run-oprettelser må ikke
        # kunne svare forskelligt om hvad en vækning arver.
        # A routine's persisted permission policy wins over a session's
        # interactive "trust" toggle.  A wakeup is still unattended.
        #
        # SILO-ARVEN (9/11-2026): `_trust_for_autonomous` læser ejerens
        # app-samtale når dette run lander i en `auto-*`-silo. Uden den stod
        # hver indbakke-vækning og hver heartbeat i `ask` (siloen fødes sådan)
        # og rejste et kort Bjørn ikke sad og svarede på — selv om hans egen
        # samtale stod på `trust`. `routine` er undtaget som før: dens
        # vedvarende policy vinder over samtalens kontakt-flag.
        trust_all=(
            False if str(origin or "").strip().lower() == "routine"
            else (
                # TILLADELSEN KOMMER FRA KILDEN (12/11-2026). Samme regel som i
                # `autonomous_stream_run`: en vækning lander i en `auto-*`-silo,
                # men blev BOOKET i en samtale — og det er den samtales niveau
                # brugeren satte. `inbox_idle_waker` har båret
                # `permission_session` hele vejen gennem indbakken lige siden
                # 11/11-2026, men parameteren fandtes ikke her: hvert kald
                # kastede TypeError, blev fanget som «kunne ikke starte run»,
                # og posten blev rullet tilbage og ventede for evigt.
                _trust_for_session(_pk)
                if (_pk := str(permission_session or "").strip())
                else _trust_for_autonomous(resolved_session)
            )
        ),
        user_id=str(force_user_id or ""),
        # Rå oprindelse, ikke den normaliserede: rutine-fence'en og
        # run_identity_scope sammenligner med den rå værdi («routine»), og
        # `normalize_origin` kollapser ukendte navne til «autonomous» — så
        # first-pass-pumpen satte en forkert origin og blev afvist.
        origin=str(origin or "").strip().lower(),
        tool_scope=tool_scope,
    )
    # Inbox admission is a mandatory pre-start fence, distinct from optional
    # observability. Persist the exact allocated run before any run registration,
    # event/relay publication or worker start. Existing callers omit this hook.
    if required_admission is not None:
        try:
            if required_admission(visible_run_id=run.run_id, session_id=resolved_session) is not True:
                return False
        except Exception:
            logger.warning('required autonomous admission failed', exc_info=True)
            return False
    from core.services.routine_visible_fence import resolve_start_fence

    # Selection comes from the durable admitted binding, never the mutable origin.
    # On failure after admission the exact claim and routine run are parked inside.
    routine_fence, fence_reject = resolve_start_fence(
        visible_run_id=run.run_id, session_id=resolved_session,
        owner_user_id=run.user_id, task_id=str(task_id or ""), origin=str(origin or ""),
    )
    if fence_reject:
        logger.warning(
            "autonomt rutine-run parkeret: manglende/ugyldig rutine-fence (run=%s task=%s)",
            run.run_id, task_id,
        )
        return False
    if started_callback is not None:
        try:
            started_callback(visible_run_id=run.run_id, session_id=resolved_session)
        except Exception:
            # Observability must not become a second run gate after pre-flight
            # has accepted the work. Reconciliation still runs at completion.
            logger.warning("autonom started-callback fejlede", exc_info=True)
    # KAEDE-STEMPLET (14/10-2026). Foer stemplede kun `detached_run` — og kun
    # genoptagelses-dispatcheren gaar den vej. Enhver anden producent der tog
    # en forpligtelse op (living_executive, wakeup_dispatcher, inbox_idle_waker)
    # gav derfor en FRISK post paa forsoeg 0, og loftet paa tre kunne pr.
    # konstruktion ikke naas. Stemplet skrives her — synkront, FOER traaden
    # kalder `mark_started`, som arver tallet fra posten paa samme run_id.
    #
    # OPRINDELSEN er med (14/10-2026, ChatGPT's indvending): en samtale er ikke
    # en forpligtelse. `recurring`, `scheduled`, `dream`, `heartbeat` og
    # `session_spawn` starter alle et FRISKT arbejde — gav de samtalens kaede
    # videre, delte to uafhaengige opgaver identitet. Den RAA origin sendes (ikke
    # `_origin`): `normalize_origin` kollapser ukendte navne til "autonomous", og
    # saa ville "inbox" vaere uskelnelig fra et vilkaarligt autonomt run.
    try:
        from core.services.in_flight_runs import stempl_aktiv_kaede

        stempl_aktiv_kaede(run_id=run.run_id, session_id=resolved_session,
                           origin=str(origin or ""), task_id=task_id)
    except Exception:  # noqa: BLE001 — self-safe: et manglende stempel maa ikke dræbe runnet
        logger.debug("kunne ikke stemple kaeden paa %s", run.run_id, exc_info=True)
    from core.services.autonomous_frame_relay import AutonomousFrameRelay

    frame_relay = AutonomousFrameRelay(
        run_id=run.run_id,
        session_id=resolved_session,
        legacy_follow=follow,
    )
    # Registrér synkront før worker-tråden: reconnect må kunne finde runnet fra
    # det øjeblik starteren vender tilbage, også før første model-frame findes.
    frame_relay.register()
    _focus = (
        f"routine:{task_id or run.run_id}"
        if str(origin or "").strip().lower() == "routine"
        else run.user_message[:200]
    )
    _vr.event_bus.publish(
        "runtime.autonomous_run_started",
        {
            "run_id": run.run_id,
            "session_id": resolved_session,
            "provider": run.provider,
            "model": run.model,
            "focus": _focus,
            "origin": _origin or "autonomous",
            # run_closure_gate bruger dette til at skelne autonome nat-runs
            # (ingen bruger til stede) fra synlige chats — auto-commit af
            # efterladte ændringer må KUN ske når ingen sidder og kigger.
            "autonomous": bool(run.autonomous),
        },
    )
    # Lag 2 — gør den autonome historie synlig for Centralen (og dermed Jarvis' egen
    # proprioception + Central-CLI). Egress-frit: kun oprindelse + liveness, intet indhold.
    try:
        from core.services.central_core import central as _central_auto
        _central_auto().observe({
            "cluster": "autonomous", "nerve": "autonomous_history",
            "kind": "run_started", "origin": _origin or "autonomous",
            "session_id": resolved_session, "run_id": run.run_id,
        })
    except Exception:
        pass

    def _in_thread() -> None:
        import asyncio as _asyncio

        loop = _asyncio.new_event_loop()
        try:
            from core.services.run_autonomy_context import set_autonomous_budget
            set_autonomous_budget(
                max_tool_calls=max_tool_calls,
                max_seconds=max_seconds,
            )
        except Exception:  # budget setup failure is logged and the run still reports its outcome
            logger.warning("autonomt run-budget kunne ikke saettes", exc_info=True)
        from contextlib import nullcontext
        from core.services.routine_visible_fence import activate_visible_routine_fence

        consumed_frames = 0
        failed = False
        failure_error = ""
        fence_ctx = (
            activate_visible_routine_fence(routine_fence)
            if routine_fence is not None
            else nullcontext()
        )
        try:
            with fence_ctx:
                async def _consume() -> None:
                    nonlocal consumed_frames
                    from core.services.visible_runs_sse_v2 import translate_to_v2

                    stream_kwargs = {}
                    if force_user_id:
                        stream_kwargs["force_user_id"] = str(force_user_id)
                    if tool_scope:
                        stream_kwargs["tool_scope"] = str(tool_scope)
                    generator = translate_to_v2(
                        _vr._stream_visible_run(run, **stream_kwargs),
                        run_id=run.run_id, model=run.model, provider=run.provider,
                        lane=run.lane, session_id=resolved_session,
                        # Rå origin, ikke den normaliserede: klienten skal kunne se
                        # at turen er fremmed, uanset hvilket navn kilden har.
                        origin=str(origin or ""),
                        ping_interval_s=10.0,
                    )
                    try:
                        async for frame in generator:
                            consumed_frames += 1
                            frame_relay.publish(frame)
                    finally:
                        try:
                            await generator.aclose()
                        except Exception:  # closing an already-failed async generator is best effort
                            pass

                loop.run_until_complete(_consume())
        except Exception as exc:
            failed = True
            failure_error = str(exc)
            _vr.event_bus.publish(
                "runtime.autonomous_run_failed",
                {
                    "run_id": run.run_id,
                    "session_id": resolved_session,
                    "provider": run.provider,
                    "model": run.model,
                    "focus": _focus,
                    "error": str(exc)[:500],
                    "consumed_frames": consumed_frames,
                },
            )
            # Every unattended run failure gets a durable attention address.
            # The summary is intentionally content-free: provider/tool errors
            # can contain paths, prompts or credentials.  Detailed evidence
            # remains in the run record referenced by run_id.
            try:
                from core.services.background_attention import report_background_outcome

                report_background_outcome(
                    source_kind=_origin or "autonomous-run",
                    source_id=task_id or run.run_id,
                    run_id=run.run_id,
                    session_id=resolved_session,
                    status="failed",
                    severity="high",
                    summary=(
                        f"Autonom kørsel {run.run_id[:12]} fejlede "
                        f"({type(exc).__name__})."
                    ),
                    evidence_ref=f"run:{run.run_id}",
                    suggested_next_step="Læs run-sporet og afgør om opgaven skal genforsøges.",
                    requires_attention=True,
                    safe_to_continue=False,
                )
            except Exception:  # attention reporting must not mask the original run failure
                logger.warning("autonom fejl kunne ikke projiceres til indbakken", exc_info=True)
            _observe_autonomous_run(run=run, session_id=resolved_session,
                                    outcome="failed", frames=consumed_frames, error=str(exc))
        finally:
            frame_relay.finish()
            callback_outcome = "failed" if failed else "completed"
            if not failed:
                outcome = _vr.get_last_visible_run_outcome() or {}
                interrupted = (
                    str(outcome.get("run_id") or "") == run.run_id
                    and str(outcome.get("status") or "") == "interrupted"
                )
                if interrupted:
                    callback_outcome = "interrupted"
                    _vr.event_bus.publish(
                        "runtime.autonomous_run_interrupted",
                        {
                            "run_id": run.run_id,
                            "session_id": resolved_session,
                            "provider": run.provider,
                            "model": run.model,
                            "focus": _focus,
                            "error": str(outcome.get("error") or "")[:500],
                            "consumed_frames": consumed_frames,
                        },
                    )
                    _observe_autonomous_run(run=run, session_id=resolved_session,
                                            outcome="interrupted", frames=consumed_frames,
                                            error=str(outcome.get("error") or ""))
                    if completion_callback is not None:
                        try:
                            completion_callback(
                                outcome=callback_outcome,
                                visible_run_id=run.run_id,
                                session_id=resolved_session,
                                error=str(outcome.get("error") or ""),
                            )
                        except Exception:
                            logger.warning("autonom completion-callback fejlede", exc_info=True)
                    loop.close()
                    return
                _vr.event_bus.publish(
                    "runtime.autonomous_run_completed",
                    {
                        "run_id": run.run_id,
                        "session_id": resolved_session,
                        "provider": run.provider,
                        "model": run.model,
                        "focus": _focus,
                        "consumed_frames": consumed_frames,
                        # run_closure_gate: samme flag som started-eventen —
                        # se kommentar der.
                        "autonomous": bool(run.autonomous),
                        # ORIGIN BAERES I EVENTET (15/10-2026). Forhen laeste
                        # gate'en `aktuel_origin()` — en PROCES-GLOBAL der
                        # overskrives naar naeste run starter. To samtidige
                        # runs i samme proces kunne derfor bytte origin, og
                        # en gren der vaelger paa den kunne tage fejl.
                        # Vaerdien findes allerede her i scope (`_origin`,
                        # normaliseret linje 130) og bæres nu med — samme raa
                        # kontrakt som started-eventet nedenfor.
                        "origin": _origin or "autonomous",
                        # TASK-ID BAERES MED (15/10-2026). Et recurring-run
                        # kommer fra en OPGAVE, og opgaven — ikke runnet — ved
                        # om svaret skylder nogen et svar (`inbox_on_complete`).
                        # Uden id'et kunne closure-gaten kun gaette ud fra
                        # fokus-teksten, og en omskrevet opgave ville falde ud.
                        "task_id": task_id,
                    },
                )
                _observe_autonomous_run(run=run, session_id=resolved_session,
                                        outcome="completed", frames=consumed_frames)
            if completion_callback is not None:
                try:
                    completion_callback(
                        outcome=callback_outcome,
                        visible_run_id=run.run_id,
                        session_id=resolved_session,
                        error=failure_error,
                    )
                except Exception:
                    logger.warning("autonom completion-callback fejlede", exc_info=True)
            loop.close()

    # EJEREN BINDES HVIS INGEN ER BUNDET (24/9-2026).
    #
    # Kopieringen nedenfor er korrekt — den har altid virket. Problemet var at
    # der intet var at kopiere: `dreaming_session` fyrer fra sin egen daemon-
    # traad uden nogen bundet identitet, og saa skrives turens beskeder med tom
    # `user_id`. Sessionslisten kan kun vise en session hvis mindst én besked
    # baerer den spoergendes id (privatlivs-vaernet mod at se andres samtaler),
    # saa de sessioner var usynlige for Bjoern. For evigt.
    #
    # Maalt paa CT105 24/9-2026:
    #
    #     auto-recurring-   8859 beskeder   user_id = 1246415163603816499  <- ses
    #     auto-dream-       3468 beskeder   user_id = tom                  <- ses ikke
    #     auto-heartbeat-   2287 beskeder   user_id = tom                  <- ses ikke
    #     auto-wakeup-      2779 beskeder   user_id = tom                  <- ses ikke
    #
    # `auto-recurring` er den eneste der virker, og kun fordi `scheduled_tasks`
    # selv binder `user_context` foer den fyrer. Derfor hoerer bindingen HER, i
    # den faelles tragt, og ikke hos hver kalder — ellers mangler den naeste
    # oprindelse den igen.
    #
    # `bind_context_if_unset` roerer ikke en eksplicit binding, saa et run
    # discord_gateway har bundet til Michelle forbliver hendes.
    _ejer_token = None
    try:
        from core.identity.owner_resolver import owner_user_id
        from core.identity.workspace_context import bind_context_if_unset
        _ejer = owner_user_id()
        if _ejer:
            # Session-id og rolle bindes sammen med ejeren (23/12-2026): uden
            # dem kunne en system-silo som `auto-heartbeat-*` ikke laese sin
            # egen indbakke — `capture_authenticated_scope` kraever bade et
            # session-scope OG en autentificeret rolle. Wakeup-flowet satte
            # dem allerede (`inbox_idle_waker`); heartbeat gjorde ikke.
            _rolle = ""
            try:
                from core.runtime import db as _db
                from core.services.inbox_binding import canonical_owner
                _principal = _db.get_user_row(canonical_owner(_ejer))
                _rolle = str((_principal or {}).get("role") or "")
            except Exception:
                _rolle = ""
            _ejer_token = bind_context_if_unset(
                user_id=_ejer, session_id=resolved_session, role=_rolle,
            )
    except Exception:
        logger.warning("autonomt run: kunne ikke binde ejeren — turen bliver "
                       "usynlig i sessionslisten", exc_info=True)

    # Propagate ContextVars (workspace_name, user_id) into the new thread.
    # threading.Thread does NOT inherit context by default — without this
    # all downstream code would see default workspace regardless of what
    # discord_gateway bound. This is the pivot for multi-user to work.
    import contextvars as _ctxvars
    _ctx = _ctxvars.copy_context()
    # Kopien er taget; kalderens egen kontekst maa ikke baere bindingen videre.
    if _ejer_token is not None:
        try:
            from core.identity.workspace_context import reset_context
            reset_context(_ejer_token)
        except Exception:
            logger.warning("kunne ikke rulle ejer-bindingen tilbage", exc_info=True)
    threading.Thread(
        target=lambda: _ctx.run(_in_thread),
        name="jarvis-autonomous-run",
        daemon=True,
    ).start()
    return True
