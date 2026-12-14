"""Emergence — evidence-based pattern detection across recent activity.

Porteret fra jarvis-ai/agent/cognition/emergence.py (2026-05-07).

I modsætning til counterfactuals (modkontrafaktiske hypotheser om hvad
der KUNNE være sket) er emergence EVIDENS-baseret: "der er nu nok data
til at sige noget om hvad der ER ved at ske". Pattern-candidaten passes
gennem apophenia_guard for at undgå overinterpretation.

Fire candidate-typer (samme som original):

  1. issue_cluster_incident — gentagne tool.error/incident events
  2. capability_growth_procedures — stigende cognitive_procedures
  3. direction_drift_decisions — flere recent behavioral_decisions
  4. unifying_problem_blocking — FLERE UAFHÆNGIGE blocked/denied-kilder

Hver candidate scores via apophenia_guard og persisteres i ny tabel
emergent_patterns. Status er én af: candidate, upgraded, downgraded,
rejected (apophenia bestemmer).

V2-tilpasning ift. jarvis-ai original:
- Kilder: events (kind/payload_json), cognitive_procedures,
  behavioral_decisions — alle eksisterende v2-tabeller
- Ingen mind_store-afhængighed — bygger eget patterns-table
- Publiserer pattern_candidate_* events
- Adapterer apophenia_guard.assess_pattern (returnerer dict, ikke dataclass)
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from core.eventbus.bus import event_bus
from core.runtime.db import connect
from core.services.apophenia_guard import assess_pattern

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmergenceCandidate:
    pattern_key: str
    title: str
    summary: str
    evidence_count: int
    base_confidence: float
    competing_explanations: list[str]
    confounders: list[str]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _ensure_table() -> None:
    """Create emergent_patterns table if missing. Idempotent."""
    with connect() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS emergent_patterns (
                pattern_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.0,
                evidence_count INTEGER NOT NULL DEFAULT 0,
                competing_explanations_json TEXT NOT NULL DEFAULT '[]',
                confounders_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'candidate',
                first_detected_at TEXT NOT NULL,
                last_updated_at TEXT NOT NULL,
                evaluation_count INTEGER NOT NULL DEFAULT 1
            )
            """
        )


