"""Boot-reconciler: crash-zombie runs → interrupted, så de genoptages.

Ved en hård container-crash kører et run's ``finally`` (mark_interrupted/
mark_completed) ALDRIG → record'en i ``in_flight_runs`` står ``status='running'``
= zombie. ``interrupted_for_session`` returnerer kun ``interrupted``-records, så
zombien surfacer ALDRIG i prompt'en — og næste ``mark_started`` dropper den.
Crash-afbrudt arbejde forsvinder tavst.

Denne reconciler kaldes ved opstart (efter state-store er klar, før trafik). Den
flipper forældede ``running``-records → ``interrupted``, så den EKSISTERENDE
``interruption_prompt_section`` genoptager sessionen næste tur.

Governance (§5.5):
- Kill-switch ``session_persistence`` (default OFF = shadow). OFF → observe-only:
  tæl hvad DER VILLE ske, skriv INTET. ON → udfør ``mark_interrupted``.
- Fail-open: hele kroppen i try/except. En reconciler-fejl må ALDRIG crashe opstart.
- Idempotent: kun ``running → interrupted``; api- og runtime-processen deler samme
  entrypoint, så begge kalder den — anden kørsel finder intet nyt.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from core.services import in_flight_runs

logger = logging.getLogger(__name__)

# Konservativ tærskel: > _MIN_AGE_TO_SURFACE_SECONDS (=90s) OG > længste realistiske
# run. Under den er en 'running'-record sandsynligvis bare stadig-streamende på en
# anden worker, ikke en ægte crash-zombie.
STALE_AFTER_SECONDS = 600.0

_INTERRUPTION_REASON = "afbrudt af container-genstart"

#: Hvor gammel skal en `visible_runs`-række være, før fraværet i
#: `in_flight_runs` tolkes som drift og ikke som et kapløb ved opstart?
#:
#: Seks timer, ikke ti minutter. Tærsklen ovenfor (600 s) hviler på ET
#: EJERSKAB — pid plus proces-starttid — og kan derfor være stram. Denne her
#: hviler på et FRAVÆR, og et fravær kan skyldes en startvej der (endnu) ikke
#: skriver begge spor. Så længe vi ikke kan afgøre ejerskab, skal alderen bære
#: hele beviset alene, og den længste kørsel målt i huset er minutter.
VISIBLE_DRIFT_AFTER_SECONDS = 6 * 3600.0


def _container_start(nu: datetime | None = None) -> datetime | None:
    """Hvornaar startede DENNE container? ``None`` naar det ikke kan afgoeres.

    `/proc/uptime` er containerens egen (lxcfs), ikke vaertens. Kan vi ikke laese
    den, falder vi tilbage paa alders-reglen alene — et gaet maa aldrig blive til
    et stempel.
    """
    try:
        with open("/proc/uptime", encoding="utf-8") as f:
            sekunder = float(f.read().split()[0])
        if sekunder <= 0:
            return None
        return (nu or datetime.now(UTC)) - timedelta(seconds=sekunder)
    except Exception:
        return None


#: Hvor gammel en `running`-raekke skal vaere, naar beviset ogsaa er at den
#: ALDRIG har kostet noget.
#:
#: Maalt paa CT105 3/10-2026, og maalt i BEGGE baner — den synlige maaling alene
#: ville ikke daekke de autonome raekker grenen ogsaa rammer:
#:   * 64 af 64 gennemfoerte SYNLIGE runs (seks timer) havde en `costs`-raekke.
#:   * 20 af 20 gennemfoerte AUTONOME runs (et doegn) havde en. Den eneste
#:     autonome uden var `failed` — den kom aldrig til sit foerste kald.
#:
#: Tallet der saetter graensen er dog ikke de 100 %, men VENTETIDEN paa den
#: foerste omkostning: median 45 s, og det laengste maalte 291 s. Tredive
#: minutter er altsaa seks gange det vaerste observerede — margin nok til at en
#: langsom opstart ikke forveksles med en raekke der aldrig kom i gang.
_UDEN_OMKOSTNING_MINUTTER: Final[float] = 30.0


def _uden_omkostning_graense(nu: datetime | None = None) -> datetime:
    """Graensen for den tredje gren — se `_UDEN_OMKOSTNING_MINUTTER`."""
    n = nu or datetime.now(UTC)
    return n - timedelta(minutes=_UDEN_OMKOSTNING_MINUTTER)


def _drift_graense(nu: datetime | None = None) -> datetime:
    """Hvor gammel skal en `running`-raekke vaere, foer den er drift?

    ## Hvorfor to regler (16/9-2026)

    Alders-reglen alene lod fire autonome koersler staa `running` i timevis: de
    startede 15:28, containeren genstartede 15:37, og reconcileren meldte NUL ved
    hver eneste opstart bagefter. De var ikke i `in_flight_runs`, saa kun denne
    vej kunne se dem — og seks timer var ikke gaaet.

    Containerens opstart er et STAERKERE bevis end alder: en koersel der begyndte
    FOER containeren startede, kan ikke koere i den nu. Det er ikke et skoen.

    Vi tager den SENESTE af de to graenser. Er containeren lige startet, rydder
    opstarts-reglen med det samme. Har den koert i dage, er alders-reglen den
    stramme, og den gaelder. Genstarter KUN én tjeneste, aendrer containerens
    opstart sig ikke — saa kan en koersel i den anden proces stadig vaere i live,
    og den bliver ikke roert.
    """
    nu = nu or datetime.now(UTC)
    efter_alder = nu - timedelta(seconds=VISIBLE_DRIFT_AFTER_SECONDS)
    start = _container_start(nu)
    if start is None:
        return efter_alder
    return max(efter_alder, start)


def _observe(payload: dict[str, Any]) -> None:
    """Fyr central-nerve ``session_persistence`` (cluster runtime). Best-effort,
    kaster aldrig (Central.observe er selv fail-safe, men vær dobbelt-sikker)."""
    try:
        from core.services.central_core import central
        central().observe({
            "cluster": "runtime",
            "nerve": "session_persistence",
            **payload,
        })
    except Exception:
        pass


def reconcile_on_boot(stale_after_s: float = STALE_AFTER_SECONDS) -> dict[str, Any]:
    """Reconcile crash-zombie runs ved opstart. Fail-open.

    Returnerer en summary-dict: ``{count, enforced, kinds, error}``.
    - ``count``: antal zombier reconcileret (ON) eller som VILLE reconcileres (OFF).
    - ``enforced``: om kill-switchen var ON (ægte skrivning) eller OFF (observe-only).
    - ``kinds``: sorterede unikke run-kinds blandt zombierne.
    """
    try:
        from core.services.session_persistence_flag import session_persistence_enabled
        enforced = bool(session_persistence_enabled())
    except Exception:
        enforced = False

    try:
        orphans = in_flight_runs.list_running_orphans(stale_after_s)
    except Exception as exc:
        logger.warning("session_boot_reconciler: list_running_orphans failed: %s", exc)
        return {"count": 0, "enforced": enforced, "kinds": [], "error": True}

    kinds = sorted({str(o.get("kind") or "visible") for o in orphans})
    count = len(orphans)

    if enforced:
        for rec in orphans:
            run_id = str(rec.get("run_id") or "")
            if not run_id or rec.get("completion_pending"):
                continue  # færdig, mangler kun gemt terminal — dispatcheren retryer
            try:
                # GENOPTAGELIG, ikke bare afbrudt (opgave 4, 17/9-2026). En
                # synlig tur der døde med processen har stadig sin opgave,
                # sine færdige værktøjskald og sit checkpoint. `mark_interrupted`
                # lukkede den som «det skete», og så var der intet forfaldent
                # for dispatcheren at tage.
                #
                # AUTONOME KØRSLER GENOPTAGES IKKE (målt 14/10-2026). Den gamle
                # kommentar her lovede at «scheduleren» tog dem. Der findes
                # ingen scheduler: `claim_due_recovery` er husets ENESTE
                # genoptager, og den filtrerer på `kind == "visible"` — så en
                # autonom post kunne hverken genoptages eller udløbe. Målt: 12
                # `interrupted` autonome poster, op til 70 timer gamle, urørt af
                # alt. De udløber nu efter `GENOPTAGELSES_VINDUE_TIMER`.
                if str(rec.get("kind") or "visible") == "visible":
                    in_flight_runs.settle_recovering(
                        run_id, reason=_INTERRUPTION_REASON,
                        summary=str(rec.get("original_request") or _INTERRUPTION_REASON))
                else:
                    in_flight_runs.mark_interrupted(run_id, reason=_INTERRUPTION_REASON)
                # 12/9-2026: spejl stemplet ind i `visible_runs`. Uden dette stod
                # rækken `running` for evigt efter et crash — og et run der aldrig
                # blev afsluttet så ud som et der stadig kørte. Kun `running`
                # rækker rammes, så et rigtigt udfald ikke kan overskrives.
                try:
                    from core.services.visible_runs_outcomes import (
                        stamp_visible_run_interrupted,
                    )
                    stamp_visible_run_interrupted(
                        run_id, reason=_INTERRUPTION_REASON)
                except Exception:
                    pass
            except Exception as exc:  # noqa: BLE001 — én fejl må ikke stoppe resten
                logger.warning(
                    "session_boot_reconciler: mark_interrupted(%s) failed: %s",
                    run_id, exc,
                )

    drift = _ryd_visible_drift(enforced)
    vaekninger = _afregn_doede_vaekninger(enforced)
    execution_ledger = _reconcile_execution_ledger(dry_run=not enforced)

    summary: dict[str, Any] = {
        "count": count,
        "enforced": enforced,
        "kinds": kinds,
        "error": False,
        "visible_drift": drift,
        "vaekninger_pauset": vaekninger,
        "execution_ledger": execution_ledger,
    }

    try:
        _observe({"count": count, "enforced": enforced, "kinds": kinds})
    except Exception:
        pass

    if count:
        logger.info(
            "session_boot_reconciler: %d crash-zombie(s) %s (kinds=%s)",
            count,
            "reconciled → interrupted" if enforced else "observed (shadow, no write)",
            ",".join(kinds) or "-",
        )

    if drift:
        logger.warning(
            "session_boot_reconciler: %d visible_runs-raekke(r) stod 'running' "
            "uden en post i in_flight_runs %s",
            drift,
            "— stemplet" if enforced else "— SKYGGE, intet skrevet",
        )

    return summary


def _reconcile_execution_ledger(*, limit: int = 50, dry_run: bool = False) -> dict[str, Any]:
    """Evidens-baseret reconciliation af uafklarede execution-ledger-kald.

    Kaldes både ved opstart (``reconcile_on_boot``) og periodisk i
    ``cluster_infra`` (``ryd_visible_drift_periodisk``).  Er fail-closed på
    evidens (rækker uden ``tool.completed``/verifier-bevis røres aldrig) og
    fail-open på fejl (må aldrig vælte opstart eller familie-tikket).
    """
    try:
        from core.services.execution_reconciliation import reconcile_uafklarede_kald

        res = reconcile_uafklarede_kald(limit=limit, dry_run=dry_run)
    except Exception as exc:  # noqa: BLE001 — må aldrig vælte opstart eller familie-tikket
        logger.warning(
            "session_boot_reconciler: execution-ledger reconciliation fejlede: %s",
            exc,
        )
        return {
            "kandidater": 0,
            "afklaret_via_verifier": 0,
            "afklaret_dispatched": 0,
            "stadig_uafklaret": 0,
            "afvist_evidens": 0,
            "error": str(exc),
        }
    afklaret = int(res.get("afklaret_via_verifier") or 0) + int(
        res.get("afklaret_dispatched") or 0
    )
    if afklaret:
        logger.info(
            "session_boot_reconciler: execution-ledger afklarede %d kald "
            "(verifier=%d, dispatched=%d, stadig_uafklaret=%d)",
            afklaret,
            int(res.get("afklaret_via_verifier") or 0),
            int(res.get("afklaret_dispatched") or 0),
            int(res.get("stadig_uafklaret") or 0),
        )
    return res


def _afregn_doede_vaekninger(enforced: bool) -> int:
    """Luk indbakke-poster hvis væknings-run døde med processen (12/11-2026).

    ## Hullet, og hvorfor det hører HER

    `_ryd_visible_drift` ovenfor beskriver det selv: en række der findes i ét
    lager men ikke i det andet er usynlig for reconcileren for altid. Indbakken
    er det tredje lager. Da vi begyndte at afregne vækninger automatisk, skete
    det gennem en closure i `inbox_idle_waker` — den lever kun i hukommelsen, så
    et run der døde med processen efterlod sin post som `aaben` med et
    vækkespor. `kandidater()` springer alt med et vækkespor over, så posten
    kunne hverken vækkes igen eller lukkes.

    Reconcileren finder netop de døde runs. Den skal derfor også fortælle
    indbakken det — ellers rydder den det ene lager og lader det andet stå.

    ## Kill-switch

    Er `session_persistence` slået fra, skrives der intet (samme kontrakt som
    resten af reconcileren): sweepen rapporteres som 0, og intet røres.

    Fail-open: en fejl her må aldrig vælte opstarten.
    """
    if not enforced:
        return 0
    try:
        from core.services.inbox_state import afregn_doede_vaekninger

        r = afregn_doede_vaekninger()
        n = int(r.get("afregnet") or 0)
    except Exception as exc:  # noqa: BLE001 — opstarten må ikke vælte på en sweep
        logger.warning("session_boot_reconciler: vaeknings-sweep fejlede: %s", exc)
        return 0
    if n:
        logger.info(
            "session_boot_reconciler: %d vaekning(er) pauset — deres run døde "
            "med processen, og posten kunne ellers hverken vækkes eller lukkes",
            n,
        )
    return n


def _ryd_visible_drift(enforced: bool) -> int:
    """`visible_runs`-rækker der står `running` og som INTET kender.

    ## Hullet

    `list_running_orphans` itererer over `in_flight_runs`. En række der findes i
    `visible_runs` men aldrig blev skrevet — eller blev ryddet — i det andet
    lager er derfor usynlig for reconcileren **for altid**.

    Målt 13/9-2026: `autonomous-53cc4ddf…` stod `running` uden `finished_at`
    siden 12/9 kl. 20:19, altså ~20 timer, mens reconcileren rapporterede
    `count: 0` ved hver eneste opstart. Begge dele var sande. De så bare på hvert
    sit lager.

    ## Hvorfor fraværet er signalet

    Hver startvej skriver begge spor — `visible_autonomous_run` gør det endda
    synkront i api-processen med en kommentar om præcis den fejl. Er posten væk
    fra `in_flight_runs`, er der ingen proces der streamer den.

    Men fravær er et svagere bevis end ejerskab, og derfor bærer alderen resten:
    seks timer, mod de ti minutter der gælder når vi kan spørge om en pid.
    En kørsel der har været «i gang» i seks timer er død efter enhver målestok
    huset kender — medianen er 77 sekunder.

    Skygge følger samme kontakt som resten af reconcileren. Kaster aldrig.
    """
    try:
        from core.runtime.db import connect
    except Exception:
        return 0
    try:
        nu = datetime.now(UTC)
        graense = _drift_graense(nu).isoformat()
        with connect() as conn:
            # To tilstande, samme fravaers-bevis (25/9-2026):
            #  * `running` uden `finished_at` — processen doede midt i koerslen.
            #  * `recovering` MED `finished_at` — koerslen blev afbrudt og skulle
            #    genoptages, men genoptagelsen sker under et NYT run_id, saa den
            #    gamle raekke blev aldrig roert. Maalt: 83 saadanne, hvoraf 76 var
            #    helt væk fra journalen. `stamp_visible_run_interrupted` rammer
            #    dem ikke (den kraever 'running'), saa uden denne gren stod de
            #    for evigt.
            raekker = conn.execute(
                "SELECT run_id, status FROM visible_runs WHERE ("
                # `recovering` MED `finished_at`: kørslen er beviseligt slut.
                # `finished_at` sættes KUN når udfaldet persisteres, og en
                # genoptagelse sker under et NYT run_id — så rækken er
                # forældreløs i det øjeblik den står der. Alder er derfor ikke
                # beviset her; `finished_at` er. (Målt 25/9-2026: 16 rækker stod
                # sådan, den nyeste 29 sekunder gammel, usynlige for enhver
                # proces — de ventede bare på en genstart der ikke kom.)
                " (status = 'recovering' AND finished_at IS NOT NULL AND finished_at != '')"
                # Alt andet hviler på et FRAVÆR (ingen post i journalen), og
                # fravær er svagere end ejerskab — så alderen bærer resten.
                " OR ((status = 'running' OR status = 'recovering')"
                "     AND (finished_at IS NULL OR finished_at = '')"
                "     AND started_at < ?)"
                # TREDJE GREN (3/10-2026): et run der ALDRIG har kostet noget.
                #
                # De seks timer ovenfor er sat fordi fravaer fra `in_flight_runs`
                # er et svagt bevis. Men en raekke uden ÉN eneste `costs`-post
                # baerer sit eget, uafhaengige bevis: den har aldrig lavet et
                # model-kald. Maalt samme dag: 64 af 64 gennemfoerte runs havde
                # omkostninger; zombien `visible-5c75993a` havde nul, og stod
                # `running` i 61 minutter mens samtalen fortsatte.
                #
                # To uafhaengige fravaer er staerkere end ét, og derfor maa
                # alderen vaere kortere. Det betyder noget i praksis: en saadan
                # raekke blokerer genstarts-vagten fra foerste minut, saa seks
                # timer er seks timer uden deploy.
                " OR ((status = 'running' OR status = 'recovering')"
                "     AND (finished_at IS NULL OR finished_at = '')"
                "     AND started_at < ?"
                "     AND NOT EXISTS ("
                "         SELECT 1 FROM costs c WHERE c.run_id = visible_runs.run_id))"
                # Future timestamps never age into either stale-run branch.
                " OR ((status = 'running' OR status = 'recovering')"
                "     AND (finished_at IS NULL OR finished_at = '')"
                "     AND started_at > ?)"
                ") LIMIT 200",
                (graense, _uden_omkostning_graense(nu).isoformat(), nu.isoformat()),
            ).fetchall()
    except Exception as exc:
        logger.warning("session_boot_reconciler: visible-drift-opslag fejlede: %s", exc)
        return 0

    kendte: set[str] = set()
    journal_poster: dict[str, dict[str, Any]] = {}
    try:
        # Kun LEVENDE poster er «kendte» (29/10-2026).
        #
        # Filteret spurgte før «findes run_id'et i lageret?» — og en post med
        # terminal status (`completed`/`cancelled`/`failed_terminal`) findes
        # stadig. Dermed blev en afsluttet post et evigt fritagelsesbrev for en
        # række der stod `running`/`recovering` i det andet lager.
        #
        # Målt samme dag: `autonomous-43dcbb1f…` stod `recovering` med
        # `finished_at` sat siden 27/10 kl. 06:52 — 47 timer — mens dens post i
        # `in_flight_runs` sagde `failed_terminal` med `settled_at` dagen efter.
        # SQL-grenen fandt rækken ved HVER opstart (den kræver ingen alder), og
        # filteret smed den væk hver gang. Ingen log, ingen tælling, ingen
        # advarsel: oprydningen rapporterede nul fordi den havde «set» posten.
        journal_poster = in_flight_runs._load()
        kendte = {
            str(r.get("run_id") or "")
            for r in journal_poster.values()
            if str(r.get("status") or "") not in in_flight_runs._TERMINAL_STATUSES
            # Recovery-dispatcheren tager kun den synlige lane. En autonom
            # `recovering`-post er derfor ikke en levende ejer eller et løfte
            # om en fortsættelse; den har ingen vej ud af tilstanden før
            # døgn-fejeren. Målt 15/11-2026: en shutdown-dræbt autonom kørsel
            # havde `finished_at`, men stod sådan i begge lag i 11+ timer.
            and not (
                str(r.get("status") or "") == "recovering"
                and str(r.get("kind") or "visible") != "visible"
            )
        }
    except Exception as exc:
        # Kan vi ikke laese det andet lager, kan vi ikke vide at posten er
        # ukendt — og saa stempler vi ikke. Et gaet er ikke et fravaer.
        # MEN: fejlen skal ses. Sker den ved hver opstart, ryddes intet, og
        # uden denne linje ville det aldrig staa nogen steder.
        logger.warning(
            "session_boot_reconciler: kunne ikke laese in_flight_runs — "
            "rydder ingen visible-drift denne gang: %s", exc)
        return 0

    # (run_id, status) for de rækker ingen proces kender. Status bæres med, fordi
    # de to tilstande skal lukkes FORSKELLIGT: en `running`-række døde midt i
    # kørslen, mens en `recovering`-række blev genoptaget under et andet run_id.
    drift = [
        (str(r[0]), str(r[1] if len(r) > 1 else "running"))
        for r in raekker
        if str(r[0]) and str(r[0]) not in kendte
    ]
    if enforced:
        for rid, status in drift:
            try:
                # `visible_runs` FØRST. Importen af `visible_runs_outcomes` er
                # cirkulær: outcomes importerer visible_runs, og visible_runs
                # importerer navne TILBAGE fra outcomes i bunden af filen.
                # Rammer man outcomes først, kaster den
                # «cannot import name … from partially initialized module» —
                # målt i hånden 20/9-2026 da jeg selv ryddede to rækker.
                # I API-processen er visible_runs som regel importeret i
                # forvejen, så fejlen viser sig kun nogle gange. Det er den
                # værste slags: oprydningen holdt op med at virke UDEN at
                # nogen kunne se hvornår.
                import core.services.visible_runs  # noqa: F401
                from core.services.visible_runs_outcomes import (
                    stamp_visible_run_interrupted,
                    stamp_visible_run_superseded,
                )
                if status == "recovering":
                    # Hold journalen og SQL-projektionen enige. Ikke-synlige
                    # ture har ingen recovery-dispatcher, så `recovering` kan
                    # ikke være en sand fortsættelsesstatus for dem. Bevar den
                    # oprindelige grund (`shutdown` i den målte række).
                    post = journal_poster.get(rid) or {}
                    if (
                        str(post.get("status") or "") == "recovering"
                        and str(post.get("kind") or "visible") != "visible"
                    ):
                        in_flight_runs.settle_terminal(
                            rid,
                            status="failed_terminal",
                            reason=str(post.get("exit_reason") or "interrupted"),
                        )
                    # Kørslen blev afbrudt og genoptaget under et NYT run_id
                    # (målt 25/9-2026: «genoptog visible-1eb18b… som run
                    # visible-ddcc9dea…»). Den gamle række er forældreløs og
                    # skal LUKKES, ikke stemples «død» — den døde ikke, den blev
                    # afløst.
                    stamp_visible_run_superseded(
                        rid, reason="genoptaget under et andet run_id")
                else:
                    stamp_visible_run_interrupted(
                        rid, reason="proces doede uden at afslutte koerslen")
            except Exception as exc:
                # Tavs slugning her gjorde netop DENNE fejl usynlig: importen
                # af `visible_runs_outcomes` er cirkulaer og kan fejle hvis
                # `visible_runs` endnu ikke er importeret. Uden loggen ville
                # raekken bare blive staaende `running` — igen.
                logger.warning(
                    "session_boot_reconciler: kunne ikke stemple %s som "
                    "interrupted: %s", rid, exc)
    return len(drift)


def ryd_visible_drift_periodisk() -> dict[str, Any]:
    """Periodisk oprydning — samme regel som ved opstart, men uden at vente på en.

    ## Hvorfor den findes

    Oprydningen boede KUN i ``reconcile_on_boot``. Den var korrekt, men dens
    eneste udløser var en genstart — så en ``recovering``-række blev liggende
    indtil nogen genstartede containeren. Målt 25/9-2026: 16 rækker stod
    ``recovering`` med ``finished_at`` sat, den nyeste 29 sekunder gammel, og
    ingen proces kendte dem. De blev ryddet i hånden.

    Kaldes nu af ``cluster_infra``-familiens medlem ``visible_drift_cleanup``,
    som i forvejen bærer husets øvrige vedligeholdelse.

    Samme kill-switch som opstarts-vejen: er ``session_persistence`` OFF, tælles
    der kun — intet skrives. Kaster aldrig (kaldes fra en familie-tick).
    """
    try:
        from core.services.session_persistence_flag import session_persistence_enabled
        enforced = bool(session_persistence_enabled())
    except Exception:
        enforced = False

    try:
        antal = _ryd_visible_drift(enforced)
    except Exception as exc:  # noqa: BLE001 — må aldrig vælte familie-tikket
        logger.warning("session_boot_reconciler: periodisk drift-rydning fejlede: %s", exc)
        return {"status": "error", "error": str(exc), "enforced": enforced}

    # SIG AT DEN KØRTE (6/10-2026). Indtil nu loggede denne vej INTET ved
    # succes, og familiens ledger-resumé klippede `members_ran` væk efter tre
    # nøgler. Da `visible-bd1727a4` stod fejeberettiget i 18 minutter uden at
    # blive taget, fandtes der derfor ingen måde at afgøre om fejeren var kørt
    # og havde fundet nul, eller slet ikke var blevet kaldt. De to er ikke det
    # samme fejl, og tavshed kan ikke skelne dem.
    #
    # Kun INFO, og kun når der blev ryddet. Nul-tilfældet hører i LEDGEREN, ikke
    # i loggen — af to grunde:
    #
    #  * Målt samme dag: `jarvis-runtime` havde 0 DEBUG-linjer i journalen over
    #    25 minutter, mens `jarvis-api` havde 36. Fejeren kører i RUNTIME, så en
    #    `logger.debug` her ville skrive ud i ingenting og foregive et spor der
    #    ikke findes. INFO fra samme modul-logger når derimod frem.
    #  * Medlemmet kører hvert 2. minut efter at dets throttle er fjernet. En
    #    INFO-linje per nul-resultat ville være 720 linjer om dagen i en journal
    #    der allerede er på 3,9 GB.
    #
    # `record_daemon_tick` bærer nu `members_ran` ind i `last_result_summary`
    # (se `daemon_manager._tick_resume`), så «kørte medlemmet?» kan slås op
    # durabelt uden en log-linje per tick.
    if antal:
        logger.info(
            "session_boot_reconciler: periodisk drift-rydning lukkede %d raekke(r) "
            "(enforced=%s)", antal, enforced)

    # ── H3 (7/12-2026): forældreløse post-run-stages ────────────────────────
    # En stage hvis lease er udløbet ejes af ingen, og uden denne sweep leder
    # ingen efter den. Før den fandtes, blev `post_run_claimed_at` nævnt i to
    # filer og læst af ingen — et claim der aldrig udløb og aldrig blev samlet
    # op. Det er samme fejlform som den døde `recovery_attempt = 0`.
    #
    # Kaster aldrig: dette er en familie-tick, og en fejlende sweep må ikke
    # vælte husets øvrige vedligeholdelse.
    _post_run_genoptaget = 0
    try:
        from core.services.visible_runs_outcomes import sweep_post_run_stages
        _sweep = sweep_post_run_stages(limit=20)
        _post_run_genoptaget = int(_sweep.get("resumed") or 0)
        if int(_sweep.get("failed") or 0):
            logger.warning(
                "session_boot_reconciler: post-run-sweep fejlede for %s run(s) "
                "af %s kandidat(er)",
                _sweep.get("failed"), _sweep.get("candidates"))
        elif _post_run_genoptaget:
            logger.info(
                "session_boot_reconciler: post-run-sweep genoptog %d run(s) "
                "af %s kandidat(er)", _post_run_genoptaget, _sweep.get("candidates"))
    except Exception as exc:  # noqa: BLE001 — må aldrig vælte familie-tikket
        logger.warning(
            "session_boot_reconciler: post-run-sweep kunne ikke koere: %s", exc)

    execution_ledger = _reconcile_execution_ledger()

    return {
        "status": "ok",
        "ryddet": antal,
        "enforced": enforced,
        "post_run_resumed": _post_run_genoptaget,
        "execution_ledger": execution_ledger,
    }
