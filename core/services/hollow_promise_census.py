"""Optælling af tomme løfter — så Centralen kan SE Jarvis' værste mønster.

Bjørn 5/9-2026: «Centralen skal kunne tælle de tomme løfter.» Indtil nu kunne
den kun se `empty_completion/silent_cutoff` — «tur UDEN svar». Men det Bjørn
faktisk oplever er en tur MED et svar, der annoncerer et skridt og stopper før
det tages. Den dag registrerede Centralen ÉN hændelse mod ~29 tomme ture.

To kilder, med vilje:

1. **Værnets egne hændelser** (`runtime.hollow_promise_detected/_outcome`) —
   hvad der blev GREBET, og om nudget virkede.
2. **Folketællingen** (denne fil) — en indikator, målt uafhængigt af værnet
   ved at sammenholde `chat_messages` med `visible_runs`. En tur tæller som tom
   hvis der ikke blev kaldt ét eneste værktøj mellem turens bruger-/run-grænse
   og svaret, OG svaret lover en handling.

Forskellen mellem de to er IKKE en ægte mængdedifference (populationerne
overlapper kun delvist og er ikke run-matchet), så `escaped` er `None`.

Ingen ny sandhed opfindes — begge tabeller findes i forvejen (Eventbus-reglen:
Centralen læser projektioner, den opfinder ikke en anden sandhed).

Selv-sikker: enhver fejl → tomt resultat, aldrig en exception opad.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

from core.identity.samtale_scope import aktuel_samtale_workspace
from core.runtime.db_core import connect

# Beskeder skrevet efter 14/12-2026 bærer entydigt `run_id` fra skriveøjeblikket.
# Ældre rækker uden `run_id` (eller skemaer uden kolonnen) falder tilbage på
# tidsmæssig tilnærmelse i samme session (`ORDER BY started_at DESC LIMIT 1`),
# så historiske ture bevares uden dobbeltoptælling fra et JOIN.
_MODEL_FOR_MSG_LEGACY = """(
    SELECT r.model FROM visible_runs r
    WHERE r.session_id = m.session_id AND m.created_at BETWEEN r.started_at AND r.finished_at
    ORDER BY r.started_at DESC LIMIT 1)"""

_MODEL_FOR_MSG_RUN_ID = f"""(
    CASE
        WHEN COALESCE(m.run_id, '') != '' THEN (
            SELECT r.model FROM visible_runs r WHERE r.run_id = m.run_id LIMIT 1
        )
        ELSE {_MODEL_FOR_MSG_LEGACY}
    END)"""

# Blev der kaldt ét eneste værktøj mellem brugerens besked og dette svar?
# Nedre grænse = seneste bruger-besked FØR svaret, men aldrig tidligere end
# starten af det run svaret hører til. Autonome runs har ingen bruger-række;
# den gamle `COALESCE(..., '')` gjorde grænsen til «begyndelsen af tiden», så
# run A's værktøjer frikendte run B i samme session (13/12-2026).
_RUN_START_LEGACY = """(
    SELECT r.started_at FROM visible_runs r
    WHERE r.session_id = m.session_id AND m.created_at BETWEEN r.started_at AND r.finished_at
    ORDER BY r.started_at DESC LIMIT 1)"""

_RUN_START_RUN_ID = f"""(
    CASE
        WHEN COALESCE(m.run_id, '') != '' THEN (
            SELECT r.started_at FROM visible_runs r WHERE r.run_id = m.run_id LIMIT 1
        )
        ELSE {_RUN_START_LEGACY}
    END)"""

_TOOLS_SINCE_USER_LEGACY = f"""(
    SELECT COUNT(*) FROM chat_messages t
    WHERE t.session_id = m.session_id AND t.role = 'tool'
      AND t.created_at > MAX(
            COALESCE((
              SELECT MAX(u.created_at) FROM chat_messages u
              WHERE u.session_id = m.session_id AND u.role = 'user'
                AND u.created_at < m.created_at), ''),
            COALESCE({_RUN_START_LEGACY}, ''))
      AND t.created_at < m.created_at)"""

_TOOLS_RUN_ID = f"""(
    CASE
        WHEN COALESCE(m.run_id, '') != '' THEN (
            SELECT COUNT(*) FROM chat_messages t
            WHERE t.run_id = m.run_id AND t.role = 'tool'
              AND t.created_at < m.created_at
        )
        ELSE {_TOOLS_SINCE_USER_LEGACY}
    END)"""


def _census_queries(use_run_id: bool) -> tuple[str, str, str]:
    model_sql = _MODEL_FOR_MSG_RUN_ID if use_run_id else _MODEL_FOR_MSG_LEGACY
    tools_sql = _TOOLS_RUN_ID if use_run_id else _TOOLS_SINCE_USER_LEGACY
    run_start_sql = _RUN_START_RUN_ID if use_run_id else _RUN_START_LEGACY
    census_sql = f"""