def _fetch_recent_events(*, window_days: int = 21, limit: int = 2400) -> list[dict[str, Any]]:
    """Pull recent events from the eventbus events table."""
    cutoff = (datetime.now(UTC) - timedelta(days=max(1, window_days))).isoformat()
    try:
        with connect() as c:
            rows = c.execute(
                """
                SELECT kind, payload_json, created_at
                FROM events
                WHERE created_at >= ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (cutoff, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["payload"] = json.loads(d.get("payload_json") or "{}")
            except Exception:
                d["payload"] = {}
            out.append(d)
        return out
    except Exception as exc:
        logger.debug("emergence: fetch events failed: %s", exc)
        return []


def _count_by_kind_prefix(events: list[dict[str, Any]], prefix: str) -> int:
    safe = str(prefix or "").strip().lower()
    if not safe:
        return 0
    return sum(
        1 for e in events
        if str(e.get("kind") or "").strip().lower().startswith(safe)
    )


def _blocked_signals(events: list[dict[str, Any]]) -> dict[str, int]:
    """Antal blocked/rejected-signaler pr. KILD (kind) — ikke pr. forekomst.

    Målt 13/12-2026 på den ægte base: de 2.400 nyeste events spændte 2 timer og
    5 minutter — 0,17 % af de 1.414.715 events som «21 døgn»-vinduet påstod at
    dække. Ti af dem var `heartbeat.initiative_rejected`, og tælleren gav
    «9 blocked/rejected signals suggest a shared root issue» med confidence
    0,81 og status `upgraded`.

    Men de ti er ÉN mekanisme: initiativ-filteret. Det afviser 99-130 gange i
    døgnet, hver dag, med vilkår som «aktiv-synlig-tur» og «spørgsmål». Det er
    filteret der virker — ikke et symptom. Et FÆLLES rodproblem kræver mindst
    to uafhængige kilder; mange gentagelser af én kilde er per definition ét
    problem, ikke et fælles.

    Derfor tælles der pr. kind. De 21 døgn indeholder 21 forskellige
    blocked-agtige kinds (inbox_gate, nexus.operation_denied,
    read_before_write_guard, …), så kravet kan opfyldes — men ikke af ét
    filter alene.
    """
    ud: dict[str, int] = {}
    for e in events:
        kind = str(e.get("kind") or "").strip()
        lav = kind.lower()
        if "blocked" in lav or "denied" in lav or "rejected" in lav:
            ud[kind] = ud.get(kind, 0) + 1
            continue
        payload = e.get("payload") or {}
        if not isinstance(payload, dict):
            continue
        decision = str(payload.get("decision") or "").strip().lower()
        if decision in {"blocked", "deny", "denied", "reject"}:
            noegle = f"{kind}#decision={decision}"
            ud[noegle] = ud.get(noegle, 0) + 1
    return ud


def _window_span_minutes(events: list[dict[str, Any]]) -> float:
    """Hvor mange minutter events-listen FAKTISK dækker.

    Vinduet er et rækkeantal (`limit=2400`), ikke en tid. Uden denne måling kan
    en summary påstå «21 days» om to timers historie.
    """
    ts: list[datetime] = []
    for e in events:
        try:
            ts.append(datetime.fromisoformat(str(e.get("created_at") or "")))
        except (TypeError, ValueError):
            # En række uden læsbar tidsstempel kan ikke indgå i spændet. Den
            # springes over, så spændet bliver SMALLERE end virkeligheden —
            # aldrig større. Retningen er valgt: et for lille spænd gør
            # summary'en forsigtig, et for stort gør den til en løgn.
            continue
    if len(ts) < 2:
        return 0.0
    return (max(ts) - min(ts)).total_seconds() / 60.0


def _fetch_procedures_count(*, window_days: int = 21) -> int:
    """Tæl rutiner der er NYE i vinduet og faktisk blevet vist eller pinnet.

    Målt 13/11-2026: tabellen havde 27 rækker og ALLE 27 var skrald —
    «Sådan: Titel», «Sådan: Skriv», «Sådan: Jarvis» — med `hit_count = 0`.
    `hit_count` sættes kun af `match_procedures_for_text`, og den funktion
    havde nul kaldere i hele træet. Et rækkeantal i en bank ingen læser måler
    ikke evner: mønsteret «Capability Growth» reklamerede med confidence 1.00
    på 27 ulæste rækker.

    To krav, og begge er nødvendige:

    * `hit_count > 0 OR pinned = 1` — en række nogen har set, eller som jeg
      bevidst har pinnet. Ulæste, upinnede rækker er ikke evidens.
    * `created_at` inden for vinduet — et DELTA, ikke et niveau. Uden det
      fyrer mønsteret på et gammelt lager der ikke har ændret sig, og ordet
      «growth» beskriver noget der ikke er sket. Det var fix 3, som de
      afviste forslag pegede på, og som stod uafsluttet indtil nu.
    """
    cutoff = (datetime.now(UTC) - timedelta(days=window_days)).isoformat()
    try:
        with connect() as c:
            row = c.execute(
                "SELECT COUNT(*) AS n FROM cognitive_procedures "
                "WHERE deleted = 0 AND (hit_count > 0 OR pinned = 1) "
                "AND created_at >= ?",
                (cutoff,),
            ).fetchone()
        return int(row["n"]) if row else 0
    except Exception:
        return 0


def _fetch_decisions_count(*, window_days: int = 21) -> int:
    cutoff = (datetime.now(UTC) - timedelta(days=window_days)).isoformat()
    try:
        with connect() as c:
            row = c.execute(
                "SELECT COUNT(*) AS n FROM behavioral_decisions WHERE created_at >= ?",
                (cutoff,),
            ).fetchone()
        return int(row["n"]) if row else 0
    except Exception:
        return 0


def _detect_candidates(*, window_days: int = 21) -> list[EmergenceCandidate]:
    events = _fetch_recent_events(window_days=window_days)
    candidates: list[EmergenceCandidate] = []

    # 1. Incident clusters — events starting with tool.error or incident
    incidentish = (
        _count_by_kind_prefix(events, "tool.error")
        + _count_by_kind_prefix(events, "incident")
    )
    if incidentish >= 3:
        candidates.append(
            EmergenceCandidate(
                pattern_key="issue_cluster_incident",
                title="Repeated Incident Cluster",
                summary=f"{incidentish} incident-like events in the recent window.",
                evidence_count=incidentish,
                base_confidence=min(0.95, 0.34 + (incidentish / 18.0)),
                competing_explanations=["normal_noise", "one-off_provider_outage"],
                confounders=[],
            )
        )

    # 2. Capability growth — NYE rutiner der faktisk er blevet vist eller pinnet.
    # Summary sagde tidligere «indicate expanding stable capability» om et rent
    # NIVEAU. Det var en påstand om vækst uden at noget var målt som en ændring.
    proc_count = _fetch_procedures_count(window_days=window_days)
    if proc_count >= 5:
        candidates.append(
            EmergenceCandidate(
                pattern_key="capability_growth_procedures",
                title="Capability Growth",
                summary=(
                    f"{proc_count} new procedures shown or pinned "
                    f"in the last {window_days} days."
                ),
                evidence_count=proc_count,
                base_confidence=min(0.9, 0.3 + (proc_count / 24.0)),
                competing_explanations=["duplicate_procedures"],
                confounders=[],
            )
        )

    # 3. Direction drift — recent behavioral_decisions count
    decision_count = _fetch_decisions_count(window_days=window_days)
    if decision_count >= 4:
        candidates.append(
            EmergenceCandidate(
                pattern_key="direction_drift_decisions",
                title="Decision Volume",
                # Målt 13/11-2026: tælleren måler VOLUMEN, ikke retning —
                # «evolving direction» var en påstand intet i koden kan indfri
                # (den kan ikke skelne drift fra short_term_task_spike).
                # Summary siger nu kun hvad der er målt.
                summary=(
                    f"{decision_count} behavioral decisions created "
                    f"in the last {window_days} days — volume only; "
                    f"no direction or drift is measured."
                ),
                evidence_count=decision_count,
                base_confidence=min(0.88, 0.28 + (decision_count / 20.0)),
                competing_explanations=["short_term_task_spike"],
                confounders=[],
            )
        )

    # 4. Unifying blocked problem — kræver FLERE uafhængige kilder.
    blocked_by_kind = _blocked_signals(events)
    if len(blocked_by_kind) >= 3:
        top = sorted(blocked_by_kind.items(), key=lambda kv: -kv[1])
        span_min = _window_span_minutes(events)
        candidates.append(
            EmergenceCandidate(
                pattern_key="unifying_problem_blocking",
                title="Hidden Unifying Problem",
                summary=(
                    f"{len(blocked_by_kind)} distinct blocked/rejected sources in a "
                    f"{span_min:.0f}-minute window (top: "
                    f"{', '.join(k for k, _ in top[:3])}) — possible shared root issue."
                ),
                evidence_count=len(blocked_by_kind),
                base_confidence=min(0.9, 0.32 + (len(blocked_by_kind) / 22.0)),
                competing_explanations=["temporary_policy_strictness"],
                confounders=[],
            )
        )

    return candidates


def _create_or_update_pattern(
    *,
    pattern_key: str,
    title: str,
    summary: str,
    confidence: float,
    evidence_count: int,
    competing_explanations: list[str],
    confounders: list[str],
    status: str,
) -> dict[str, Any]:
    """Insert or update a pattern row. Returns the persisted row."""
    _ensure_table()
    now = _now_iso()
    with connect() as c:
        existing = c.execute(
            "SELECT * FROM emergent_patterns WHERE pattern_key = ?",
            (pattern_key,),
        ).fetchone()
        if existing:
            c.execute(
                """
                UPDATE emergent_patterns SET
                    title = ?, summary = ?, confidence = ?,
                    evidence_count = ?, competing_explanations_json = ?,
                    confounders_json = ?, status = ?,
                    last_updated_at = ?, evaluation_count = evaluation_count + 1
                WHERE pattern_key = ?
                """,
                (
                    title, summary, float(confidence), int(evidence_count),
                    json.dumps(competing_explanations or []),
                    json.dumps(confounders or []),
                    status, now, pattern_key,
                ),
            )
        else:
            c.execute(
                """
                INSERT INTO emergent_patterns
                (pattern_key, title, summary, confidence, evidence_count,
                 competing_explanations_json, confounders_json, status,
                 first_detected_at, last_updated_at, evaluation_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    pattern_key, title, summary, float(confidence),
                    int(evidence_count),
                    json.dumps(competing_explanations or []),
                    json.dumps(confounders or []),
                    status, now, now,
                ),
            )
        row = c.execute(
            "SELECT * FROM emergent_patterns WHERE pattern_key = ?",
            (pattern_key,),
        ).fetchone()
    return dict(row) if row else {}


