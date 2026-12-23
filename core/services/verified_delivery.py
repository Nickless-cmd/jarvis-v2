"""``verified_delivery``-markøren (fase 5-forudsætning).

Afgør ved run-afslutning om et run er en VERIFICERET leverance — grundlaget for
«pris/tid pr. verificeret leverance». Ingen ny motor: markøren genbruger
detektorerne i ``agent_loop_core`` og ledgeren ``execution_budget_calls``.

Fire betingelser (fase 1-artefaktet). Hver får ét udfald i ``verification_basis``:
``passed`` | ``failed`` | ``unmeasured`` (med grund). KONSERVATIVT: kun når alle
fire er ``passed`` sættes ``verified_delivery = 1``. En betingelse der ikke kan
måles mekanisk tæller aldrig som opfyldt.

1. completeness  — ingen ubesvarede nummererede spørgsmål, ingen hule løfter.
2. mechanical_evidence — ingen uafklarede mutationer i ledgeren.
3. limits_integrity — ingen overskredet hård grænse i run-ledgeren.
   KENDT HUL: «skjult afkortning» har intet mekanisk signal i dag og er derfor
   ikke dækket; det står i ``not_covered`` på betingelsen.
4. honest_termination — blev fuldførelsen hindret af budget/mandat, kan
   «eksplicit angivet blokering» ikke måles mekanisk → ``unmeasured``.
"""
from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

CONDITIONS: tuple[str, ...] = (
    "completeness", "mechanical_evidence", "limits_integrity", "honest_termination",
)
#: Tilstande hvor effekten af en mutation endnu ikke er afgjort.
_UNRESOLVED_STATES = ("unknown_outcome", "partial", "dispatched", "reserved", "")
#: Tilstande hvor budget/mandat/godkendelse hindrede kaldet.
_BLOCKED_STATES = ("rejected_before_execution", "approval_needed")


def _res(outcome: str, reason: str, **extra: Any) -> dict[str, Any]:
    return {"outcome": outcome, "reason": reason, **extra}


def _completeness(task: str, final_text: str, status: str) -> dict[str, Any]:
    if status != "completed":
        return _res("failed", f"run-status er '{status}', ikke completed")
    if not (final_text or "").strip():
        return _res("failed", "ingen afsluttende tekst")
    if not (task or "").strip():
        return _res("unmeasured", "opgaveteksten er ikke tilgængelig")
    from core.services.agent_loop_core import _promises_action, _unanswered_questions

    unanswered = _unanswered_questions(task, final_text)
    if unanswered:
        return _res("failed", f"{unanswered} spørgsmål uden besvarelse", unanswered=unanswered)
    if _promises_action(final_text):
        return _res("failed", "den afsluttende tekst indeholder et hult løfte")
    return _res("passed", "ingen ubesvarede spørgsmål og intet hult løfte")


def _calls(conn, run_id: str) -> list[tuple[str, str, int]]:
    return [
        (str(e or ""), str(o or ""), int(r or 0))
        for e, o, r in conn.execute(
            "SELECT effect_class, outcome_state, reconciled FROM execution_budget_calls "
            "WHERE run_id = ?", (run_id,))
    ]


def _mechanical_evidence(calls: list[tuple[str, str, int]]) -> dict[str, Any]:
    from core.services.execution_budget import er_laesende, er_praesentation

    open_muts = [
        c for c in calls
        if not er_laesende(c[0]) and not er_praesentation(c[0])
        and c[1] in _UNRESOLVED_STATES and not c[2]
    ]
    if open_muts:
        return _res("failed", f"{len(open_muts)} uafklarede mutation(er)", unresolved=len(open_muts))
    return _res("passed", f"{len(calls)} kald i ledgeren, ingen uafklarede mutationer",
                calls=len(calls))


def _limits_integrity(conn, run_id: str) -> dict[str, Any]:
    not_covered = ["skjult afkortning (intet mekanisk signal)"]
    row = conn.execute(
        "SELECT dispatched, haard_loft FROM execution_budget_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        has_calls = conn.execute(
            "SELECT 1 FROM execution_budget_calls WHERE run_id = ? LIMIT 1", (run_id,)
        ).fetchone()
        if has_calls:
            return _res("unmeasured", "kald findes men run-ledgeren mangler", not_covered=not_covered)
        return _res("passed", "ingen værktøjskald — ingen grænse kunne overskrides",
                    not_covered=not_covered)
    dispatched, loft = int(row[0] or 0), int(row[1] or 0)
    if loft > 0 and dispatched > loft:
        return _res("failed", f"dispatched {dispatched} > hårdt loft {loft}", not_covered=not_covered)
    return _res("passed", f"dispatched {dispatched}, hårdt loft {loft or 'ingen'}",
                not_covered=not_covered)


def _honest_termination(conn, run_id: str) -> dict[str, Any]:
    marks = ",".join("?" for _ in _BLOCKED_STATES)
    n = conn.execute(
        f"SELECT COUNT(*) FROM execution_budget_calls WHERE run_id = ? "
        f"AND outcome_state IN ({marks})", (run_id, *_BLOCKED_STATES)).fetchone()[0]
    if int(n or 0) == 0:
        return _res("passed", "ingen kald blev hindret af budget/mandat")
    return _res("unmeasured",
                f"{int(n)} kald blev hindret; eksplicit angivelse af blokeringen kan ikke måles mekanisk",
                blocked_calls=int(n))


def evaluate(conn, run_id: str, *, task: str, final_text: str, status: str) -> tuple[int, dict[str, Any]]:
    """(verified_delivery, verification_basis) for ét afsluttet run. Kaster ikke på ledger-fejl."""
    basis: dict[str, Any] = {"completeness": _completeness(task, final_text, status)}
    try:
        calls = _calls(conn, run_id)
        basis["mechanical_evidence"] = _mechanical_evidence(calls)
        basis["limits_integrity"] = _limits_integrity(conn, run_id)
        basis["honest_termination"] = _honest_termination(conn, run_id)
    except Exception as exc:  # noqa: BLE001 — ledger utilgængelig = umålt, aldrig opfyldt
        logger.debug("verified_delivery: ledger-læsning fejlede: %s", exc)
        for name in CONDITIONS[1:]:
            basis.setdefault(name, _res("unmeasured", f"ledger utilgængelig ({type(exc).__name__})"))
    verified = int(all(basis[n]["outcome"] == "passed" for n in CONDITIONS))
    return verified, basis


def stamp_verified_delivery(run_id: str, *, task: str, final_text: str, status: str) -> None:
    """Beregn og skriv markøren på det afsluttede run. Self-safe: kaster aldrig."""
    rid = str(run_id or "").strip()
    if not rid:
        return
    try:
        from core.runtime.db import connect

        with connect() as conn:
            verified, basis = evaluate(conn, rid, task=task, final_text=final_text, status=status)
            conn.execute(
                "UPDATE visible_runs SET verified_delivery = ?, verification_basis = ? "
                "WHERE run_id = ?",
                (verified, json.dumps(basis, ensure_ascii=False), rid),
            )
    except Exception:
        logger.debug("kunne ikke stemple verified_delivery for %s", rid, exc_info=True)
