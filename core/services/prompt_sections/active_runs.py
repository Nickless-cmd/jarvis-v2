"""Active runs — hvad der kører lige nu, ud over mig selv.

HULLET (målt 28/10-2026). ``cross_session_arc`` er den eneste sektion der
handler om andre sessioner, og den viser FORTIDEN: hvad vi har lavet over de
sidste dage. Intet viste NUTIDEN. Samme dag kl. 17:31 skrev Jarvis «skal jeg
skrive til ham?» om en agent der lukkede side-opgaver — men «ham» var Jarvis
selv i en code-session der kørte samtidig. Brugeren måtte spørge «hvem er
ham?» to gange før det gik op. Kl. 13:22 samme dag blev et autonomt run
dispatchet midt i en levende samtale, uden at nogen af parterne kunne se at
sessionen var i brug.

FORMÅLET ER ORIENTERING, IKKE OVERVÅGNING: jeg skal vide hvor jeg er.

``active``-FLAGET KAN LYVE. Målt 28/10-2026 stod et run fra 27/10 kl. 20:47
stadig ``active: true`` — 1241 minutter gammelt, forladt af en proces der
ikke længere findes. Derfor er flaget aldrig nok alene: hvert flag
kryds-verificeres mod ``visible_runs.status = 'running'``, som er den ægte
sandhed. Et flag uden ``running``-status er en lækage og nævnes ikke som
aktiv — en falsk prompt-sektion er værre end ingen, fordi jeg ville handle
på den.

Procedural — ingen LLM-kald. Self-safe: kaster aldrig, returnerer ``None``.

Awareness-prioritet: 17 — lige over ``cross-session arc`` (18), fordi den
handler om NU hvor arc'en handler om da. Under fejl, narrative-now og
pattern-refleksioner, som skal have budgettet først.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from core.runtime.db import connect

logger = logging.getLogger(__name__)

_CONTROL_PREFIX = "visible_runs.control."

# Loft. QUICK_FACTS-fælden: en sektion uden synligt loft bliver tavst klippet,
# og det der forsvinder er slutningen — altså det nyeste run.
_MAX_RUNS = 3
_MAX_CHARS = 220

# Et run der har kørt længere end agent-loopets eget budget er ikke «hvad der
# sker nu» — det er sandsynligvis hængt. Grænsen matcher
# `agent_worker_runner.DEFAULT_TIMEOUT_S = 4 * 3600.0`, så et legitimt langt
# autonomt run ikke skjules.
_MAX_AGE_MINUTES = 240.0

# Sessioner der ikke er en bruger-samtale, og som derfor ikke kan være «en
# anden session» i nogen meningsfuld forstand.
_IKKE_SESSIONER = frozenset({"__prewarm__"})


def _alder_minutter(streng: object) -> float | None:
    """Alder i minutter fra en ISO-streng, eller None hvis den ikke kan læses."""
    if not streng:
        return None
    try:
        d = datetime.fromisoformat(str(streng))
    except (TypeError, ValueError):  # self-safe: ulæseligt tidsstempel = ukendt alder, ikke en fejl
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=UTC)
    return (datetime.now(UTC) - d).total_seconds() / 60.0


def _kort_alder(minutter: float) -> str:
    m = max(0, int(minutter))
    if m < 60:
        return f"{m} min"
    return f"{m // 60}t {m % 60}m"


def _kort_titel(titel: object, session_id: str) -> str:
    t = str(titel or "").strip()
    if not t:
        return session_id[:16]
    if len(t) > 40:
        t = t[:37].rstrip() + "…"
    return t


_RUN_QUERY = """
    SELECT v.run_id, v.user_id, v.started_at, v.session_id, k.value_json,
           {owner_stamp} AS owner_user_id, c.title
    FROM visible_runs AS v
    CROSS JOIN runtime_state_kv AS k
    LEFT JOIN chat_sessions AS c ON c.session_id = v.session_id
    WHERE v.status = 'running' AND v.run_id <> ''
      AND k.key = ? || v.run_id
    ORDER BY k.rowid