def detect_and_score_patterns(*, window_days: int = 21) -> list[dict[str, Any]]:
    """Main entry — detect candidates, score via apophenia, persist, emit events.

    Returns list of result dicts with pattern + assessment + event_type.
    """
    candidates = _detect_candidates(window_days=window_days)
    out: list[dict[str, Any]] = []
    for c_ in candidates:
        assessed = assess_pattern(
            observation_count=c_.evidence_count,
            base_confidence=c_.base_confidence,
            competing_explanations=list(c_.competing_explanations),
            confounders=list(c_.confounders),
        )
        confidence = float(assessed.get("confidence") or 0.0)
        status = str(assessed.get("status") or "candidate")
        # A volume count supports the count, not a directional or emergent
        # pattern. The generic assessor boosts observations regardless of
        # relevance, so cap this explicitly until direction is actually measured.
        if (c_.pattern_key == "direction_drift_decisions"
                and "no direction or drift is measured" in c_.summary.lower()):
            confidence = min(confidence, 0.4)
            if status == "upgraded":
                status = "candidate"
            assessed = {**assessed, "confidence": confidence, "status": status,
                        "reason": "volume_only_no_direction_evidence", "rationale": ""}
        # apophenia_guard may return adjusted confounders/alternatives;
        # surface them if present, fall back to the input.
        confounders_out = list(assessed.get("confounders") or c_.confounders)
        alternatives_out = list(
            assessed.get("alternatives")
            or assessed.get("competing_explanations")
            or c_.competing_explanations
        )
        row = _create_or_update_pattern(
            pattern_key=c_.pattern_key,
            title=c_.title,
            summary=c_.summary,
            confidence=confidence,
            evidence_count=c_.evidence_count,
            competing_explanations=alternatives_out,
            confounders=confounders_out,
            status=status,
        )
        # Event names use family.name format per eventbus contract.
        # Family "emergence" added to ALLOWED_EVENT_FAMILIES alongside this port.
        event_type = {
            "candidate": "emergence.pattern_candidate_detected",
            "upgraded": "emergence.pattern_candidate_upgraded",
            "downgraded": "emergence.pattern_candidate_downgraded",
            "rejected": "emergence.pattern_candidate_rejected",
        }.get(status, "emergence.pattern_candidate_detected")
        try:
            event_bus.publish(
                event_type,
                {
                    "pattern_key": c_.pattern_key,
                    "title": c_.title,
                    "confidence": confidence,
                    "evidence_count": c_.evidence_count,
                    "status": status,
                },
            )
        except Exception:
            pass
        out.append(
            {
                "event_type": event_type,
                "pattern": row,
                "assessment": dict(assessed),
            }
        )

    # Stale-gennemgang: persisted rækker hvis mønster IKKE længere genererer
    # en kandidat må ikke blive ved med at reklamere med frosset confidence.
    # 13/11-2026: uden dette ville en nedgraderet evidenskilde (fx en
    # write-only procedure-bank) efterlade en evig «upgraded»-række, som
    # fladen og initiativ-broen fortsatte med at læse.
    active_keys = {c_.pattern_key for c_ in candidates}
    for stale in list_patterns(status="upgraded"):
        if stale.get("pattern_key") in active_keys:
            continue
        _create_or_update_pattern(
            pattern_key=str(stale.get("pattern_key") or ""),
            title=str(stale.get("title") or ""),
            summary=str(stale.get("summary") or ""),
            confidence=min(0.4, float(stale.get("confidence") or 0.0)),
            evidence_count=int(stale.get("evidence_count") or 0),
            competing_explanations=["evidence_no_longer_generates_candidate"],
            confounders=[],
            status="downgraded",
        )
    return out