SELECT {model_sql} AS model,
       COUNT(*) AS ture,
       SUM(CASE WHEN {tools_sql} = 0 THEN 1 ELSE 0 END) AS uden_vaerktoej
FROM chat_messages m
WHERE m.role = 'assistant' AND m.workspace_name = ? AND m.created_at >= ? AND model IS NOT NULL
GROUP BY model
ORDER BY ture DESC
"""
    toolless_sql = f"""
SELECT {model_sql} AS model, m.content AS content
FROM chat_messages m
WHERE m.role = 'assistant' AND m.workspace_name = ? AND m.created_at >= ? AND model IS NOT NULL
  AND {tools_sql} = 0
"""
    unmatched_sql = f"""
SELECT COUNT(*) FROM chat_messages m
WHERE m.role = 'assistant' AND m.workspace_name = ? AND m.created_at >= ?
  AND {run_start_sql} IS NULL
"""
    return census_sql, toolless_sql, unmatched_sql


def _has_run_id_column(conn: Any) -> bool:
    cols = {row[1] for row in conn.execute("PRAGMA table_info(chat_messages)")}
    return "run_id" in cols


def _since(hours: int) -> str:
    """ISO-UTC-grænse. DB'en gemmer `2026-09-05T16:20:19.213749+00:00`, så en
    ren `datetime('now')`-sammenligning rammer ved siden af — den fælde har
    kostet en hel fejlkonklusion før (se hukommelsen om query-fælden)."""
    from datetime import UTC, datetime, timedelta
    return (datetime.now(UTC) - timedelta(hours=max(int(hours), 1))).isoformat()


def census(hours: int = 24) -> dict[str, Any]:
    """Indikator pr. model, manglende runmatch og værnets egne tal. Self-safe."""
    try:
        from core.services.hollow_promise_guard import is_promise_of_action
    except Exception:
        return {"models": [], "window_hours": int(hours), "available": False}

    grænse = _since(hours)
    ws = aktuel_samtale_workspace()
    if not ws:
        grebet = _guard_counts(grænse, ws)
        return {
            "available": True,
            "window_hours": int(hours),
            "models": [],
            "hollow_total": 0,
            "unmatched_run_messages": None,
            "guard_detected": grebet["detected"],
            "guard_resolved": grebet["resolved"],
            "guard_scope": "workspace",
            # Intet workspace = intet at sammenligne. `None`, ikke 0.
            "escaped": None,
            "sources_consistent": False,
        }
    pr_model: dict[str, dict[str, int]] = {}
    try:
        with connect() as conn:
            census_sql, toolless_sql, unmatched_sql = _census_queries(
                _has_run_id_column(conn)
            )
            unmatched = int(conn.execute(unmatched_sql, (ws, grænse)).fetchone()[0])
            for model, ture, uden in conn.execute(census_sql, (ws, grænse)):
                pr_model[str(model or "?")] = {
                    "turns": int(ture or 0),
                    "toolless": int(uden or 0),
                    "hollow": 0,
                }
            # Løfte-filteret kan ikke udtrykkes i SQL — teksten skal gennem
            # mønstret. Kun de værktøjsløse ture hentes, så det er en lille mængde.
            for model, content in conn.execute(toolless_sql, (ws, grænse)):
                nøgle = str(model or "?")
                if nøgle in pr_model and is_promise_of_action(str(content or "")):
                    pr_model[nøgle]["hollow"] += 1
    except Exception:
        return {"models": [], "window_hours": int(hours), "available": False}

    modeller = []
    for navn, tal in sorted(pr_model.items(), key=lambda kv: -kv[1]["turns"]):
        ture = tal["turns"] or 1
        modeller.append({
            "model": navn,
            "turns": tal["turns"],
            "hollow": tal["hollow"],
            "hollow_pct": round(100.0 * tal["hollow"] / ture, 1),
        })

    grebet = _guard_counts(grænse, ws)
    tomme = sum(m["hollow"] for m in modeller)
    # MÅLT 12/12-2026: de to kilder tæller IKKE samme mængde. Folketællingen
    # tæller værktøjsløse svar der matcher `is_promise_of_action`; værnet
    # tæller sine egne fyringer, hvis betingelse er bredere og en anden.
    # Målt: 24 t gav 18 løfter mod 5 fyringer («13 slap forbi»), mens 7 døgn
    # gav ca. 135 løfter mod 238 fyringer — differencen bliver NEGATIV.
    # Den gamle `max(..., 0)` gjorde den uenighed til «nul slap forbi»: samme
    # adfærd, modsatrettet konklusion, alt efter hvilket vindue man kiggede i.
    # Derfor er `escaped` ALTID `None` indtil et run_id-match mellem de to
    # populationer findes (side-82da7dd782 / side-af453b29a5).
    return {
        "available": True,
        "window_hours": int(hours),
        "models": modeller,
        "hollow_total": tomme,
        "unmatched_run_messages": unmatched,
        "guard_detected": grebet["detected"],
        "guard_resolved": grebet["resolved"],
        "guard_scope": "workspace",
        # `None` = ikke målbart. Der findes intet identitetsmatch mellem
        # populationerne: census tæller værktøjsløse svar, mens værnet fyrer
        # også når der er kaldt værktøjer tidligere i turen. Begge er nu
        # workspace-afgrænsede, men differencen er stadig hverken loft eller
        # gulv — og et fortegnsskift mellem vinduer er artefakt.
        "escaped": None,
        "sources_consistent": False,
    }


# ── Spor-klassifikation: annonceret → forsøgt → afsluttet → tomt/fejlet → anvendt → leveret ──
#
# Mandat 29/12-2026 (chatgpt, bjorn-20261229-a54a96df-3fund): Jarvis sagde at
# der intet kald var bag løftet, og at det var hans turstruktur alene. Sporene
# understøttede det ikke. En ren sprogtest er for bred: den rammer også «Jeg
# ser det samme som dig.» og «Jeg finder det rimeligt.».
#
# Klassifikatoren læser de EKSISTERENDE spor — tool.completed-events (bærer
# run_id, tool, status) og chat_messages-rækker (role=tool) — og svarer på
# «brugte du værktøjet, eller gav det tomt resultat?» uden at gætte.
#
# Tilstandene er en KÆDE, ikke en dom: hvert led kan kun bekræftes af sit eget
# spor. Mangler sporet, er svaret «ukendt» — aldrig «nej».

#: Rækkefølgen er kæden. Et led kan ikke springes over.
SPOR_TILSTANDE = (
    "annonceret",   # svaret lover en handling (sprogtest)
    "forsoegt",     # tool.invoked eller et tool-kald er registreret
    "afsluttet",    # tool.completed med ok-status
    "tomt_eller_fejlet",  # tool.completed med fejl-status eller tomt resultat
    "gemt",         # svaret er persisteret i chat_messages — ikke bevis for levering
    "anvendt",      # resultatet indgik i næste modelkald — kræver selvstændigt bevis
    "leveret",      # svaret nåede brugeren — kræver klient-kvittering
)

#: Statusser der betyder «kaldet lykkedes» — samme mængde som
#: `tool_call_telemetry._OK_STATUSSER`, så de to målinger ikke kan blive uenige.
_OK_STATUSSER = frozenset({"ok", "accepted", "completed", "noop"})


def _tool_events_for_run(conn: Any, run_id: str) -> list[dict[str, Any]]:
    """Alle tool.completed-events for ét run, i tidsorden. Self-safe."""
    if not str(run_id or "").strip():
        return []
    try:
        rows = conn.execute(
            "SELECT payload_json, created_at FROM events "
            "WHERE kind = 'tool.completed' "
            "AND CASE WHEN json_valid(payload_json) "
            "         THEN json_extract(payload_json, '$.run_id') "
            "         ELSE NULL END = ? "
            "ORDER BY id",
            (str(run_id),),
        ).fetchall()
    except Exception as exc:  # self-safe: en ulæselig events-tabel giver «ingen spor», ikke en exception
        logger.debug("hollow_promise_census: kunne ikke læse tool-events: %s", exc)
        return []
    ud: list[dict[str, Any]] = []
    for payload_json, created_at in rows:
        try:
            import json as _json
            p = _json.loads(str(payload_json or "{}"))
        except Exception as exc:  # én ødelagt payload må ikke vælte opslaget
            logger.debug("hollow_promise_census: ødelagt payload: %s", exc)
            continue
        if isinstance(p, dict):
            ud.append({**p, "created_at": str(created_at or "")})
    return ud


def _tool_invoked_for_run(conn: Any, run_id: str) -> list[dict[str, Any]]:
    """tool.invoked-events for ét run — et forsøg, ikke et afsluttet kald.

    Kun ``tool.completed`` beviser at kaldet blev gennemført. Et afbrudt
    forsøg efterlader kun ``tool.invoked`` og skal tælle som forsøgt uden at
    blive til afsluttet eller succes (chatgpt, 29/12-2026, PR #71).
    """
    if not str(run_id or "").strip():
        return []
    try:
        rows = conn.execute(
            "SELECT payload_json, created_at FROM events "
            "WHERE kind = 'tool.invoked' "
            "AND CASE WHEN json_valid(payload_json) "
            "         THEN json_extract(payload_json, '$.run_id') "
            "         ELSE NULL END = ? "
            "ORDER BY id",
            (str(run_id),),
        ).fetchall()
    except Exception as exc:  # self-safe: en ulæselig events-tabel giver «ingen spor», ikke en exception
        logger.debug("hollow_promise_census: kunne ikke læse tool.invoked-events: %s", exc)
        return []
    ud: list[dict[str, Any]] = []
    for payload_json, created_at in rows:
        try:
            import json as _json
            p = _json.loads(str(payload_json or "{}"))
        except Exception as exc:  # én ødelagt payload må ikke vælte opslaget
            logger.debug("hollow_promise_census: ødelagt payload: %s", exc)
            continue
        if isinstance(p, dict):
            ud.append({**p, "created_at": str(created_at or "")})
    return ud


def _tool_rows_for_run(conn: Any, run_id: str) -> list[dict[str, Any]]:
    """chat_messages-rækker med role=tool for ét run. Self-safe.

    Skemaet har ingen ``tool_name``-kolonne (målt 29/12-2026, PR #71): et
    SELECT på den fejlede og gjorde hver tool-række usynlig (1 → 0). Rækken
    bærer kun sit indhold og sit tidspunkt.
    """
    if not str(run_id or "").strip():
        return []
    try:
        rows = conn.execute(
            "SELECT content, created_at FROM chat_messages "
            "WHERE role = 'tool' AND run_id = ? ORDER BY created_at",
            (str(run_id),),
        ).fetchall()
    except Exception as exc:  # self-safe: en ulæselig chat_messages-tabel giver «ingen spor»
        logger.debug("hollow_promise_census: kunne ikke læse tool-rækker: %s", exc)
        return []
    return [
        {"content": str(r[0] or ""), "created_at": str(r[1] or "")}
        for r in rows
    ]


def klassificer_spor(run_id: str, *, final_text: str = "", conn: Any = None) -> dict[str, Any]:
    """Klassificér ét runs spor gennem kæden. Returnerer tilstand + bevis.

    Kontrakten: hvert led kræver sit EGET spor. Mangler sporet → «ukendt».
    Et tomt resultat er ikke det samme som et fejlet kald, og et afsluttet
    kald er ikke det samme som at resultatet blev ANVENDT eller LEVERET.

    Self-safe: enhver fejl → tilstand «ukendt» med grund.
    """
    from core.services.hollow_promise_guard import is_promise_of_action

    rid = str(run_id or "").strip()
    if not rid:
        return {"run_id": "", "tilstand": "ukendt", "grund": "intet run_id",
                "bevis": {}, "kæde": {}}

    egen_conn = conn is None
    try:
        if egen_conn:
            conn = connect()
        events = _tool_events_for_run(conn, rid)
        invoked = _tool_invoked_for_run(conn, rid)
        rows = _tool_rows_for_run(conn, rid)
    except Exception as exc:
        return {"run_id": rid, "tilstand": "ukendt", "grund": f"kunne ikke læse spor: {exc}",
                "bevis": {}, "kæde": {}}

    kæde: dict[str, bool] = {t: False for t in SPOR_TILSTANDE}

    # 1. annonceret — kun hvis teksten faktisk lover en handling.
    kæde["annonceret"] = bool(final_text) and is_promise_of_action(str(final_text))

    # 2. forsøgt — et tool-kald er registreret (completed-event, tool.invoked
    #    eller tool-række). Kun tool.invoked beviser forsøget, ikke udfaldet.
    kæde["forsoegt"] = bool(events) or bool(invoked) or bool(rows)

    # 3. afsluttet — mindst ét completed-event med ok-status.
    ok_events = [e for e in events if str(e.get("status") or "").strip().lower() in _OK_STATUSSER]
    kæde["afsluttet"] = bool(ok_events)

    # 4. tomt/fejlet — completed med fejl-status, ELLER en tool-række med tomt indhold.
    fejl_events = [e for e in events if str(e.get("status") or "").strip().lower() not in _OK_STATUSSER]
    tomme_rows = [r for r in rows if not r["content"].strip()]
    kæde["tomt_eller_fejlet"] = bool(fejl_events) or bool(tomme_rows)

    # 5. gemt — en assistant-række for runnet er persisteret i chat_messages.
    #    Det beviser at rækken findes, ikke at den nåede brugeren.
    gemt = False
    try:
        svar = conn.execute(
            "SELECT COUNT(*) FROM chat_messages WHERE role = 'assistant' AND run_id = ?",
            (rid,),
        ).fetchone()
        gemt = bool(svar and int(svar[0] or 0) > 0)
    except Exception as exc:  # self-safe: kan «gemt» ikke måles, er svaret nej — ikke en exception
        logger.debug("hollow_promise_census: kunne ikke måle gemt: %s", exc)
        gemt = False
    kæde["gemt"] = gemt

    # 6. anvendt — «medtaget i næste modelkald». En assistant-række efter
    #    tool-rækken er IKKE belæg for at resultatet indgik i det næste kald
    #    (chatgpt, 29/12-2026, PR #71). Uden et selvstændigt spor er svaret ukendt.
    kæde["anvendt"] = False

    # 7. leveret — «nåede brugeren». En persisteret række er «gemt», ikke
    #    «leveret»: levering kræver en klient-kvittering, og uden den er svaret ukendt.
    kæde["leveret"] = False

    bevis = {
        "events": len(events),
        "ok_events": len(ok_events),
        "fejl_events": len(fejl_events),
        "invoked": len(invoked),
        "tool_rows": len(rows),
        "tomme_rows": len(tomme_rows),
        "tool_names": sorted({str(e.get("tool") or "") for e in events if e.get("tool")}),
    }

    # Tilstanden er det SIDSTE led i kæden der er bekræftet. Leddene er ikke
    # en stram sekvens: et kald kan fejle uden at være «afsluttet», og et svar
    # kan være leveret uden at resultatet blev «anvendt». Vi vælger derfor det
    # sidste bekræftede led — og «ukendt» kun når INTET led er bekræftet.
    sidste = "ukendt"
    for t in SPOR_TILSTANDE:
        if kæde[t]:
            sidste = t

    # Et løfte UDEN forsøg er den ægte «tomt løfte»-tilstand — ikke «ukendt».
    if kæde["annonceret"] and not kæde["forsoegt"]:
        sidste = "annonceret"

    return {"run_id": rid, "tilstand": sidste, "grund": "", "bevis": bevis, "kæde": kæde}


def _guard_counts(grænse: str, workspace_name: str = "") -> dict[str, int]:
    """Hvad værnet selv greb i samme workspace. Self-safe og fail-closed.

    Nye events bærer `workspace_name` direkte i payloaden; ældre events uden
    feltet matches kun hvis deres `session_id` har beskeder i det workspace.
    Events uden bevisbar workspace-kobling tælles ikke med.
    """
    ud = {"detected": 0, "resolved": 0}
    ws = str(workspace_name or "").strip()
    if not ws:
        return ud
    ws_filter = (
        " AND json_valid(payload_json)"
        " AND ("
        "   json_extract(payload_json, '$.workspace_name') = ?"
        "   OR ("
        "     COALESCE(json_extract(payload_json, '$.workspace_name'), '') = ''"
        "     AND COALESCE(json_extract(payload_json, '$.session_id'), '') != ''"
        "     AND json_extract(payload_json, '$.session_id') IN ("
        "       SELECT session_id FROM chat_messages WHERE workspace_name = ?"
        "     )"
        "   )"
        " )"
    )
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM events WHERE kind = "
                "'runtime.hollow_promise_detected' AND created_at >= ?" + ws_filter,
                (grænse, ws, ws),
            ).fetchone()
            ud["detected"] = int((row or [0])[0] or 0)
            row = conn.execute(
                "SELECT COUNT(*) FROM events WHERE kind = "
                "'runtime.hollow_promise_outcome' AND created_at >= ?"
                + ws_filter
                + " AND json_extract(payload_json, '$.resolved') = 1",
                (grænse, ws, ws),
            ).fetchone()
            ud["resolved"] = int((row or [0])[0] or 0)
    except Exception as exc:  # self-safe: en ulæselig events-tabel giver nul tællinger
        logger.debug("hollow_promise_census: kunne ikke læse guard-events: %s", exc)
    return ud