"""


_CURRENT_RUNS = _RUN_QUERY.format(owner_stamp="c.owner_user_id")
# Samme bevis som get_session_owner for en ældre samtale. Undgå et nyt
# opslag pr. opgave og hold både titlen og ejerbeviset i samme læsning.
_MEMBER_RUNS = _RUN_QUERY.format(owner_stamp="""
    CASE WHEN c.session_id IS NOT NULL THEN
        COALESCE(NULLIF(TRIM(c.owner_user_id), ''), (
            SELECT m.user_id FROM chat_messages AS m
            WHERE m.session_id = c.session_id AND m.role = 'user'
              AND m.user_id IS NOT NULL AND m.user_id <> ''
            ORDER BY m.rowid DESC LIMIT 1
        ))
    END
""")


def _aktive_kandidater() -> list[tuple[str, dict, str]]:
    """SQLite vedligeholder den aktive del af indekset i samme transaktion.

    Start på de kørende rækker, slå kontrolpost og titel op i samme læsning.
    Bevar kontrolposternes rækkefølge ved ens tidsstempler. Som i
    session_access.maa_laese_session har ejerrollen overblik på tværs.
    Andre skal kunne læse både opgaven og den tilknyttede samtale.
    """
    from core.identity.session_access import arbejdsrum_for
    from core.identity.workspace_context import current_role, current_user_id, current_workspace_name

    owner = current_role() == "owner"
    workspace = current_workspace_name()
    if not owner:
        user = current_user_id()
        if not user or not workspace or arbejdsrum_for(user) != workspace:
            return []
    with connect() as conn:
        query = _CURRENT_RUNS if owner else _MEMBER_RUNS
        rows = conn.execute(query, (_CONTROL_PREFIX,)).fetchall()
    ud: list[tuple[str, dict, str]] = []
    for row in rows:
        try:
            payload = json.loads(row["value_json"])
        except (TypeError, ValueError):  # En ulæselig kontrolpost må ikke skjule andre gyldige opgaver.
            continue
        if not isinstance(payload, dict) or not payload.get("active"):
            continue
        if not row["session_id"] or payload.get("session_id") != row["session_id"]:
            continue
        if payload.get("run_id") and payload["run_id"] != row["run_id"]:
            continue
        if not owner and not all(
            stamp and arbejdsrum_for(stamp) == workspace
            for stamp in (row["user_id"], row["owner_user_id"])
        ):
            continue
        ud.append((str(row["started_at"] or ""), payload, str(row["title"] or "")))
    return ud


def active_runs_section(session_id: str | None = None) -> str | None:
    """Andre sessioner der kører lige nu, eller ``None`` når der ikke gør.

    ``None`` — ikke en tom streng og ikke en «0 runs»-linje — fordi en sektion
    der altid er der bliver støj jeg lærer at springe over.

    Uden ``session_id`` returneres ``None``: jeg kan ikke sige hvad der er
    «andre», hvis jeg ikke ved hvor jeg selv er. At gætte ville være værre end
    at tie.
    """
    try:
        egen = str(session_id or "").strip()
        if not egen or egen in _IKKE_SESSIONER:
            return None

        fundet: list[tuple[float, str, str, str]] = []
        for started, payload, titel in _aktive_kandidater():
            alder = _alder_minutter(payload.get("last_activity_at") or started)
            if alder is None or alder > _MAX_AGE_MINUTES:
                continue  # for gammel til at være «nu»
            sess = str(payload.get("session_id") or "")
            if not sess or sess == egen:
                continue  # det er mig — det ved jeg godt
            lane = str(payload.get("lane") or "primary")
            fundet.append((alder, sess, lane, titel))

        if not fundet:
            return None

        fundet.sort(key=lambda x: x[0])
        vist = fundet[:_MAX_RUNS]

        linjer = [f"Andre sessioner kører nu ({len(fundet)}):"]
        for alder, sess, lane, titel in vist:
            linjer.append(
                f"- «{_kort_titel(titel, sess)}» · {lane} · "
                f"{_kort_alder(alder)}"
            )
        if len(fundet) > len(vist):
            linjer.append(f"- …og {len(fundet) - len(vist)} mere")

        tekst = "\n".join(linjer)
        if len(tekst) > _MAX_CHARS:
            tekst = tekst[: _MAX_CHARS - 1].rstrip() + "…"
        return tekst
    except Exception as exc:  # self-safe: en sektions-fejl må ikke vælte prompten
        logger.debug("active_runs: sektionen kunne ikke bygges: %s", exc)
        return None
