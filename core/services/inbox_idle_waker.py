"""One automatic user-turn boundary: verified exact-home inbox admissions.

Source adapters own booking/origin evidence. Durable claims/version epochs
fence starts and completion; ambiguous starts stay reserved for reconciliation.
Interactive sends and technical same-run recovery do not enter this boundary.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

#: Hvor mange poster én runde må vække. Ti åbne poster må ikke blive ti runs.
MAKS_PR_RUNDE = 2

#: Mærket der skrives i `sidste_vaekning_tur` når vækkeren har fyret.
#: Bevidst et FAST navn og ikke et run-id: det er vækkeren der har handlet,
#: og sporet skal kunne læses som netop det.
_VAEKKET_AF = "inbox-idle-waker"


def _wakeup_records() -> dict[str, dict[str, Any]]:
    """Fyrede, sprangte vækninger — nøglet på `wakeup_id`.

    Self-safe: kan kilden ikke læses, svarer vi TOMT. En vækning vi ikke
    kunne læse må ikke blive et run på et gæt — og et tomt svar betyder
    «ingen at løfte», ikke «løft alt».
    """
    try:
        from core.services import self_wakeup

        return {str(r.get("wakeup_id") or ""): r
                for r in self_wakeup.ventende_efter_skip()}
    except Exception as exc:  # noqa: BLE001
        logger.debug("inbox_idle_waker: kunne ikke laese sprangte vaekninger: %s", exc)
        return {}


def _er_moden(post: dict[str, Any], *, vaekninger: dict[str, dict[str, Any]]) -> bool:
    """Er en dispatchbar post MODEN — melder kilden selv at den er klar?

    Dette led er hele forskellen mellem «findes» og «skal køre». En væknings
    indbakke-post oprettes ved BOOKINGEN, ikke ved fyringen. Uden en
    modenheds-test ville vækkeren starte et run for en vækning der først fyrer
    i morgen — og den ville gøre det hver eneste poll-runde.
    """
    kildetype = str(post.get("kildetype") or "")
    if kildetype == "wakeup":
        return str(post.get("kilde_id") or "") in vaekninger
    # `ci_alarm` (15/10-2026): en CI-fejl er moden i det øjeblik den skrives —
    # den er ikke booket til en fremtidig fyring som en wakeup. Uden dette led
    # laa `kan_dispatch` alene til grund, men `_er_moden` sagde nej, og alarmen
    # ventede alligevel. Maalt: Bjørn sad i en aaben session og fik intet
    # signal da desk-release 0.6.237 fejlede.
    if kildetype in ("ci_alarm", "vaekning"):
        return True
    # `recurring` (19/10-2026): HELE todelingen af rutiner ligger her.
    #
    # Posten findes allerede når den når hit — `run_closure_gate` skrev den da
    # runnet sluttede. Spørgsmålet er kun om den må VÆKKE, og svaret er nej
    # medmindre opgaven er en SESSION-rutine. En baggrunds-rutine rapporterer
    # til indbakken og venter til nogen kigger; den må ikke trænge ind i en
    # samtale den ikke hører til. Det er præcis Bjørns valg ved oprettelsen.
    #
    # Er opgaven ukendt eller slettet, svarer `er_session_rutine` False, og
    # posten bliver liggende synlig uden at vække. Det er den rigtige retning:
    # en post vi ikke kan redegøre for må ikke starte et run.
    if kildetype == "recurring":
        from core.services.recurring_tasks import er_session_rutine

        task_id = _task_id_fra_kilde(str(post.get("kilde_id") or ""))
        return bool(task_id) and er_session_rutine(task_id)
    # `nexus` (3/12-2026): en besked fra en ekstern principal er moden i det
    # øjeblik den er gemt — der er intet ur at vente på.
    #
    # Men «moden» er ikke «vigtig». Vurderingen læses fra `nexus_attention`, så
    # vækkeren og indbakken deler ÉN definition: kun `high`/`critical` prioritet
    # eller et spørgsmål/blokeret fund vækker. Uden den port ville hver
    # probe-kvittering og hvert selvtest-svar starte et run, og så var
    # vækningen blevet støj jeg lærte at ignorere.
    #
    # Kan beskeden ikke slås op, svarer `maa_vaekke` nej — en vækning på et gæt
    # starter et run der ikke kan redegøre for hvorfor det kører.
    if kildetype == "nexus":
        from core.services.nexus_attention import maa_vaekke

        return maa_vaekke(str(post.get("kilde_id") or ""))
    return False


#: `run_closure_gate` skriver `kilde_id` som `recurring-{task_id}-{run_id}`.
#: Task-id'er er `rec-` plus hex (målt på alle 13 levende). Run-id'er kan være
#: `autonomous-…`, `visible-…` eller `run_…`, så vi kan ikke bare splitte på
#: den sidste bindestreg — vi skal have fat i opgave-delen forrest.
_TASK_ID_RE = re.compile(r"^recurring-(rec-[0-9A-Za-z]+)-")


def _task_id_fra_kilde(kilde_id: str) -> str:
    """Udtræk opgave-id'et fra en recurring-posts `kilde_id`.

    Ukendt form → tom streng. Kalleren behandler det som «kan ikke redegøres
    for» og vækker ikke. Et gæt her ville vække et run på en post vi ikke
    forstår.
    """
    m = _TASK_ID_RE.match(str(kilde_id or "").strip())
    return m.group(1) if m else ""


def kandidater(bruger_id: str) -> list[dict[str, Any]]:
    """Åbne, gatende poster for brugeren — dem der må starte et run.

    Samme regel som `inbox_gate.evaluer_inbox_mutation` bruger for hvem der må
    gate: `kraever_handling` OG en verificeret ejer. `ukendt` og `huset` kan
    aldrig gate, og må derfor heller ikke vække.

    «Har jeg allerede vækket?» læses i `sidste_vaekning_tur` — vækkerens EGET
    felt. Den må ikke læse `sidste_paamindelse_tur`: gaten skriver sit run-id
    der når den nægter en mutation, og så ville enhver post der havde fået bare
    én gate-påmindelse blive permanent usynlig her. Det var målt i drift.
    """
    from core.runtime import db_inbox
    from core.services.inbox_state import kan_dispatch

    bruger_id = str(bruger_id or "").strip()
    if not bruger_id:
        return []
    poster = db_inbox.liste(bruger_id=bruger_id, kun_aabne=True)
    vaekninger: dict[str, dict[str, Any]] | None = None
    ud: list[dict[str, Any]] = []
    for p in poster:
        if str(p.get("sidste_vaekning_tur") or "").strip():
            continue
        # Ejerskabet afgør om posten må GATE — ikke om den må VÆKKE.
        #
        # Målt 3/12-2026: dette tjek stod FØR alle grene og krævede
        # `EJER_JARVIS`. En nexus-post bærer `ejer=ukendt`, fordi afsenderen er
        # en ekstern principal — så beskeden blev filtreret væk her, før den
        # dispatchbare gren nedenfor blev nået. Claudes `priority: high`-fund lå
        # i indbakken og ventede på et tilfælde, mens Bjørn måtte fortælle mig
        # at den var ankommet.
        #
        # Nu gælder kravet kun den gatende vej (`kraever_handling`): kun noget
        # jeg selv har lovet må standse mit arbejde. Den dispatchbare vej har
        # sin egen dobbelte port — `kan_dispatch` + `_er_moden` — og dér er
        # ejerskabet ikke det afgørende spørgsmål.
        # En wakeup-post findes allerede fra BOOKINGEN og kan som frisk,
        # verificeret Jarvis-post baere `kraever_handling=1`. Det generelle
        # opgaveflag maa derfor aldrig faa lov at omgaa kildens ur: efter en
        # genstart er samtalen idle, og polleren ville ellers loefte posten
        # straks, selv om dens `fire_at` stadig ligger i fremtiden.
        #
        # Kilden er autoritativ for wakeup-modenhed uanset postens flag. Andre
        # gatende typer (fx `afvist_run`) bevarer den generelle vej nedenfor.
        if str(p.get("kildetype") or "") == "wakeup":
            if vaekninger is None:
                vaekninger = _wakeup_records()
            if _er_moden(p, vaekninger=vaekninger):
                ud.append(p)
            continue
        if p.get("kraever_handling"):
            if str(p.get("verificeret_ejer") or "") == db_inbox.EJER_JARVIS:
                ud.append(p)
            continue
        # Den TREDJE klasse. Kilde-læsningen er DOVEN med vilje: en post der
        # ikke er dispatchbar må ikke koste et opslag i en anden kilde.
        if not kan_dispatch(p.get("kildetype")):
            continue
        # Ejer-tjekket gælder fortsat for ALLE kildetyper undtagen `nexus`.
        #
        # Målt 3/12-2026, da jeg først fjernede det globalt: `husets` og
        # `ukendt`-poster begyndte at vække runs, og
        # `test_kun_gatende_poster_vaekker` fangede det. Beskyttelsen er ægte —
        # en post der ikke er min må ikke starte et run.
        #
        # `nexus` er den ene legitime undtagelse: dér ER `ejer=ukendt` den
        # korrekte tilstand, fordi afsenderen er en ekstern principal og ikke
        # mig. Den kan ikke blive `EJER_JARVIS`, og et krav om det ville derfor
        # betyde at ingen ekstern besked nogensinde kunne vække mig.
        if (str(p.get("kildetype") or "") != "nexus"
                and str(p.get("verificeret_ejer") or "") != db_inbox.EJER_JARVIS):
            continue
        if vaekninger is None:
            vaekninger = _wakeup_records()
        if _er_moden(p, vaekninger=vaekninger):
            ud.append(p)
    return ud


def _noget_koerer() -> bool:
    """Kører der et run lige nu? Sensorfejl blokerer konservativt en vækning.

    Guarden er `wakeup_dispatcher._active_turn_blocks`, som tjekker BÅDE et
    levende run i sessionen (via run-loggen) OG karantænen efter Bjørns seneste
    besked. Den er genbrugt frem for kopieret: to definitioner af «nogen taler
    nu» driver fra hinanden, og så bliver det ene filter stille virkningsløst.
    """
    try:
        from core.identity.owner_resolver import resolve_owner_target_session

        session = resolve_owner_target_session() or ""
        return _session_er_aktiv(session)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_idle_waker: kunne ikke afgoere aktiv-tilstand: %s", exc)
        return True


def _session_er_aktiv(session_id: str) -> bool:
    """Tjek den konkrete målsamtale, ikke kun ejerens aktuelle standardsession.

    En inbox-post kan bære sin egen session.  Preflight-tjekket brugte tidligere
    ejerens resolver før posten var valgt; derefter kunne ``_maal_session`` pege
    på en anden, netop aktiv samtale.  Sådan landede wake-4b2bdb004f midt i en
    synlig tur 3/11-2026.  Sensorfejl er konservativt en blokering her.
    """
    if not str(session_id or "").strip():
        return True
    try:
        from core.services.wakeup_dispatcher import _active_turn_blocks

        # KUN et levende run (Bjørn 12/11-2026). Tidskarantænerne efter hans og
        # min sidste besked kaldte en rolig samtale «aktiv» og holdt en vækning
        # tilbage i minutter uden at nogen skrev eller noget kørte.
        return bool(_active_turn_blocks(str(session_id), karantaene=False))
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "inbox_idle_waker: kunne ikke afgoere maal-sessionens aktivitet: %s",
            exc,
        )
        return True


#: Hvor længe en post må vente på en ledig samtale, før den KRÆVES læst.
#: Bjørn 12/11-2026: «hvis du er aktiv lægge den markeret i inbox og forlange
#: du læser den». Uden denne grænse stod en fyrede vækning hvis run ikke kunne
#: startes som `kraever_handling=0` — hverken kørt eller krævet.
KRAEV_ALDER_MIN = 5


def _alder_minutter(
    post: dict[str, Any], *, nu: "datetime | None" = None,
) -> float | None:
    """Hvor længe posten har været AKTUEL — ikke hvor længe rækken har eksisteret.

    En vækning får sin indbakke-række ved BOOKINGEN, så `created_at` kan være
    timer ældre end det øjeblik hun fyrer. Måler vi på den, ville hver planlagt
    vækning være «gammel» i samme sekund hun fyrer og blive krævet med det
    samme — også når samtalen blev fri igen om ti sekunder. For en vækning
    tælles derfor fra `fire_at`; for alle andre kilder fra `created_at`.

    `None` = alderen kan ikke bestemmes (manglende eller ulaesbar tidsstempel).
    Kalderen behandler det som «for ung»: et gæt må ikke gøre en post gatende.
    """
    raa = ""
    if str(post.get("kildetype") or "") == "wakeup":
        rec = _wakeup_records().get(str(post.get("kilde_id") or ""))
        if rec:
            raa = str(rec.get("fire_at") or "")
    if not raa:
        raa = str(post.get("created_at") or "")
    if not raa:
        return None
    try:
        sat = datetime.fromisoformat(raa)
    except (TypeError, ValueError):  # noqa: BLE001 — ukendt alder er et svar, ikke en fejl: et gæt maa ikke goere posten gatende
        return None
    if sat.tzinfo is None:
        sat = sat.replace(tzinfo=UTC)
    return ((nu or datetime.now(UTC)) - sat).total_seconds() / 60.0


#: Kildetyper der kommer fra en EKSTERN principal gennem Nexus.
#:
#: De har ingen adresse når de skrives: en ekstern afsender kender ikke vores
#: samtale-id'er, og posten bærer derfor kun sit `kilde_id`. Uden et hjem
#: ventede de i al evighed — målt 3/12-2026, hvor `_vaek` loggede «har ingen
#: samtale at vække i — venter» for hver nexus-post hvert minut, mens fire
#: beskeder fra GPT og Claude lå ubehandlede.
_EKSTERNE_PEER_KILDER = frozenset({"nexus"})

#: Den faste fælles samtale eksterne principaler vækker i.
#:
#: Bjørn 3/12-2026: «de må kun kunne vække i owner sessioner i code mode,
#: enten i min sidste aktive eller en seperat fælles session hvor du kan
#: vågne når deres beskeder rammer dig». Valget faldt på den SEPARATE: den
#: ligger fast, så en besked altid lander samme sted, og den er aldrig den
#: samtale Bjørn sidder i — så en ekstern besked kan ikke afbryde hans arbejde
#: for at blive læst. Vækker jeg der, kan jeg vurdere beskeden og selv bære
#: den videre til ham hvis den fortjener hans opmærksomhed.
_PEER_FAELLES_SESSION = "chat-nexus-peer"


def _peer_vaek_session() -> str:
    """Den faste fælles samtale — oprettet idempotent, så der ALTID er en modtager.

    Returnerer "" kun hvis samtalen ikke kan sikres; så venter posten som før
    i stedet for at lande et tilfældigt sted.
    """
    try:
        from core.services.chat_sessions import get_or_create_named_session

        return get_or_create_named_session(
            _PEER_FAELLES_SESSION, "Nexus · eksterne principaler"
        )
    except Exception as exc:  # noqa: BLE001 — en fejlet session maa ikke vaelte polleren
        logger.warning(
            "inbox_idle_waker: kunne ikke sikre faelles-session: %s", exc)
        return ""


def _maal_session(post: dict[str, Any]) -> str:
    """Only the verified persisted home. No resolver may substitute a session."""
    from core.services.inbox_binding import decision_for_item
    decision = decision_for_item(post)
    if not decision.allowed or decision.authority.scope.domain == 'system':
        return ''
    return decision.authority.scope.session_id


def _kilde_maa_vaekke_chat(post: dict[str, Any]) -> bool:
    from core.services.inbox_binding import decision_for_item
    decision = decision_for_item(post)
    return bool(decision.allowed and decision.authority.scope.domain == 'chat')


def _exact_terminal_outcome(run_id: str, callback_outcome: str) -> str:
    """The autonomous wrapper can say completed for a cancelled visible run.

    Prefer durable evidence for this exact run, never the latest other run.
    Explicit failure/interruption remains usable without a persisted outcome
    (e.g. failure before streaming). Optimistic completed without exact evidence
    and any failed evidence read must park instead.
    """
    from core.runtime import db
    from core.services import visible_runs
    try:
        with db.connect() as conn:
            row = conn.execute('SELECT status FROM visible_runs WHERE run_id=?', (run_id,)).fetchone()
        if row:
            return str(row['status'] or 'missing')
    except Exception:
        logger.warning('inbox terminal evidence unavailable', exc_info=True)
        return 'outcome_unavailable'
    current = visible_runs.get_last_visible_run_outcome() or {}
    if current.get('run_id') == run_id:
        return str(current.get('status') or 'missing')
    return 'outcome_missing' if callback_outcome == 'completed' else callback_outcome


def _start_run(
    tekst: str,
    *,
    session_id: str,
    user_id: str,
    task_id: str = "",
    permission_session: str = "",
    origin: str = "",
    max_tool_calls: int = 0,
    max_seconds: float = 0.0,
    tool_scope: str = "",
    kilde_id: str = "",
    kildetype: str = "",
    ekstra_kilde_ids: tuple[str, ...] = (),
    afregn: Any = None,
    admission_claim: dict[str, Any] | None = None,
) -> bool | None:
    """Start only a durable claimed occurrence in its verified home.

    False is definite rejection. None/exception is unknown and cannot authorize
    retry. A mandatory pre-start callback persists the allocated run identity.
    Existing permission/mandate and runtime guards still apply after admission.
    """
    from core.runtime import db_inbox_admission as admissions
    from core.services.inbox_binding import decision_for_item
    # No direct/injected caller may bypass a durable canonical claim.
    if not admission_claim or ekstra_kilde_ids:
        return False
    from core.runtime import db_inbox
    durable = db_inbox.hent(bruger_id=user_id, kilde_id=kilde_id)
    if not durable or any(durable.get(key) != admission_claim.get(key) for key in
                          ('claim_token', 'claim_epoch', 'binding_version')):
        return False
    admission_claim = durable
    decision = decision_for_item(admission_claim)
    if not decision.allowed or decision.authority.scope.domain == 'system':
        return False
    scope = decision.authority.scope
    if (session_id, user_id, kilde_id) != (
            scope.session_id, scope.owner_id, admission_claim['kilde_id']):
        return False
    if permission_session not in ('', scope.session_id) or tool_scope not in ('', scope.domain):
        return False
    tekst = _dispatch_tekst(admission_claim)
    if not tekst:
        return False
    permission_session, tool_scope = scope.session_id, scope.domain
    from core.services.background_start_reservation import reserve_background_start
    from core.services.visible_autonomous_run import start_autonomous_run

    # Hold den fælles cross-process reservation gennem både det sidste
    # active-run-tjek og den synkrone registrering i starteren. Dermed kan
    # side-opgave-vækkeren ikke passere samme vindue samtidig. Sensorfejl er
    # en afvisning her; posten får sit vækkespor rullet tilbage af kalderen.
    with reserve_background_start(session_id) as reservation:
        if not reservation.acquired:
            logger.info(
                "inbox_idle_waker: start afvist for %s: %s",
                session_id[:28], reservation.reason,
            )
            return False
        # ARBEJDSRUMMET SKAL MED (11/11-2026). Da `wakeup_dispatcher` blev
        # flyttet herind, fulgte dens `set_context(...)`-kald IKKE med — og
        # `start_autonomous_run` arver blot ContextVars fra den tråd der
        # kalder. Uden dette led kører en vækning booket i Michelles
        # arbejdsrum i Bjørns, og runnet ser den forkerte hukommelse. Fejlen
        # er tavs: runnet starter og svarer som om intet er galt.
        # `workspace_dir()` er husets hybrid-resolver (legacy + SQLite).
        # Fejler den, vækker vi alligevel — men vi LOGGER tabet, så det kan
        # måles frem for at være usynligt.
        from core.identity.workspace_context import set_context, reset_context
        from core.runtime import db
        principal = db.get_user_row(scope.owner_id)
        if not principal or not admissions.start_claim(admission_claim):
            return False
        token = set_context(workspace_name=scope.workspace, user_id=scope.owner_id,
                            role=str(principal.get('role') or ''), channel='app',
                            session_id=scope.session_id)

        def _admit(*, visible_run_id: str, session_id: str, **_: Any) -> bool:
            from core.runtime.db_inbox_source_lifecycle import deliver
            try:
                if not admissions.prepare_accept_claim(admission_claim, run_id=visible_run_id,
                                                        session_id=session_id):
                    return False
                if (deliver(admission_claim, run_id=visible_run_id, event='accepted')
                        and admissions.confirm_accept_claim(admission_claim, run_id=visible_run_id)):
                    return True
            except Exception:
                logger.warning('inbox prestart admission failed', exc_info=True)
            # Source effects may have committed even if their ACK failed. This
            # allocated run never starts; keep its identity for explicit repair.
            admissions.park_prestart_claim(admission_claim, run_id=visible_run_id)
            return False

        def _bind_start(
            *, visible_run_id: str, session_id: str = "", **_: Any,
        ) -> None:
            """Retain inbox delivery observability after mandatory admission.

            Routine lease/run binding belongs solely to its source adapter's
            pre-start transaction; an arbitrary task_id is not that authority.
            """
            for bind_kid in [k for k in (kilde_id, *ekstra_kilde_ids) if str(k or "").strip()]:
                try:
                    from core.runtime import db_inbox

                    db_inbox.noter_leveret_til_run(
                        bruger_id=str(user_id or ""),
                        kilde_id=str(bind_kid),
                        run_id=str(visible_run_id or ""),
                        session_id=str(session_id or ""),
                    )
                except Exception as exc:  # noqa: BLE001 — binding maa aldrig vaelte en vaekning
                    # Ikke tavst: et tabt spor goer kroneloftet blindt, og det
                    # skal kunne maales i loggen i stedet for at vaere usynligt.
                    logger.warning(
                        "inbox_idle_waker: kunne ikke binde posten %s til run: %s",
                        bind_kid, exc,
                    )

        def _afregn_post(
            *, outcome: str, visible_run_id: str = "", error: str = "", **_: Any,
        ) -> None:
            """Kvittér posten når dens run er terminalt (12/11-2026).

            Bjørns krav: enten kvitterer jeg, eller systemet gør det
            automatisk. Uden dette stod en vækning hvis run var færdigt
            tilbage som `fired`/uforbrugt — og `kandidater()` springer poster
            med et vækkespor over, så den kunne hverken rejses igen eller
            lukkes af nogen anden. Den stod fast i visningen for evigt.

            Kun poster med en adresse afregnes. Fejler skrivningen, logges
            det: et run der sluttede er stadig sandt, og et manglende
            kvitteringsforsøg må ikke kunne vælte afslutningen.
            """
            if not str(kilde_id or "").strip():
                return
            outcome = _exact_terminal_outcome(visible_run_id, outcome)
            if outcome == "running":
                # Outcome persistence runs on a separate thread. Keep this
                # claim fenced for afregn_terminale_claims on the next poll.
                return
            if admissions.settle_claim(admission_claim, run_id=visible_run_id, outcome=outcome):
                from core.runtime.db_inbox_source_lifecycle import deliver
                deliver(admission_claim, run_id=visible_run_id, event='terminal')
                if afregn is not None:
                    afregn(outcome=outcome, visible_run_id=visible_run_id, error=error)

        try:
            return start_autonomous_run(
                tekst,
                session_id=session_id,
                # Bevar kildens herkomst; "inbox" er kun fallback for en post
                # skrevet før feltet fandtes.
                origin=str(origin or "").strip() or "inbox",
                force_user_id=str(user_id or ""),
                # Vækningen fortsætter den forpligtelse den blev booket som —
                # ellers starter et løsrevet run uden bånd til opgaven.
                task_id=str(task_id or ""),
                # Adgangsniveauet læses fra den samtale vækningen blev BOOKET
                # i, ikke fra den silo runnet lander i (målt 9/11-2026).
                permission_session=str(permission_session or ""),
                # BINDINGEN (11/11-2026). Er postens `task_id` et rutine-run,
                # skrives det visible run-id paa rutine-raekken med det samme.
                # Afregningen kan dermed laeses som TILSTAND af reconcileren i
                # stedet for at vaere en closure der ikke kan krydse en
                # procesgraense — og uden den requeuede reconcileren et claim
                # hvis run maaske netop lykkedes, saa rutinen koerte IGEN.
                required_admission=_admit,
                started_callback=_bind_start,
                # AFREGNINGEN (12/11-2026): posten kvitteres når runnet er
                # terminalt; afbrudt/ukendt kræver reconciliation. Se `_afregn_post`.
                completion_callback=_afregn_post,
                # BUDGETTET (11/11-2026). Kilden satte et loft da den bookede
                # vækningen; uden at føre det videre kører runnet uden grænse.
                # `0` betyder «intet loft» og sendes derfor kun videre når
                # kilden faktisk satte en grænse.
                **({"max_tool_calls": int(max_tool_calls)}
                   if int(max_tool_calls or 0) > 0 else {}),
                **({"max_seconds": float(max_seconds)}
                   if float(max_seconds or 0.0) > 0 else {}),
                **({"tool_scope": str(tool_scope)}
                   if str(tool_scope or "").strip() else {}),
            )
        finally:
            if token is not None:
                from core.identity.workspace_context import reset_context

                reset_context(token)


def _direktiv(post: dict[str, Any]) -> str:
    kilde_id = str(post.get("kilde_id") or post.get("id") or "")
    kildetype = str(post.get("kildetype") or "")
    beskrivelse = str(post.get("beskrivelse") or "").strip()
    return (
        f"[INBOX VÆKKEDE — {kildetype}/{kilde_id}]\n"
        f"En post i din indbakke kræver handling og har ventet på dig:\n"
        f"{beskrivelse or '(ingen beskrivelse)'}\n\n"
        "UDFØR den nu med dine tools — beskriv den ikke bare. Er den løst, "
        f"så luk den med `inbox_done(id=\"{kilde_id}\")`. Kan den ikke løses "
        "nu, så sig kort hvorfor og lad den stå.\n"
        "RAPPORTÉR KUN hvis der er noget NYT Bjørn skal vide. Er posten "
        "allerede håndteret eller uændret, så luk den og afslut uden at skrive "
        "til ham."
    )


def _dispatch_tekst(post: dict[str, Any]) -> str:
    """Run-direktivet for posten.

    En SPRUNGT vækning bærer sin EGEN tekst: den skal køre med `direktiv_for`
    — den samme instruktion dispatcheren ville have givet. Er kilden væk
    eller ikke læsbar, falder vi tilbage til det generiske direktiv; et run
    med den rigtige post er bedre end intet run.

    HVOR runnet skal køre, er ikke denne funktions sag — det afgør
    `_maal_session` for ALLE poster. Indtil 14/10-2026 blandede de to spørgsmål
    sig her, og kun wakeup-typen fik et svar på det andet.
    """
    # Fixed source adapters may decrypt/build the execution prompt at effect
    # time so sealed routine instructions are never stored in plaintext.
    source_kind = str((post.get("binding") or {}).get("source_kind") or "").strip()
    if source_kind:
        from core.services.inbox_source_adapters import adapter

        mod = adapter(source_kind)
        builder = getattr(mod, "build_execution_prompt", None)
        if callable(builder):
            resolved = builder(post)
            return str(resolved or "").strip()
    if str(post.get("kildetype") or "") == "vaekning":
        tekst = str(post.get("beskrivelse") or "").strip()
        if tekst:
            return tekst
    # En wakeup-post bærer sin afviklingstekst i RECORDET — ikke i postens
    # beskrivelse. Beskrivelsen stammer fra bookingen og kan derfor aldrig
    # bære den dynamiske `[MULIGVIS FORÆLDET]`-blok som `direktiv_for`
    # først danner ved fyring.
    #
    # Målt 16/11-2026: mærkningen blev dannet korrekt og skåret væk igen, fordi
    # `kraever_handling` var 1 — `wakeup` står i `KAN_DISPATCHES_KILDETYPER` men
    # IKKE i `IKKE_GATENDE_KILDETYPER`, så ejerens egen vækning fik
    # `kraever_handling=1` og faldt hele vejen til `_direktiv(post)`.
    #
    # Gating og tekst er to spørgsmål: `kraever_handling` afgør om posten må
    # nægte en mutation, ikke hvad runnet skal læse. Derfor ligger opslaget nu
    # FØR den betingelse.
    if str(post.get("kildetype") or "") == "wakeup":
        rec = _wakeup_records().get(str(post.get("kilde_id") or ""))
        if rec:
            from core.services.self_wakeup import direktiv_for

            return direktiv_for(rec)
    return _direktiv(post)


def _publicer_vaekning_startet(post: dict[str, Any], kilde_id: str) -> None:
    """Udgiv `self_wakeup.dispatched` NÅR runnet er startet — ikke før.

    Eventet hed indtil 12/11-2026 `dispatched` allerede ved afleveringen til
    indbakken (nu `queued`, i `wakeup_dispatcher`). Målt: 18:15:39 vs. et run der
    startede 18:22:20. Her ved vi det faktisk: starteren har ikke afvist.
    Self-safe: observabilitet må ikke kunne vælte polleren.
    """
    # Afkodningen af `vaek-wakeup:<id>` bor i `wake_gateway`, som EJER
    # formatet. Den lå her som en lokal konstant indtil 12/11-2026, hvor den
    # samme afkodning skulle bruges i `inbox_state._luk_kilden` — to steder,
    # ét format, ingen ejer.
    from core.services.wake_gateway import wakeup_id_fra_vaekning

    binding = post.get('binding') or {}
    wakeup_id = (str(binding.get('source_id') or '')
                 if binding.get('source_kind') == 'self_wakeup'
                 else wakeup_id_fra_vaekning(kilde_id))
    if not wakeup_id:
        return
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("self_wakeup.dispatched", {
            "wakeup_id": wakeup_id,
            "kilde_id": kilde_id,
            "session_id": str(post.get("session_id") or ""),
            "origin": str(post.get("origin") or ""),
        })
    except Exception as exc:  # noqa: BLE001
        logger.debug("inbox_idle_waker: kunne ikke udgive dispatched for %s: %s",
                     kilde_id, exc)


def _reconcile_sources(bruger_id: str) -> None:
    try:
        from core.runtime.db_inbox_source_lifecycle import reconcile
        reconcile(bruger_id)
    except Exception:
        logger.warning('inbox_idle_waker: source receipt reconciliation deferred', exc_info=True)
    # Reconcile lost callbacks on every runtime poll, not only after reboot.
    # The existing sweep preserves fresh claims and sessions with a live run.
    try:
        from core.services.inbox_state import afregn_doede_vaekninger

        afregn_doede_vaekninger(bruger_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_idle_waker: wake-claim sweep failed: %s", exc)
    # En tabt settle (fx «database is locked» i completion-callbacket) efterlader
    # posten i `accepted` for altid, og claim_item afviser så enhver ny claim i
    # samme session (session_claimed). Sweepen afregner kun poster hvis run står
    # terminalt i visible_runs.
    try:
        from core.services.inbox_state import afregn_terminale_claims

        afregn_terminale_claims(bruger_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_idle_waker: terminal-claim sweep failed: %s", exc)


def _poll_nexus(owner: str | None = None) -> None:
    """Poll the shared Nexus intake once, even before any owner has a bound item."""
    # Response Completion Gate: genforsøg ulevererede svar, bekræft læsning, promovér køede beslutninger.
    # Genbruger denne poll i stedet for en ny; fejl her må aldrig standse vækningen.
    try:
        from core.services import nexus_response_gate

        nexus_response_gate.reconcile()
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_idle_waker: response-gate reconcile fejlede: %s", exc)
    # NEXUS-VEJEN (4/12-2026): den event-drevne og den periodiske sti deler
    # `nexus_inbox_routine.behandl_ventende` — samme dedup, claim, cooldown og
    # idle-/aktiv-port. Nexus-poster hører derfor ikke til i per-post-loopet.
    try:
        from core.services import nexus_inbox_routine

        nexus_inbox_routine.behandl_ventende(
            bruger_id=owner if owner is not None else nexus_inbox_routine._ejer_bruger(), kilde="event")
    except Exception as exc:  # noqa: BLE001
        logger.warning("inbox_idle_waker: nexus-rutinen fejlede: %s", exc)


def vaek_alle_ejere() -> dict[str, Any]:
    """Væk åbne, bundne poster for ALLE ejere — ikke kun standard-workspacet.

    Medtag også ejere der kun mangler afregning eller gendannelse.
    Hver post skal stadig gennem den normale sessions- og kildekontrol.
    """
    from core.runtime import db_inbox

    _poll_nexus()
    try:
        with db_inbox.connect() as conn:
            db_inbox._ensure_skema(conn)
            rows = conn.execute(
                "SELECT bruger_id FROM inbox_items WHERE binding_version>0 AND ("
                "(status='aaben' AND admission_state IN "
                "('bound','claimed','starting','accepting','accepted','needs_reconcile')) "
                "OR (admitted_run_id!='' AND admission_state='terminal' "
                "AND (source_accepted_ack=0 OR source_terminal_ack=0))) GROUP BY bruger_id "
                "ORDER BY (SELECT MAX(h.sidste_vaekning_at) FROM inbox_items h "
                "WHERE h.bruger_id=inbox_items.bruger_id), MIN(id)"
            ).fetchall()
    except Exception as exc:  # noqa: BLE001 — ejerlisten kan ikke læses → ingen vækning
        logger.warning("inbox_idle_waker: kunne ikke laese ejere: %s", exc)
        return {"status": "ok", "ejere": 0, "vaekket": 0}
    owners = [str(row[0]) for row in rows if str(row[0] or "").strip()]
    # The per-poll budget applies across all owners. Under pressure keep
    # reconciling receipts but let active turns drain before starting more.
    from core.services import runtime_guard
    from core.services import in_flight_runs
    active = sum(r.get("kind") == "autonomous" for r in in_flight_runs.levende_koersler())
    pressure = (runtime_guard.laes_anon_bytes() or 0) >= runtime_guard.MEM_ANON_TAERSKEL
    total = 0
    for owner in owners:
        try:
            budget = 0 if pressure else max(0, MAKS_PR_RUNDE - active - total)
            res = vaek_paa_aabne_poster(bruger_id=owner, _nexus_checked=True, _budget=budget)
            total += int(res.get("vaekket") or 0)
        except Exception as exc:  # noqa: BLE001 — én ejer må ikke stoppe de øvrige
            logger.warning("inbox_idle_waker: owner poll failed: %s", type(exc).__name__)
    return {"status": "ok", "ejere": len(owners), "vaekket": total}


def vaek_paa_aabne_poster(*, bruger_id: str, _nexus_checked: bool = False,
                          _budget: int = MAKS_PR_RUNDE) -> dict[str, Any]:
    """Admit exact-home occurrences independently; unknown occupancy queues."""
    from core.runtime import db_inbox, db_inbox_admission as admissions, db_inbox_alias
    from core.services.inbox_binding import canonical_owner
    try:
        owner = canonical_owner(bruger_id)
        if not owner:
            return {'status': 'ok', 'vaekket': 0, 'aarsag': 'unknown_owner'}
        _reconcile_sources(owner)
        if not _nexus_checked:
            _poll_nexus(owner)
        from core.services.inbox_prestart_recovery import recover
        recover(owner)
        with db_inbox.connect() as conn:
            db_inbox._ensure_skema(conn)
            _ejere = db_inbox_alias.kandidater(owner) or (owner,)
            rows = conn.execute(f"SELECT * FROM inbox_items WHERE bruger_id IN ({','.join('?' for _ in _ejere)}) "
                                "AND status='aaben' AND binding_version>0 "
                                "AND admission_state IN ('bound','claimed') ORDER BY id",
                                _ejere).fetchall()
        posts = [db_inbox._post_fra_raekke(row) for row in rows]
    except Exception:  # self-safe: autoritetsdatabasen kan ikke læses → vækker ingen (authority_unavailable), aldrig et gæt
        return {'status': 'ok', 'vaekket': 0, 'aarsag': 'authority_unavailable'}
    started = 0
    denials = []
    for post in posts:
        if started >= min(_budget, MAKS_PR_RUNDE):
            break
        try:
            session = _maal_session(post)
            if not session:
                continue
            if _session_er_aktiv(session):
                denials.append("session_busy")
                continue
            result = admissions.claim_item(post)
        except Exception as exc:
            logger.warning("inbox wake admission deferred error=%s", type(exc).__name__)
            denials.append("admission_unavailable")
            continue
        if result['status'] != 'ok':
            denials.append(result['reason'])
            continue
        claim = result['claim']
        try:
            accepted = _start_run(
                _dispatch_tekst(claim), session_id=session, user_id=owner,
                task_id=claim['task_id'], permission_session=session,
                origin=claim['origin'], max_tool_calls=claim['max_tool_calls'],
                max_seconds=claim['max_seconds'], tool_scope=claim['tool_scope'],
                kilde_id=claim['kilde_id'], kildetype=claim['kildetype'], admission_claim=claim,
            )
            if accepted is False:
                admissions.release_claim(claim, start_rejected=True)
                denials.append("start_rejected")
            elif accepted is True:
                started += 1
                _publicer_vaekning_startet(claim, claim['kilde_id'])
            # None/exception is ambiguous. Retain the claim; never retry blindly.
        except Exception:
            logger.warning('inbox admission start outcome unknown', exc_info=True)
    if started or denials:
        from collections import Counter
        logger.info("inbox wake started=%d deferred=%s", started, dict(Counter(denials)))
    return {'status': 'ok', 'vaekket': started, 'denials': denials}