def list_patterns(*, status: str = "", limit: int = 120) -> list[dict[str, Any]]:
    """Return persisted patterns, optionally filtered by status."""
    _ensure_table()
    try:
        with connect() as c:
            if status:
                rows = c.execute(
                    """SELECT * FROM emergent_patterns
                       WHERE status = ? ORDER BY last_updated_at DESC LIMIT ?""",
                    (status, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    """SELECT * FROM emergent_patterns
                       ORDER BY last_updated_at DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]
    except Exception as exc:
        logger.debug("emergence: list_patterns failed: %s", exc)
        return []


def summarize_patterns() -> dict[str, Any]:
    _ensure_table()
    try:
        with connect() as c:
            rows = c.execute(
                "SELECT status, COUNT(*) AS n FROM emergent_patterns "
                "WHERE NOT (pattern_key = ? AND COALESCE(title, '') = ? "
                "AND COALESCE(summary, '') = ?) GROUP BY status",
                _KNOWN_TEST_FIXTURE,
            ).fetchall()
            test_count = c.execute(
                "SELECT COUNT(*) FROM emergent_patterns WHERE pattern_key = ? "
                "AND title = ? AND summary = ?", _KNOWN_TEST_FIXTURE,
            ).fetchone()[0]
        counts = {str(r["status"]): int(r["n"]) for r in rows}
    except Exception:
        counts = {}
        test_count = 0
    return {
        "candidate": counts.get("candidate", 0),
        "upgraded": counts.get("upgraded", 0),
        "downgraded": counts.get("downgraded", 0),
        "rejected": counts.get("rejected", 0),
        "total": sum(counts.values()),
        "known_test_fixtures": test_count,
    }


def _decode_json_list(value: object) -> list[str]:
    try:
        loaded = json.loads(str(value or "[]"))
    except Exception:
        loaded = []
    if not isinstance(loaded, list):
        return []
    return [str(item) for item in loaded if str(item).strip()]


# Bånd: under BREWING_LO = for svagt til at nævne · BREWING_LO..EMERGENT_HI = "brygger"
# (Neos arbejde i gang, synligt FØR bridgen) · >= EMERGENT_HI = emergent (bridge fyrer).
_BREWING_LO = 0.5
_EMERGENT_HI = 0.78

# This exact row matches the fixture in tests/test_latent_service_surfaces.py;
# the fixture formerly wrote through a non-isolated DB connection. Preserve it
# for audit, but do not present it as an observed pattern or an initiative.
_KNOWN_TEST_FIXTURE = ("pattern:test", "Test pattern", "Evidence-backed test pattern.")


def known_test_fixture(pattern: dict[str, Any]) -> bool:
    """Whether the full identity matches the one known leaked test fixture."""
    return tuple(str(pattern.get(k) or "") for k in ("pattern_key", "title", "summary")) == _KNOWN_TEST_FIXTURE


def _band(confidence: float) -> str:
    c = float(confidence or 0.0)
    if c >= _EMERGENT_HI:
        return "emergent"
    if c >= _BREWING_LO:
        return "brewing"
    return "weak"


def brewing_patterns(*, limit: int = 8) -> list[dict[str, Any]]:
    """Mønstre i brewing-båndet (0.5 ≤ conf < 0.78) — strengthening men endnu ikke emergent.

    Dette er kernen i at 'vække Neo' UDEN at sænke emergens-tærsklen: motoren detekterer
    korrekt-skeptisk, men dens arbejde-i-gang var usynligt (bridge fyrer kun ≥0.78). Nu er
    det synligt. Trajectory fra evaluation_count (re-set = styrkes). Read-only, self-safe.
    """
    out: list[dict[str, Any]] = []
    for p in list_patterns(limit=max(1, int(limit or 8)) + 1):
        if known_test_fixture(p):
            continue
        conf = float(p.get("confidence") or 0.0)
        if _BREWING_LO <= conf < _EMERGENT_HI:
            evals = int(p.get("evaluation_count") or 1)
            out.append({
                "pattern_key": str(p.get("pattern_key") or ""),
                "title": str(p.get("title") or ""),
                "confidence": round(conf, 3),
                "evidence_count": int(p.get("evidence_count") or 0),
                "evaluation_count": evals,
                "trajectory": "strengthening" if evals >= 2 else "new",
                "gap_to_emergent": round(_EMERGENT_HI - conf, 3),
                "last_updated_at": str(p.get("last_updated_at") or ""),
            })
    out.sort(key=lambda d: d["confidence"], reverse=True)
    return out[:max(1, int(limit or 8))]


def build_emergence_surface(*, limit: int = 8) -> dict[str, Any]:
    """Surface persisted emergence candidates without running detection."""
    max_items = max(1, int(limit or 8))
    patterns = list_patterns(limit=max_items + 1)
    items: list[dict[str, Any]] = []
    for pattern in patterns:
        conf = float(pattern.get("confidence") or 0.0)
        items.append({
            "pattern_key": str(pattern.get("pattern_key") or ""),
            "title": str(pattern.get("title") or ""),
            "summary": str(pattern.get("summary") or ""),
            "status": str(pattern.get("status") or ""),
            "confidence": conf,
            "band": "test_fixture" if known_test_fixture(pattern) else _band(conf),
            "evidence_count": int(pattern.get("evidence_count") or 0),
            "evaluation_count": int(pattern.get("evaluation_count") or 1),
            "competing_explanations": _decode_json_list(
                pattern.get("competing_explanations_json")
            ),
            "confounders": _decode_json_list(pattern.get("confounders_json")),
            "last_updated_at": str(pattern.get("last_updated_at") or ""),
        })
    # A preserved fixture must not consume the last visible slot ahead of a
    # real observation when callers request a small limit.
    items.sort(key=lambda item: item["band"] == "test_fixture")
    summary = summarize_patterns()
    brewing = brewing_patterns(limit=max(1, int(limit or 8)))
    # 'active' nu også når noget brygger — motorens arbejde er synligt før emergens.
    active = bool(summary.get("candidate") or summary.get("upgraded") or brewing)
    if brewing:
        b = brewing[0]
        felt = (f"Neo mærker '{b['title']}' brygge — conf {b['confidence']}, evidens "
                f"{b['evidence_count']} ({b['trajectory']}); {b['gap_to_emergent']} fra emergent.")
    else:
        felt = "Intet brygger lige nu — roligt vand under overfladen."
    return {
        "active": active,
        "mode": "evidence-based-emergence-patterns",
        "summary": {
            **summary,
            "brewing_count": len(brewing),
            "felt": felt,
            "current_pattern": (
                next((i["title"] for i in items if i["band"] != "test_fixture"),
                     "No persisted emergence pattern")
            ),
        },
        "brewing": brewing,
        "items": items[:max_items],
        "allowed_effects": [
            "prompt_attention",
            "request_more_evidence",
            "do_not_treat_candidate_as_identity_truth",
        ],
    }
