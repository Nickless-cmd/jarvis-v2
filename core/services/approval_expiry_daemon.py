"""Fejeren for udløbne godkendelser — den kalder `expire_stale()`.

## Hvorfor den findes

`db_approval_bridge.expire_stale()` har eksisteret og været testet siden broen
blev bygget, og har haft **nul produktionskaldere**. Målt 12/9-2026 på
runtime-databasen kostede det fem poster der stod som `pending` for evigt, de
ældste 36 timer over deres udløb — alle på den samme session, og deres `run_id`
fandtes ikke længere i `agent_runs`.

De faldt mellem to mekanismer: fejeren blev aldrig kaldt, og opgiveren
(`abandon_run`) ser kun runs der stadig findes. Søsteren fik sin kalder da
`visible_run_abandonment` blev bygget — og dens egen docstring siger hvorfor det
betød noget: *«Broen kunne skelne fra dag ét, men ingen kaldte `abandon()`. En
skelnen der aldrig foretages er ikke en skelnen.»* Den rettelse tjekkede ikke
naboen.

## Hvad den rører, og hvad den aldrig rører

`expire_stale()` markerer kun `pending`, `approved` og `prepared` hvis udløbet
er passeret. Den rører **aldrig** `dispatching`: en afsendelse der er i gang
udløber ikke, fordi dens udfald stadig er ukendt. Den regel ligger i broen, ikke
her — denne fil beslutter kun HVORNÅR der fejes, aldrig HVAD.

15/9-2026: en `dispatching` der har stået i over to timer, er ikke i gang —
afsenderen døde (målt: et vært-crash midt i afsendelsen, posten stod for evigt).
`abandon_orphaned_dispatching()` gør den til `outcome_unknown`. Den bliver
stadig aldrig `expired`, og K7 nægter stadig et automatisk genforsøg.

## Kadencen

Fem minutter. Godkendelser lever en time (`DEFAULT_TTL_S`), så det er rigeligt
til at en udløbet post ikke ligger og ser uafklaret ud, og sjældent nok til at
en tom fejning ikke koster en skrivetransaktion hvert andet minut. Familien
kalder hvert tick; drosling sker her, som hos `cache_maintenance` og
`signal_decay`.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

logger = logging.getLogger(__name__)

_CADENCE_MINUTES = 5

_last_tick_at: datetime | None = None
_last_result: dict[str, object] = {}


def _nulstil_for_tests() -> None:
    global _last_tick_at, _last_result
    _last_tick_at = None
    _last_result = {}


def _udloebne_sessioner(nu: datetime) -> dict[str, int]:
    """Sessionerne bag de godkendelser der udløber nu — læst FØR `expire_stale`.

    `expire_stale` svarer kun med et antal. Sessionen er det der afgør om posten
    kan ses: indbakken læser session-scope, og en post uden session lander i
    silo-scope som visningen ikke rører (målt 28/12-2026).
    """
    from core.runtime.db_approval_bridge import APPROVED, PENDING, PREPARED, connect

    with connect() as conn:
        rows = conn.execute(
            "SELECT session_id, COUNT(*) FROM approval_claims "
            "WHERE state IN (?, ?, ?) AND expires_at <= ? GROUP BY session_id",
            (PENDING, APPROVED, PREPARED, nu.isoformat()),
        ).fetchall()
    return {str(r[0] or ""): int(r[1]) for r in rows}


def _central_pilot(nu: datetime, antal: int,
                   sessioner: dict[str, int] | None = None) -> None:
    """Melder udløbne godkendelser til den fælles indbakke — én post pr. dag pr. session.

    Posten bindes til den session godkendelsen hørte til. Uden session ville den
    ligge i silo-scope og være usynlig i den session-bundne indbakke.
    """
    from core.services import central_inbox_adapter
    dato = nu.date().isoformat()
    grupper = {s: n for s, n in (sessioner or {}).items() if s}
    if not grupper:
        central_inbox_adapter.publish(
            source_id=f"approval_expiry:{dato}",
            text=f"{antal} godkendelse(r) udløb uden at blive behandlet ({dato}).",
        )
        return
    for session_id, n in grupper.items():
        central_inbox_adapter.publish(
            source_id=f"approval_expiry:{dato}:{session_id}",
            text=f"{n} godkendelse(r) udløb uden at blive behandlet ({dato}).",
            session_id=session_id,
        )


def tick_approval_expiry_daemon(now: datetime | None = None) -> dict[str, object]:
    """Fej udløbne godkendelser hvis kadencen er gået. Selv-sikker.

    `now` er injicerbar, så kadencen kan prøves uden at vente fem minutter —
    en test der skal sove for at måle noget, bliver ikke kørt.
    """
    global _last_tick_at, _last_result

    nu = now or datetime.now(UTC)

    if _last_tick_at is not None and (nu - _last_tick_at) < timedelta(minutes=_CADENCE_MINUTES):
        return {"fejet": False, "grund": "kadence"}

    try:
        from core.runtime.db_approval_bridge import (
            abandon_orphaned_dispatching, expire_stale,
        )
        try:
            sessioner = _udloebne_sessioner(nu)
        except Exception as exc:  # noqa: BLE001
            logger.warning("approval_expiry: kunne ikke laese udloebne sessioner: %s", exc)
            sessioner = {}
        antal = int(expire_stale(now=nu))
        # Forældreløse afsendelser (15/9-2026) — se broen. Samme fejning, en
        # anden tilstand: `expire_stale` roerer stadig aldrig `dispatching`.
        foraeldreloese = int(abandon_orphaned_dispatching(now=nu))
        # ── Centralens pilot (28/12-2026) ──────────────────────────────────
        #
        # Første post gennem den nye `central`-kildetype: en dæmon der melder
        # noget et menneske bør se. Egen try/except — en fejl i posten må ikke
        # slukke fejningen af godkendelserne.
        if antal > 0:
            try:
                _central_pilot(nu, antal, sessioner)
            except Exception as exc:  # noqa: BLE001
                logger.warning("approval_expiry: central-post kunne ikke oprettes: %s", exc)
        # ── Indbakkens fejer (5/10-2026) ────────────────────────────────────
        #
        # `db_inbox.fej_udloebne()` er den SAMME fejlform som `expire_stale`
        # havde: den fandtes, den var testet, og den blev kaldt NUL steder.
        # Målt 5/10-2026: nul poster havde nogensinde båret en frist.
        #
        # Fristen frigiver en tidsbegrænset gate. Uafklaret behandling eller
        # levering bliver stående åben og synlig; intet terminalt statusskift.
        # Egen try/except, ikke den ydre: en fejl i INDBakken må ikke slukke
        # fejningen af godkendelser. De to er uafhængige mekanismer, og et
        # fælles fejlpunkt ville gøre det ene subsystems fejl til det andets.
        # Fejlen er stadig LOUD — den logges og står i `sidste_resultat()`.
        try:
            from core.runtime.db_inbox import (
                fej_udloebne,
                luk_forældede_informerende,
            )
            udloebne_indbakke = int(fej_udloebne().get("fejet") or 0)
            # Historisk indgang: alder og prompt-visning giver ikke længere
            # lukkeautoritet uden en kildespecifik disposition.
            opryddede_indbakke = int(
                luk_forældede_informerende().get("opryddet") or 0)
        except Exception as exc:  # noqa: BLE001
            logger.warning("approval_expiry: indbakkens fejer kunne ikke køre: %s", exc)
            # -1, ikke 0: «kunne ikke køre» og «intet at feje» må ikke se ens
            # ud. Det er husets hyppigste fejlform, og her ville den skjule at
            # en fejer er død bag et tal der betyder «alt er fint».
            udloebne_indbakke = -1
            opryddede_indbakke = -1
        # ── Køens fejer (4/11-2026) ─────────────────────────────────────────
        #
        # `proactive_candidates.expire_stale()` er den TREDJE forekomst af
        # samme fejlform i denne fil: den fandtes, den var testet — og den blev
        # kaldt NUL steder uden for tests. Målt 4/11-2026 i drift: 26 poster
        # stod «åbne», de ældste 45 dage gamle, altså 31 dage over
        # `_STILLET_EXPIRE_DAYS` på 14.
        #
        # Den hører her af samme grund som de to andre: «en post ingen læser
        # skal alligevel have sin terminale tilstand SKREVET». Køen har ingen
        # anden udgang — `mark()` flytter kun `pending`, og en post der blev
        # vist men aldrig besvaret får aldrig et svar at blive lukket af.
        try:
            from core.services.proactive_candidates import expire_stale as _pc_expire
            udloebne_kandidater = int(_pc_expire())
        except Exception as exc:  # noqa: BLE001
            logger.warning("approval_expiry: køens fejer kunne ikke køre: %s", exc)
            # -1 af samme grund som ovenfor: «kunne ikke køre» må ikke se ud
            # som «intet at feje».
            udloebne_kandidater = -1
        # ── Capability-kortenes fejer (22/11-2026) ──────────────────────────
        #
        # FJERDE forekomst af samme fejlform i denne fil. `is_stale` nægtede
        # eksekvering af et gammelt kort fra dag ét — men ingen skrev tilstanden.
        # Målt 22/11-2026: 22 poster stod `pending` og 8 stod `approved` uden at
        # være kørt, de ældste syv måneder gamle. Ingen kunne eksekveres, og
        # tabellen løj om sin egen tilstand: «venter på dig» og «glemt» så ens.
        try:
            from core.runtime.db_capability_approval import (
                expire_stale_capability_approval_requests as _cap_expire,
            )
            udloebne_capability = int(_cap_expire(now=nu))
        except Exception as exc:  # noqa: BLE001
            logger.warning("approval_expiry: capability-kortenes fejer kunne ikke køre: %s", exc)
            # -1 af samme grund som de øvrige: «kunne ikke køre» må ikke se ud
            # som «intet at feje».
            udloebne_capability = -1
    except Exception as exc:
        # Familien isolerer allerede fejl, men en fejer der stille holder op
        # med at virke er praecis den fejl denne fil blev skrevet for at rette.
        logger.warning("approval_expiry: kunne ikke feje: %s", exc, exc_info=True)
        _last_tick_at = nu
        _last_result = {"fejet": False, "grund": "fejl", "fejl": str(exc)[:200]}
        return dict(_last_result)

    _last_tick_at = nu
    _last_result = {"fejet": True, "udloebet": antal,
                    "foraeldreloese_afsendelser": foraeldreloese,
                    "udloebne_indbakke": udloebne_indbakke,
                    "opryddede_indbakke": opryddede_indbakke,
                    "udloebne_kandidater": udloebne_kandidater,
                    "udloebne_capability_kort": udloebne_capability}

    if foraeldreloese:
        logger.warning("approval_expiry: %d afsendelse(r) uden afslutning — "
                       "markeret outcome_unknown", foraeldreloese)

    if antal:
        # SIG DET HOEJT. En post der gaar fra «venter» til «udloebet» er en
        # godkendelse ingen naaede at svare paa, og det er vaerd at vide at der
        # var noget at feje — ellers ser en sund fejer og en doed fejer ens ud.
        logger.info("approval_expiry: markerede %d udloebet godkendelse(r)", antal)
        try:
            from core.eventbus.bus import event_bus
            # "approvals" i FLERTAL: det er den familie der findes i
            # ALLOWED_EVENT_FAMILIES. Foerste udgave brugte ental, og publish()
            # kaster paa en ukendt familie - hvorefter except nedenfor slugte
            # det. Haendelsen var altsaa aldrig blevet udsendt.
            event_bus.publish("approvals.expired", {"count": antal,
                                                    "at": nu.isoformat()})
        except Exception:
            logger.debug("approval_expiry: kunne ikke publicere hændelsen", exc_info=True)

    return dict(_last_result)


def sidste_resultat() -> dict[str, object]:
    """Hvad fejeren sidst udrettede — så en læser kan se om den kører."""
    return dict(_last_result)


def build_approval_expiry_daemon_surface() -> dict[str, object]:
    """Mission Control-surface: hvad udløb, og kører fejeren overhovedet?

    To kilder, bevidst adskilt: (1) processens egen `_last_result` — gælder KUN
    den proces surface'en kaldes i, og er tom indtil fejeren har tikket her —
    og (2) eventbussens ``approvals.expired``, som overlever på tværs af
    processer. Fejeren publicerer kun når noget udløb, så (2) viser udløb, ikke
    at fejeren lever.
    """
    base = {"mode": "approval-expiry-daemon"}
    tick = {
        "ticked_in_this_process": _last_tick_at is not None,
        "last_tick_at": _last_tick_at.isoformat() if _last_tick_at else None,
        "last_result": dict(_last_result),
        "cadence_minutes": _CADENCE_MINUTES,
    }
    try:
        from core.eventbus.bus import event_bus
        expired_events = event_bus.recent_by_family("approvals", limit=500)
    except Exception as exc:  # surface skal melde årsagen, ikke kaste ind i MC
        return {**base, "active": False, "signals": {"tick": tick},
                "reason": f"eventbussen kunne ikke læses: {type(exc).__name__}: {exc}"[:300],
                "summary": "udløbs-events ulæselige"}
    expired = [e for e in expired_events if e.get("kind") == "approvals.expired"]
    expired_total = sum(int((e.get("payload") or {}).get("count") or 0) for e in expired)
    last_expired_at = expired[0].get("created_at") if expired else None
    if _last_tick_at is None and not expired:
        return {**base, "active": False,
                "signals": {"tick": tick, "expired_events": 0, "expired_total": 0},
                "reason": ("fejeren har ikke tikket i denne proces og ingen approvals.expired "
                           "findes blandt de seneste 500 approvals-events"),
                "summary": "ingen tegn på at fejeren har kørt"}
    return {
        "active": True, **base,
        "signals": {"tick": tick, "expired_events": len(expired),
                    "expired_total": expired_total, "last_expired_at": last_expired_at},
        "summary": (f"{expired_total} godkendelser udløbet i {len(expired)} events "
                    f"(seneste {last_expired_at or 'aldrig'}); "
                    + (f"sidste tick i denne proces {tick['last_tick_at']}" if _last_tick_at
                       else "ikke tikket i denne proces")),
    }
