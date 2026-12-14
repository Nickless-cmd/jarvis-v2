"""Stuck-run liveness and cross-process activity checks for visible runs.

Extracted from ``core/services/visible_runs.py`` (Boy Scout rule) as one
coherent, testable unit. Re-exported from ``visible_runs.py`` for full
backward compatibility.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _stilhed_siden_aktivitet(run_id: str, age_s: float) -> float:
    """Sekunder siden runnet sidst rørte sig — eller alderen, hvis vi intet ved.

    Venteløkkens heartbeat skriver `last_activity_at` hvert 10. sekund, så en
    tur der venter på et menneske er målbart LEVENDE, uanset hvor gammel den er.
    Det er samme regel `run_event_log.last_activity_at` fik 17/10-2026 for
    `stream_sentinel`: mål STILHED, ikke alder.

    Ulaesbar eller manglende tid falder tilbage på alderen — det er det
    konservative svar, for det bevarer zombie-værnet.
    """
    try:
        from core.services.visible_runs_sections.run_control_state import (
            _get_visible_run_control,
        )
        kontrol = _get_visible_run_control(run_id)
        raa = str(kontrol.get("last_activity_at") or "")
        if not raa:
            return age_s
        from datetime import UTC as _UTC, datetime as _dt

        sidst = _dt.fromisoformat(raa.replace("Z", "+00:00"))
        if sidst.tzinfo is None:
            sidst = sidst.replace(tzinfo=_UTC)
        return (_dt.now(_UTC) - sidst).total_seconds()
    except Exception:  # ulaesbar tid: alderen er det konservative svar
        return age_s


def _stuck_run_dom(
    *,
    age_s: float,
    stilhed_s: float,
    still_alive: bool,
    relay_open: bool,
    levende_ude: bool,
) -> tuple[bool, str]:
    """Skal den aktive kørsel ryddes? ``(bool, grund)``.

    Udskilt 22/11-2026, fordi beslutningen var inline i en 7.000-linjers
    generator og derfor ikke kunne testes — og netop derfor kunne den dræbe en
    tur der sad og ventede pænt på et menneske i over ti minutter, uden at
    nogen prøve fangede det.

    ``hung_too_long`` kræver STILHED, ikke alder: siden
    `approval_wait.DEFAULT_APPROVAL_WINDOW_S` følger kortets levetid (3600s)
    kan en lovlig ventetid sagtens overstige ti minutter. Et virkelig dødt run
    holder også op med at røre sig, så stilheden fanger det stadig.
    """
    if (not still_alive) and age_s > 300 and not relay_open and not levende_ude:
        return True, "no_controller"
    if stilhed_s > 600 and not relay_open and not levende_ude:
        return True, "hung_too_long"
    return False, ""


def _lever_i_anden_proces(run_id: str, session_id: str) -> bool:
    """Kører DETTE run stadig — set fra en proces der ikke ejer det? (27/10-2026)

    Hullet den lukker
    -----------------
    Rydde-grenen i ``start_visible_run`` afgør «runnet er dødt» ud fra to
    ting: at run-id'et ikke findes i ``_VISIBLE_RUN_CONTROLLERS`` (in-memory,
    PR. PROCES) og at ``_relay_owns_open_run`` siger nej (også lokal log).
    Et autonomt wakeup-run fødes i `jarvis-runtime` (8011), mens Bjørns tur
    kører i `jarvis-api` (8080). Set fra api-processen er controlleren
    derfor usynlig — grenen rydder slottet og starter et PARALLELT run i
    samme samtale.

    Kilden er den SAMME som `run_guard` læser: `in_flight_runs` — fil +
    flock, ejer = `<pid>:<starttid>`, så et genbrugt pid ikke narrer os.
    Fallback-retning: TRUE ved fejl.
    """
    rid = str(run_id or "").strip()
    sid = str(session_id or "").strip()
    if not rid or not sid:
        return False
    try:
        from core.services import in_flight_runs as ifr

        for post in ifr.levende_koersler(session_id=sid):
            if str(post.get("run_id") or "") == rid:
                return True
        return False
    except Exception as exc:  # noqa: BLE001 — self-safe, se docstringen
        logger.debug("visible_runs: kunne ikke laese den delte journal: %s", exc)
        return True
