"""Central-incidents — persistent log af det Den Intelligente Central GRIBER.

Den in-memory trace-sink (central_trace) er en per-proces ring-buffer der tabes ved
genstart. Incidents (grebne fejl, circuit-breaker-åbninger, flags) skal PERSISTERE så
de kan fanges live + traces begge veje på tværs af processer (jarvis-api + jarvis-runtime)
og overlever genstart. Bjørn (owner) notificeres ved ALVORLIGE; Claude poller tabellen.

Selv-sikker: alle skrive-/læse-fejl sluges (en incident-log må aldrig vælte runtime).
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from core.runtime.db_core import connect

_SEVERITIES = ("info", "warning", "error", "severe")


def _ensure_central_incidents_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS central_incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            cluster TEXT NOT NULL DEFAULT '',
            nerve TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'error',
            severity TEXT NOT NULL DEFAULT 'error',
            message TEXT NOT NULL DEFAULT '',
            run_id TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            resolved INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_central_incidents_unresolved "
        "ON central_incidents (resolved, severity, id DESC)"
    )
    # Stabilt event_id (GPT-review af PR #30, R03): bagudkompatibel
    # migration. Eksisterende kaldere sender intet event_id og bevarer
    # distinkte rækker; kaldere med event_id får idempotent replay —
    # samme event_id returnerer den eksisterende række i stedet for en
    # dublet. Det er IKKE dedup=True, som ville sammenlægge forskellige
    # hændelser for samme (cluster, nerve).
    columns = {row[1] for row in conn.execute(
        "PRAGMA table_info(central_incidents)")}
    if "event_id" not in columns:
        conn.execute(
            "ALTER TABLE central_incidents "
            "ADD COLUMN event_id TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_central_incidents_event_id "
        "ON central_incidents (event_id) WHERE event_id <> ''"
    )


def record_central_incident(
    *,
    cluster: str,
    nerve: str,
    kind: str,
    severity: str = "error",
    message: str = "",
    run_id: str = "",
    session_id: str = "",
    dedup: bool = False,
    ts: datetime | str | None = None,
    event_id: str = "",
) -> int | None:
    """Persistér én incident. Returnerer row-id (eller None ved fejl/dedup). Selv-sikker.

    dedup=True: hvis en åben incident for (cluster, nerve) allerede findes, BUMP den
    (gentaget ×N via bump_open_incident) i stedet for at indsætte en dublet. Til
    flappende/gentagne tilstande (netværks-latens, cheap-lane-failover, run-loops) der
    ellers oversvømmer panelet med snesevis af identiske rækker. Returnerer None ved bump.
    Default False bevarer distinkte rækker (fx config_drift-batch).

    ts: hændelsens faktiske tid, når den kendes og afviger fra
    registreringstiden (fx en genstart, der først opdages ved næste
    heartbeat-tik). Uden ts bruges registreringstiden som hidtil. Et
    ulæseligt ts falder tilbage til registreringstiden frem for at
    opfinde en tid.

    event_id: stabil identitet for ÉN logisk hændelse. Replay med samme
    event_id returnerer den eksisterende row-id (at-least-once levering
    med idempotent effekt), så en kalder kan kvittere sin pending-post
    efter et crash mellem commit og kvittering uden dublet."""
    try:
        sev = severity if severity in _SEVERITIES else "error"
        event_ts = datetime.now(UTC)
        if isinstance(ts, datetime):
            event_ts = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
        elif isinstance(ts, str) and ts:
            try:
                parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                event_ts = parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
            except ValueError:  # ugyldigt tidsstempel — brug nu
                pass
        if dedup and bump_open_incident(
                cluster=cluster, nerve=nerve, run_id=run_id, session_id=session_id):
            return None
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            clean_event_id = str(event_id or "")
            if clean_event_id:
                existing = conn.execute(
                    "SELECT id FROM central_incidents WHERE event_id = ?",
                    (clean_event_id,)).fetchone()
                if existing:
                    return int(existing[0])
            cur = conn.execute(
                "INSERT INTO central_incidents "
                "(ts, cluster, nerve, kind, severity, message, run_id, "
                "session_id, event_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (event_ts.isoformat(), str(cluster or ""), str(nerve or ""),
                 str(kind or "error"), sev, str(message or "")[:1000],
                 str(run_id or ""), str(session_id or ""), clean_event_id),
            )
            return int(cur.lastrowid)
    except Exception:
        return None


def bump_open_incident(
    *, cluster: str, nerve: str, run_id: str = "", session_id: str = "", note: str = "",
) -> bool:
    """Refresh den STÅENDE åbne incident for (cluster, nerve) i stedet for at dedup'e
    en gentagelse til usynlighed. Bumper en recurrence-tæller i message, opdaterer ts +
    seneste run/session, så et GENTAGET problem vises som LIVE og hyppigt i incident-
    panelet (ikke som én støvet incident fra i går). Selv-sikker. Returnerer True hvis
    en åben incident blev opdateret.

    Roden (Bjørn 29. jun): tavse cut-offs blev observeret men incidenten dedup'et væk →
    panelet viste én gammel → så ud som om Centralen ikke fangede det. Den gjorde — men
    skjulte frekvensen. Nu er recurrence + sti synlig."""
    try:
        import re as _re
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            row = conn.execute(
                "SELECT id, message FROM central_incidents WHERE resolved = 0 "
                "AND cluster = ? AND nerve = ? ORDER BY id DESC LIMIT 1",
                (str(cluster or ""), str(nerve or "")),
            ).fetchone()
            if not row:
                return False
            iid = row["id"] if not isinstance(row, tuple) else row[0]
            msg = str((row["message"] if not isinstance(row, tuple) else row[1]) or "")
            m = _re.search(r"\(gentaget ×(\d+)[^)]*\)\s*$", msg)
            if m:
                n = int(m.group(1)) + 1
                base = msg[: m.start()].rstrip()
            else:
                n = 2
                base = msg.rstrip()
            stamp = datetime.now(UTC).isoformat()[11:19]
            tail = f" (gentaget ×{n}, sidst {stamp}{(' · ' + note) if note else ''})"
            new_msg = (base + tail)[:1000]
            conn.execute(
                "UPDATE central_incidents SET ts = ?, run_id = ?, session_id = ?, "
                "message = ? WHERE id = ?",
                (datetime.now(UTC).isoformat(), str(run_id or ""),
                 str(session_id or ""), new_msg, int(iid)),
            )
        return True
    except Exception:
        return False


def list_central_incidents(
    *,
    limit: int = 50,
    unresolved_only: bool = False,
    min_severity: str | None = None,
) -> list[dict[str, Any]]:
    """Læs incidents (nyeste først). Claude poller denne. Selv-sikker → [] ved fejl."""
    try:
        clauses: list[str] = []
        params: list[object] = []
        if unresolved_only:
            clauses.append("resolved = 0")
        if min_severity == "severe":
            clauses.append("severity = 'severe'")
        elif min_severity == "error":
            clauses.append("severity IN ('error', 'severe')")
        elif min_severity == "warning":
            clauses.append("severity IN ('warning', 'error', 'severe')")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            rows = conn.execute(
                f"SELECT * FROM central_incidents {where} ORDER BY id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        result = [dict(r) for r in rows]
        for incident in result:
            if incident["cluster"] == "runtime" and incident["nerve"] == "chat_surface_normalised":
                # Historical guard diagnostics and identifiers may contain private content.
                # Redact the projection only; leave the stored incident and recurrence intact.
                incident["message"] = "jarvis-ui normaliseret"
                incident["run_id"] = ""
                incident["session_id"] = ""
        return result
    except Exception:
        return []


def resolve_central_incident(incident_id: int) -> bool:
    """Markér en incident som håndteret. Selv-sikker."""
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            conn.execute(
                "UPDATE central_incidents SET resolved = 1 WHERE id = ?", (int(incident_id),)
            )
        return True
    except Exception:
        return False


def resolve_central_incidents(*, cluster: str, nerve: str) -> int:
    """Auto-resolve ALLE uløste incidents for én (cluster, nerve). Returnerer antal lukkede.

    Bruges når en tilstand er rettet (fx config-drift forsvundet efter runtime.json-fix) —
    centralen lukker selv de forældede flag i stedet for at lade dem hænge uløst. Selv-sikker.
    """
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            cur = conn.execute(
                "UPDATE central_incidents SET resolved = 1 "
                "WHERE resolved = 0 AND cluster = ? AND nerve = ?",
                (str(cluster or ""), str(nerve or "")),
            )
            return int(cur.rowcount or 0)
    except Exception:
        return 0


def expire_gate_enforce_incidents(*, older_than_hours: float = 2.0) -> int:
    """Auto-luk ULØSTE governance-hændelser (kind='gate_enforce', severity != 'severe') ældre
    end vinduet. Returnerer antal lukkede. Selv-sikker → 0.

    Governance-hændelser er ØJEBLIKKE, ikke defekter: at verifikations-gaten håndhævede for
    tre timer siden er ikke en ÅBEN sag. Men uden udløb hobede de sig op — 931 stod uløste
    10. sep 2026 og voksede ubegrænset, fordi proactivity/verification er den eneste nerve
    uden en selv-løsende modpart (config_drift, central_health og provider_health har alle
    en). Ophobningen fyldte både incident-panelet og `root_causes()`, hvor governance-
    aktivitet blev foreslået "fixet ved kilden" som var den en fejl.

    severity != 'severe' (ikke kun 'info'): historiske rækker fra FØR severity-fixet 10. sep
    ligger med severity='error' og er samme klasse — en gate der håndhævede. Rører ALDRIG
    'severe': en SECURITY-RED (ægte cross-user-lækage) skal stå åben indtil nogen håndterer
    den — den må ikke forsvinde af sig selv.
    """
    try:
        cutoff = (datetime.now(UTC) - timedelta(hours=float(older_than_hours))).isoformat()
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            cur = conn.execute(
                "UPDATE central_incidents SET resolved = 1 "
                "WHERE resolved = 0 AND kind = 'gate_enforce' AND severity <> 'severe' "
                "AND ts < ?",
                (cutoff,),
            )
            return int(cur.rowcount or 0)
    except Exception:
        return 0


def expire_stale_incidents(*, older_than_hours: float = 48.0) -> int:
    """Auto-luk ULØSTE incidents (severity <> 'severe') der ikke er SET i vinduet.

    Samme beslutning som `expire_gate_enforce_incidents`, men for ALLE kinds — ikke kun
    governance-hændelser. Målt 25/9-2026: 583 uløste incidents, hvoraf 22 med severity
    'error' — den ældste fra 19. august. `_status_from` farver Centralen gul ved BLOT én
    uløst error, og ingen af dem havde en selv-løsende modpart. Centralen stod derfor
    strukturelt gul: en stream-stall fra 20/9 farvede «nu» fem dage senere, og en
    ubetydelig 'acted'-log fra august gjorde det samme.

    `ts` er SIDST SET, ikke oprettet: `bump_open_incident` opdaterer den ved gentagelse.
    En incident der ikke er set i 48 timer er derfor ikke en ÅBEN sag — den er historie.
    Gentages fejlen, bumpes rækken og er frisk igen. Håndterede begivenheder (brute-force
    BLOKERET, syslogd AUTO-HEALED) lukkes af samme grund.

    Rører ALDRIG 'severe': en SECURITY-RED (ægte cross-user-lækage) skal stå åben indtil
    nogen håndterer den. Selv-sikker → 0.
    """
    cutoff = (datetime.now(UTC) - timedelta(hours=float(older_than_hours))).isoformat()
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            cur = conn.execute(
                "UPDATE central_incidents SET resolved = 1 "
                "WHERE resolved = 0 AND severity <> 'severe' AND ts < ?",
                (cutoff,),
            )
            return int(cur.rowcount or 0)
    except Exception:  # selv-sikker: retention må aldrig vælte cadencen der kalder den
        return 0


def expire_run_bound_incidents() -> int:
    """Luk ULØSTE incidents hvis RUN er terminalt — en HÆNDELSE, ikke en timer.

    Målt 25/9-2026: alle fire run-bundne error-incidents pegede på runs der stod
    ``completed``/``cancelled``/``recovering`` med ``finished_at`` sat — de farvede «nu»
    for forløb der var slut for timer siden, og ingen kunne gøre noget ved dem. En gate
    der fyrede i et afsluttet run er et ØJEBLIK, ikke en ÅBEN sag. Samme beslutning som
    `expire_gate_enforce_incidents`, men knyttet til runnets livscyklus frem for til et
    tidsvindue: den lukker præcis når forløbet er slut, ikke 48 timer senere.

    Rører ALDRIG 'severe'. Selv-sikker → 0.
    """
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            cur = conn.execute(
                "UPDATE central_incidents SET resolved = 1 "
                "WHERE resolved = 0 AND severity <> 'severe' AND run_id <> '' "
                "AND run_id IN ("
                "SELECT run_id FROM visible_runs "
                "WHERE lower(status) IN ('completed','error','failed','cancelled','done') "
                # Et KØRENDE run har finished_at = '' (tom streng, ikke NULL — kolonnen er
                # NOT NULL). `IS NOT NULL` ville derfor være sandt for ALLE runs og lukke
                # sager midt i et levende forløb. Målt 25/9-2026: 1 kørende run, tom streng.
                "OR (finished_at IS NOT NULL AND finished_at <> ''))"
            )
            return int(cur.rowcount or 0)
    except Exception:  # selv-sikker: udløb må aldrig vælte cadencen der kalder det
        return 0


def expire_orphan_incidents(*, older_than_hours: float = 6.0) -> int:
    """Luk ULØSTE incidents UDEN run-tilknytning der er ældre end vinduet. Selv-sikker → 0.

    Intet levende run bærer dem, og en tur varer minutter — ikke dage. Vinduet er derfor
    6 timer og ikke de 48 som `expire_stale_incidents` bruger for resten: en forældreløs
    incident er enten en TILSTAND (der skal have en modpart — fx `tools/outcome`, som fik
    én 25/9) eller et ØJEBLIK (fx en tavs tur fra i går, hvis kind `turn_without_reply`
    ikke længere skrives af nogen kode). Ingen af delene bliver mere sande af at stå.

    En gentaget fejl bumpes (`bump_open_incident` opdaterer `ts`) og er frisk igen.

    Rører ALDRIG 'severe'. Selv-sikker → 0.
    """
    cutoff = (datetime.now(UTC) - timedelta(hours=float(older_than_hours))).isoformat()
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            cur = conn.execute(
                "UPDATE central_incidents SET resolved = 1 "
                "WHERE resolved = 0 AND severity <> 'severe' "
                "AND (run_id = '' OR run_id IS NULL) AND ts < ?",
                (cutoff,),
            )
            return int(cur.rowcount or 0)
    except Exception:  # selv-sikker: udløb må aldrig vælte cadencen der kalder det
        return 0


def has_unresolved_message(
    *, cluster: str, nerve: str, message: str, within_seconds: int = 3600
) -> bool:
    """True hvis en uløst incident med SAMME besked allerede findes inden for tidsvinduet.

    Dedup-gate (rate-limit): forhindrer at samme drift-besked oprettes igen og igen pr. check.
    Sammenligner på den fulde (trunkerede) besked-streng + tidsvindue. Selv-sikker → False
    (ved fejl hellere oprette end tabe et flag).
    """
    try:
        from datetime import timedelta

        cutoff = (datetime.now(UTC) - timedelta(seconds=int(within_seconds))).isoformat()
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            row = conn.execute(
                "SELECT 1 FROM central_incidents "
                "WHERE resolved = 0 AND cluster = ? AND nerve = ? AND message = ? AND ts >= ? "
                "LIMIT 1",
                (str(cluster or ""), str(nerve or ""), str(message or "")[:1000], cutoff),
            ).fetchone()
            return row is not None
    except Exception:
        return False


def count_unresolved(*, min_severity: str | None = None,
                     exclude_nerve: str | None = None) -> int:
    """Antal uhåndterede incidents (til hurtig live-status). Selv-sikker → 0.

    exclude_nerve: udelad en bestemt nerve fra optællingen. Bruges af central_health så
    self-helbreds-alarmen IKKE tæller SINE EGNE severe self_health-incidents med (ellers
    avler hver alarm den næste — en selv-forstærkende loop).
    """
    try:
        clause = "resolved = 0"
        params: list[object] = []
        if min_severity == "severe":
            clause += " AND severity = 'severe'"
        elif min_severity == "error":
            clause += " AND severity IN ('error', 'severe')"
        elif min_severity == "warning":
            clause += " AND severity IN ('warning', 'error', 'severe')"
        if exclude_nerve:
            clause += " AND nerve <> ?"
            params.append(str(exclude_nerve))
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            return int(conn.execute(
                f"SELECT COUNT(*) FROM central_incidents WHERE {clause}", tuple(params)
            ).fetchone()[0])
    except Exception:
        return 0


def count_open_incidents() -> dict[str, int]:
    """Antal ULØSTE incidents, opdelt — talt i DB, ikke i en klippet liste.

    Målt 4/10-2026: panelet viste altid 12, uanset hvor mange der stod åbne, fordi
    `central_realtime` klipper visnings-listen til 12 FØR der tælles — og
    `unresolved_errors` blev talt i samme klippede vindue. En ægte fejl uden for
    top-12 var derfor usynlig, mens status-farven (regnet på den fulde liste) var
    gul: tal og farve modsagde hinanden. Denne tæller i DB'en i stedet.

    Nøgler: `unresolved`, `errors` (error+severe), `severe`, `governance`
    (kind='gate_enforce'), `fail_open`. Self-safe → {} ved fejl (kalderen falder
    tilbage til listen)."""
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            row = conn.execute(
                "SELECT COUNT(*), "
                "SUM(CASE WHEN severity IN ('error','severe') THEN 1 ELSE 0 END), "
                "SUM(CASE WHEN severity = 'severe' THEN 1 ELSE 0 END), "
                "SUM(CASE WHEN kind = 'gate_enforce' THEN 1 ELSE 0 END), "
                "SUM(CASE WHEN kind = 'fail_open' THEN 1 ELSE 0 END) "
                "FROM central_incidents WHERE resolved = 0"
            ).fetchone()
        return {
            "unresolved": int(row[0] or 0),
            "errors": int(row[1] or 0),
            "severe": int(row[2] or 0),
            "governance": int(row[3] or 0),
            "fail_open": int(row[4] or 0),
        }
    except Exception:  # self-safe: DB nede → {} og kalderen falder tilbage til listen
        return {}


def has_open_incident(*, cluster: str, nerve: str) -> bool:
    """True hvis der allerede findes en uløst incident for (cluster, nerve). Selv-sikker.

    Dedup-gate uafhængig af besked-tekst (bruges af central_health hvor beskeden ændrer sig
    pr. tik, men vi kun vil have ÉN åben self_health-alarm ad gangen)."""
    try:
        with connect() as conn:
            _ensure_central_incidents_table(conn)
            row = conn.execute(
                "SELECT 1 FROM central_incidents "
                "WHERE resolved = 0 AND cluster = ? AND nerve = ? LIMIT 1",
                (str(cluster or ""), str(nerve or "")),
            ).fetchone()
            return row is not None
    except Exception:
        return False
