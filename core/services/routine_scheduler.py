"""Tidsstyring for Rutiner — én scheduler for ALLE brugere.

## Hullet den lukker

Frem til 25/10-2026 havde en Rutine med ``trigger_kind='schedule'`` ingen
eksekvering bag sig. ``schedule`` blev kun *valideret* i API-routen, og
``RoutineTriggerAdapters`` krævede både et migreret legacy-link OG
``JARVIS_ROUTINES_CUTOVER``. En nyoprettet rutine — Michelles ugentlige
madopskrifter — var derfor korrekt oprettet, synlig i hendes app og manuelt
kørbar, men fyrede aldrig af sig selv. Den så færdig ud og gjorde ingenting.

## Hvordan den fyrer sikkert

Scheduleren læser aktive rutiner på tværs af ALLE ejere, beregner den seneste
forekomst der er passeret, og lægger et run i kø med en idempotency-nøgle pr.
forekomst (``schedule:<ISO>``). ``create_run`` afviser en gentagelse, så det er
sikkert at polle hvert minut — også når to workers ser samme forekomst.

Ejerskabet bæres af rutinen selv: ``create_run`` kopierer ``owner_user_id`` fra
rutine-rækken. Intet her rører den globale ejer — det var netop fejlen i
``fire_session_id``, som ville have fyret Michelles opgave i Bjørns samtale.

## Formater (målt i den levende database + editor-kontrakten)

- ``{"interval_minutes": N}``      — hvert N. minut fra rutinens oprettelse
- ``{"seconds": N}``               — hvert N. sekund (kompatibilitet med ældre RoutineEditor)
- ``{"cron": "0 8 * * *"}``        — 5-felters cron i UTC (RoutineEditor)
- ``{"time": "07:00", "weekday": "monday"}`` — ugentlig
- ``{"time": "07:00"}``            — daglig
- ``{"run_at": "<ISO>", "weekdays": [..]}`` — engangs (migrationsformat)

Et ukendt format fyrer ikke. Det er med vilje: en rutine der aldrig kører er
synlig i sin køliste, mens en der kører på et gæt er usynlig.
"""
from __future__ import annotations

import logging
import math
from datetime import UTC, datetime, time, timedelta
from typing import Any, Mapping

from core.runtime import db_routines

logger = logging.getLogger(__name__)

_UGEDAGE: dict[str, int] = {
    "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4,
    "friday": 5, "saturday": 6, "sunday": 7,
    "mandag": 1, "tirsdag": 2, "onsdag": 3, "torsdag": 4,
    "fredag": 5, "lørdag": 6, "søndag": 7,
}

#: Hvor sent en passeret forekomst stadig må fyre. Maskinen kan have været
#: nede; en ugentlig rutine skal kunne indhente inden for et døgn, men ikke
#: fyre en forekomst fra sidste måned.
_VINDUE = timedelta(hours=24)


def _til_dt(vaerdi: object) -> datetime | None:
    tekst = str(vaerdi or "").strip()
    if not tekst:
        return None
    try:
        dt = datetime.fromisoformat(tekst.replace("Z", "+00:00"))
    except (ValueError, TypeError):  # uparsebar tidsstempel = ingen forekomst, ikke en fejl
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _positivt_tal(vaerdi: object) -> float:
    if isinstance(vaerdi, bool) or vaerdi is None:
        return 0.0
    try:
        tal = float(vaerdi)
    except (TypeError, ValueError):  # ikke-numerisk interval = ingen kadence, ikke en fejl
        return 0.0
    if not math.isfinite(tal) or tal <= 0:
        return 0.0
    return tal


def _parse_cron_felt(
    felt: str, lo: int, hi: int, *, soendag_syv: bool = False,
) -> set[int] | None:
    """Parse ét standard cron-felt (*, */n, a, a-b, a-b/n, komma-liste)."""
    vaerdier: set[int] = set()
    for delstreng in felt.split(","):
        delstreng = delstreng.strip()
        if not delstreng:
            return None
        trin = 1
        if "/" in delstreng:
            dele = delstreng.split("/")
            if len(dele) != 2 or not dele[1].isdigit():
                return None
            delstreng, trin = dele[0], int(dele[1])
            if trin <= 0:
                return None
        if delstreng == "*":
            start, slut = lo, hi
        elif "-" in delstreng:
            dele = delstreng.split("-")
            if len(dele) != 2 or not dele[0].isdigit() or not dele[1].isdigit():
                return None
            start, slut = int(dele[0]), int(dele[1])
            if start > slut or start < lo or slut > hi:
                return None
        else:
            if not delstreng.isdigit():
                return None
            start = slut = int(delstreng)
            if start < lo or start > hi:
                return None
        for v in range(start, slut + 1, trin):
            vaerdier.add(0 if (soendag_syv and v == 7) else v)
    return vaerdier or None


