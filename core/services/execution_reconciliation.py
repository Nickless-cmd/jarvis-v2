"""Authorized reconciliation for execution-ledger operations.

This module owns the state transition and append-only history.  The public
symbols are re-exported by :mod:`core.services.execution_budget` for backwards
compatibility.  Imports of that module stay lazy so the budget service can load
this focused unit without a circular import.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from core.services.execution_receipts import (
    parse_scope,
    same_authority,
    validate_tool_completed_receipt,
)


@dataclass(frozen=True)
class ReconciliationEvidens:
    """Explicit target, verifier receipt, conclusion, and policy evidence."""

    call_id: str
    receipt_id: str
    verified_by: str
    konklusion: str = "confirmed_absent"
    detalje: str = ""
    receipt_operation_key: str = ""
    compensation_policy: str = ""


_AFSLUTTENDE_RECONCILIATION = frozenset({
    "confirmed_applied", "confirmed_absent", "confirmed_partial",
    "known_effect", "succeeded", "compensated", "confirmed",
})

# `confirmed` is legacy and ambiguous.  It remains replay-blocking, but new
# producers must use one of the precise conclusions above.
_REPLAY_BLOKERET = frozenset({
    "confirmed_applied", "confirmed_partial", "known_effect", "succeeded",
    "compensated", "confirmed",
})

_GYLDIGE_RECONCILIATION_TILSTANDE = frozenset({
    "reconciled", "confirmed_absent", "confirmed_applied",
    "confirmed_partial", "confirmed", "known_effect", "compensated",
    "failed_documented", "succeeded",
})


def _ensure_transitions(conn: sqlite3.Connection) -> None:
    """Create the append-only transition history if it is absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS execution_budget_transitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            round_key TEXT NOT NULL DEFAULT '',
            call_id TEXT NOT NULL,
            operation_key TEXT NOT NULL DEFAULT '',
            fra_tilstand TEXT NOT NULL DEFAULT '',
            til_tilstand TEXT NOT NULL,
            receipt TEXT NOT NULL DEFAULT '',
            verified_by TEXT NOT NULL DEFAULT '',
            detalje TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )


def reconciliation_historik(
    run_id: str, operation_key: str = "",
) -> list[dict[str, object]]:
    """Return append-only reconciliation transitions for Mission Control."""
    from core.services import execution_budget as budget

    with budget._conn() as conn:
        budget._ensure(conn)
        _ensure_transitions(conn)
        if operation_key:
            rows = conn.execute(
                "SELECT call_id, operation_key, fra_tilstand, til_tilstand, "
                "       receipt, verified_by, detalje, created_at "
                "FROM execution_budget_transitions "
                "WHERE run_id = ? AND operation_key = ? ORDER BY id",
                (str(run_id), str(operation_key)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT call_id, operation_key, fra_tilstand, til_tilstand, "
                "       receipt, verified_by, detalje, created_at "
                "FROM execution_budget_transitions WHERE run_id = ? ORDER BY id",
                (str(run_id),),
            ).fetchall()
    keys = (
        "call_id", "operation_key", "fra_tilstand", "til_tilstand",
        "receipt", "verified_by", "detalje", "created_at",
    )
    return [dict(zip(keys, row)) for row in rows]


def _evidence_values(
    evidens: ReconciliationEvidens | dict[str, object], ny_tilstand: str,
) -> tuple[str, str, str, str, str, str]:
    if isinstance(evidens, ReconciliationEvidens):
        return (
            str(evidens.call_id or "").strip(),
            str(evidens.receipt_id or "").strip(),
            str(evidens.verified_by or "").strip(),
            str(evidens.receipt_operation_key or "").strip(),
            str(ny_tilstand or evidens.konklusion or "").strip(),
            str(evidens.compensation_policy or "").strip(),
        )
    if isinstance(evidens, dict):
        return (
            str(evidens.get("call_id") or "").strip(),
            str(evidens.get("receipt_id") or evidens.get("receipt") or "").strip(),
            str(evidens.get("verified_by") or evidens.get("kilde") or "").strip(),
            str(evidens.get("receipt_operation_key") or "").strip(),
            str(ny_tilstand or evidens.get("konklusion") or "reconciled").strip(),
            str(evidens.get("compensation_policy") or "").strip(),
        )
    raise ValueError(
        "afklar_operation kraever struktureret evidens (ReconciliationEvidens "
        "eller dict med call_id, receipt_id og verified_by) — en vilkaarlig "
        "streng er ikke bevis"
    )


def _validate_request(
    operation_key: str,
    values: tuple[str, str, str, str, str, str],
) -> tuple[str, str, str, str, str, str, str]:
    op = str(operation_key or "").strip()
    if not op:
        raise ValueError("afklar_operation kraever operation_key")
    call_id, receipt_id, verified_by, receipt_op, conclusion, policy = values
    if not call_id:
        raise ValueError("afklar_operation kraever call_id paa det uafklarede kald")
    if not receipt_id:
        raise ValueError("afklar_operation kraever en faktisk receipt_id/kvittering")
    if receipt_id == call_id:
        raise ValueError("receipt_id maa ikke vaere det fejlede call_id selv")
    if not verified_by:
        raise ValueError("afklar_operation kraever verified_by (hvem/hvad der verificerede)")
    if not receipt_op:
        raise ValueError(
            "afklar_operation kraever receipt_operation_key for den eksplicitte "
            "verifikationsoperation"
        )
    if conclusion not in _GYLDIGE_RECONCILIATION_TILSTANDE:
        raise ValueError(
            f"ugyldig reconciliation-tilstand {conclusion!r}; skal vaere i "
            f"{sorted(_GYLDIGE_RECONCILIATION_TILSTANDE)}"
        )
    return op, call_id, receipt_id, verified_by, receipt_op, conclusion, policy


def afklar_operation(
    run_id: str,
    operation_key: str,
    *,
    evidens: ReconciliationEvidens | dict[str, object],
    ny_tilstand: str = "",
) -> int:
    """Reconcile one unresolved call from an explicitly authorized verifier."""
    from core.services import execution_budget as budget

    op, call_id, receipt_id, verified_by, receipt_op, conclusion, policy = (
        _validate_request(operation_key, _evidence_values(evidens, ny_tilstand))
    )

    # Wrong/already-reconciled targets retain the historical idempotent no-op.
    with budget._conn() as conn:
        budget._ensure(conn)
        target = conn.execute(
            "SELECT operation_scope FROM execution_budget_calls "
            "WHERE run_id = ? AND operation_key = ? AND call_id = ? "
            "  AND reconciled = 0 AND outcome_state IN "
            "      ('unknown_outcome', 'partial', 'requested')",
            (str(run_id), op, call_id),
        ).fetchone()
    if target is None:
        return 0

    receipt = validate_tool_completed_receipt(
        budget._conn, receipt_id, receipt_op, run_id=str(run_id),
    )
    domain = receipt.get("reconciliation_evidence")
    if not isinstance(domain, dict):
        raise ValueError(
            "tool.completed er kun provenance, ikke domænebevis for ekstern virkning; "
            "afklar_operation kraever struktureret domænebevis fra verifieren"
        )
    detail = str(domain.get("detail") or "").strip()
    evidence_policy = str(domain.get("compensation_policy") or "").strip()
    if (
        str(domain.get("target_call_id") or "").strip() != call_id
        or str(domain.get("target_operation_key") or "").strip() != op
        or str(domain.get("conclusion") or "").strip() != conclusion
        or not detail
    ):
        raise ValueError(
            "verifierens strukturerede domænebevis er ikke bundet til netop "
            "mål-call, mål-operation og konklusion"
        )
    if conclusion == "compensated" and (
        not policy or policy != evidence_policy
    ):
        raise ValueError(
            "compensated kraever en selvstaendig compensation_policy-reference "
            "bundet til verifierens domænebevis"
        )

    with budget._conn() as conn:
        budget._ensure(conn)
        verifier = conn.execute(
            "SELECT operation_scope, outcome_state, dispatched, settled "
            "FROM execution_budget_calls WHERE run_id = ? AND operation_key = ? "
            "AND call_id = ?",
            (str(run_id), receipt_op, receipt_id),
        ).fetchone()
    if verifier is None or int(verifier[2] or 0) != 1 or int(verifier[3] or 0) != 1:
        raise ValueError("verifikationsoperationen findes ikke som afsluttet ledger-operation")

    target_scope = parse_scope(target[0])
    verifier_scope = parse_scope(verifier[0])
    receipt_scope = {
        "owner": str(receipt.get("owner") or "").strip(),
        "workspace": str(receipt.get("workspace") or "").strip(),
        "target": str(receipt.get("execution_target") or "").strip(),
        "mandate": str(receipt.get("mandate") or "").strip(),
    }
    if not same_authority(target_scope, verifier_scope) or not same_authority(
        verifier_scope, receipt_scope,
    ):
        raise ValueError(
            "verifikationsoperationen har ikke samme autoritet "
            "(owner/workspace/target/mandat) som maaloperationen"
        )
    if verified_by not in {
        str(verifier_scope.get("owner") or ""), receipt_id,
        str(receipt.get("tool") or "").strip(),
    }:
        raise ValueError("verified_by er ikke bundet til verifierens autoritet eller receipt")

    receipt_json = json.dumps({
        "call_id": call_id,
        "receipt_id": receipt_id,
        "receipt_operation_key": receipt_op,
        "verified_by": verified_by,
        "konklusion": conclusion,
        "detalje": detail[:200],
        **({"compensation_policy": policy[:200]} if policy else {}),
    }, sort_keys=True, ensure_ascii=False)[:500]

    with budget._conn() as conn:
        budget._ensure(conn)
        _ensure_transitions(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            terminal = conclusion in _AFSLUTTENDE_RECONCILIATION
            previous = conn.execute(
                "SELECT round_key, outcome_state FROM execution_budget_calls "
                "WHERE run_id = ? AND operation_key = ? AND call_id = ?",
                (str(run_id), op, call_id),
            ).fetchone()
            round_key = str(previous[0] or "") if previous is not None else ""
            from_state = str(previous[1] or "") if previous is not None else ""
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET reconciled = 1, outcome_state = ?, receipt = ?, "
                "    settled = CASE WHEN ? = 1 THEN 1 ELSE settled END "
                "WHERE run_id = ? AND operation_key = ? AND call_id = ? "
                "  AND reconciled = 0 "
                "  AND ((dispatched = 1 AND settled = 0) "
                "       OR outcome_state IN ('unknown_outcome', 'partial', 'requested'))",
                (conclusion, receipt_json, 1 if terminal else 0,
                 str(run_id), op, call_id),
            )
            changed = int(cur.rowcount or 0)
            if changed == 1:
                conn.execute(
                    "INSERT INTO execution_budget_transitions "
                    "(run_id, round_key, call_id, operation_key, fra_tilstand, "
                    " til_tilstand, receipt, verified_by, detalje) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(run_id), round_key, call_id, op, from_state, conclusion,
                     receipt_id, verified_by, detail[:200]),
                )
                if terminal and round_key:
                    budget._opdater_settled_taellere(conn, str(run_id), round_key)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    return changed