def _seneste_cron_forekomst(expr: str, *, now: datetime) -> datetime | None:
    """Seneste forekomst af et 5-felters UTC-cron-udtryk på eller før ``now``.

    Standard Vixie-semantik: hvis både dag-i-måned og ugedag er begrænset
    (ingen er ``*``), matcher dagen hvis ÉN af dem rammer; ellers skal begge
    ramme. Søger 32 dage tilbage (dækker ugentlige og månedlige planer).
    """
    dele = expr.split()
    if len(dele) != 5:
        return None
    min_raw, time_raw, dom_raw, mdr_raw, dow_raw = dele
    minutter = _parse_cron_felt(min_raw, 0, 59)
    timer = _parse_cron_felt(time_raw, 0, 23)
    dage_i_mdr = _parse_cron_felt(dom_raw, 1, 31)
    maaneder = _parse_cron_felt(mdr_raw, 1, 12)
    ugedage = _parse_cron_felt(dow_raw, 0, 7, soendag_syv=True)
    if not (minutter and timer and dage_i_mdr and maaneder and ugedage):
        return None

    dom_fri = dom_raw == "*"
    dow_fri = dow_raw == "*"
    sorterede_timer = sorted(timer, reverse=True)
    sorterede_minutter = sorted(minutter, reverse=True)
    nu_min = now.replace(second=0, microsecond=0)

    for dage in range(0, 32):
        dag = (nu_min - timedelta(days=dage)).date()
        if dag.month not in maaneder:
            continue
        cron_dow = dag.isoweekday() % 7  # søndag=0, mandag=1 .. lørdag=6
        dom_ok = dag.day in dage_i_mdr
        dow_ok = cron_dow in ugedage
        if not dom_fri and not dow_fri:
            if not (dom_ok or dow_ok):
                continue
        elif not (dom_ok and dow_ok):
            continue

        for h in sorterede_timer:
            if dage == 0 and h > nu_min.hour:
                continue
            for m in sorterede_minutter:
                if dage == 0 and h == nu_min.hour and m > nu_min.minute:
                    continue
                kandidat = datetime(dag.year, dag.month, dag.day, h, m, tzinfo=UTC)
                if kandidat <= now:
                    return kandidat
    return None


def _seneste_forekomst(
    config: Mapping[str, Any], *, anchor: datetime, now: datetime,
) -> datetime | None:
    """Den seneste planlagte forekomst der ligger på eller før ``now``."""
    interval_min = _positivt_tal(config.get("interval_minutes"))
    interval_sek = interval_min * 60.0 if interval_min > 0 else _positivt_tal(config.get("seconds"))
    if interval_sek >= 1.0:
        if now < anchor:
            return None
        forloebet = (now - anchor).total_seconds()
        if forloebet < interval_sek:
            return None
        antal = int(forloebet // interval_sek)
        return anchor + timedelta(seconds=interval_sek * antal)

    run_at = _til_dt(config.get("run_at"))
    if run_at is not None:
        return run_at if run_at <= now else None

    cron = str(config.get("cron") or "").strip()
    if cron:
        return _seneste_cron_forekomst(cron, now=now)

    tid = str(config.get("time") or "").strip()
    if not tid:
        return None
    try:
        dele = tid.split(":")
    except (AttributeError, TypeError):  # ikke en streng = ingen klokketid
        return None
    try:
        klokken = time(int(dele[0]), int(dele[1]) if len(dele) > 1 else 0)
    except (ValueError, TypeError, IndexError):  # ugyldig klokketid = ingen plan
        return None

    ugedag = str(config.get("weekday") or "").strip().lower()
    maalt_dag = _UGEDAGE.get(ugedag)
    if ugedag and maalt_dag is None:
        # Ukendt ugedagsnavn: hellere intet run end et run på den forkerte dag.
        return None

    # Otte dage tilbage dækker «i dag» plus en hel uge — nok til at finde den
    # seneste forekomst uanset ugedag.
    for dage in range(0, 8):
        dag = (now - timedelta(days=dage)).date()
        if maalt_dag is not None and dag.isoweekday() != maalt_dag:
            continue
        kandidat = datetime.combine(dag, klokken, tzinfo=UTC)
        if kandidat <= now:
            return kandidat
    return None


def _service():
    from core.services.routine_service import RoutineService
    from core.services.routine_types import RoutinePrincipal

    return RoutineService(
        RoutinePrincipal("routine-scheduler", role="system", actor_kind="system")
    )


def fire_due(*, now: datetime | None = None) -> list[str]:
    """Læg et run i kø for hver rutine hvis forekomst er passeret.

    Returnerer id'erne på de rutiner der fik et NYT run. Kaster aldrig: én
    brækket rutine må ikke stoppe de andre brugeres kø.
    """
    nu = now or datetime.now(UTC)
    if nu.tzinfo is None:
        nu = nu.replace(tzinfo=UTC)
    fyrede: list[str] = []
    service = None
    for row in db_routines.list_schedulable_routines():
        routine_id = str(row.get("routine_id") or "")
        ejer = str(row.get("owner_user_id") or "")
        if not routine_id or not ejer:
            continue
        try:
            # En rutine med en oprindelig kilde tidsstyres AF den kilde:
            # `recurring_tasks`/`scheduled_tasks` fyrer den gennem
            # `RoutineTriggerAdapters`. Uden dette led ville den få to runs af
            # samme forekomst — målt 25/10-2026 havde 198 rutiner et sådant
            # link, og cutover var slukket.
            if db_routines.routine_has_legacy_link(routine_id):
                continue
            privat = db_routines.get_routine(routine_id, decrypt_for=ejer)
            if not privat:
                continue
            anchor = _til_dt(row.get("created_at")) or nu
            forekomst = _seneste_forekomst(
                dict(privat.get("trigger_config") or {}), anchor=anchor, now=nu,
            )
            if forekomst is None or (nu - forekomst) > _VINDUE:
                continue
            key = f"schedule:{forekomst.isoformat()}"
            if db_routines.run_exists_for_trigger(
                routine_id=routine_id, idempotency_key=key,
            ):
                continue
            if service is None:
                service = _service()
            service.enqueue_run(routine_id, trigger_key=key)
            fyrede.append(routine_id)
            logger.info(
                "routine_scheduler: %s fyrede forekomst %s (ejer=%s)",
                routine_id, forekomst.isoformat(), ejer,
            )
        except Exception as exc:  # noqa: BLE001 — én rutine må ikke vælte resten
            logger.warning(
                "routine_scheduler: kunne ikke fyre %s: %s",
                routine_id, type(exc).__name__,
            )
    return fyrede
