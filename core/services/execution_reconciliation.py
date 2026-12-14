"""Authorized reconciliation for execution-ledger operations.

This module owns the state transition and append-only history.  The public
symbols are re-exported by :mod:`core.services.execution_budget` for backwards
compatibility.  Imports of that module stay lazy so the budget service can load
this focused unit without a circular import.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from typing import Any

from core.services.execution_receipts import (
    parse_scope,
    same_authority,
    validate_dispatched_completed_receipt,
    validate_tool_completed_receipt,
)

logger = logging.getLogger(__name__)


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

# Lukket afbildning fra et dispatched-kalds egen ``tool.completed``-status til
# en dokumenteret sluttilstand.
#
# Vigtige invarianter:
# - ``confirmed_absent`` er BEVIDST UDELADT: et kald der allerede er dispatchet
#   må ALDRIG blanket-stemples ``confirmed_absent`` (og dermed åbne replay af en
#   potentiel mutation) ud fra ``tool.completed`` alene.
# - Ikke-afsluttende statusser (``timeout``, ``accepted``, ``asked``,
#   ``approval_requested``, ``pending``, ``unknown_outcome``, ``partial``, tom
#   eller ukendt) er BEVIDST UDELADT: rækker uden afsluttende evidens forbliver
#   uafklarede.
# - ``forbrugt_ms`` bruges ALDRIG som bevis (kolonnen populeres ikke).
_DISPATCHED_STATUS_TIL_KONKLUSION: dict[str, str] = {
    # Dokumenteret fuldført kørsel -> replay-blokeret (`known_effect`).
    **dict.fromkeys(("ok", "executed", "nochange", "filed", "created"), "known_effect"),
    # Dokumenteret fejl returneret af runtime-gatewayen.
    **dict.fromkeys(("error", "failed", "failed_documented"), "failed_documented"),
    # Dokumenteret afvisning af guard/gate/politik før udførelse — ALDRIG `confirmed_absent`.
    **dict.fromkeys((
        "rejected", "guard_blocked", "gate_blocked", "gated", "disabled",
        "skipped", "no_repo", "mangler_input", "no_key", "rejected_before_execution",
    ), "rejected_before_execution"),
    "blocked": "blocked",
    "approval_needed": "approval_needed",
    "cancelled": "cancelled",
}

_GYLDIGE_DISPATCHED_KONKLUSIONER = frozenset(_DISPATCHED_STATUS_TIL_KONKLUSION.values())


def _publish_reconciled_event(
    *,
    run_id: str,
    operation_key: str,
    call_id: str,
    receipt_id: str,
    verified_by: str,
    fra_tilstand: str,
    til_tilstand: str,
    settled: bool,
) -> None:
    """Best-effort notification to Mission Control/lineage; never a proof source."""
    try:
        from core.eventbus.bus import event_bus

        event_bus.publish("execution.reconciled", {
            "run_id": str(run_id),
            "operation_key": str(operation_key),
            "call_id": str(call_id),
            "receipt_id": str(receipt_id),
            "verified_by": str(verified_by),
            "fra_tilstand": str(fra_tilstand),
            "til_tilstand": str(til_tilstand),
            "settled": bool(settled),
            "replay_blokeret": str(til_tilstand) in _REPLAY_BLOKERET,
        })
    except Exception:  # noqa: BLE001 — distribution maa ikke vaelte afregningen
        logger.warning("kunne ikke udgive execution.reconciled", exc_info=True)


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
                "  AND outcome_state IN ('unknown_outcome', 'partial', 'requested')",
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

    if changed == 1:
        _publish_reconciled_event(
            run_id=str(run_id),
            operation_key=op,
            call_id=call_id,
            receipt_id=receipt_id,
            verified_by=verified_by,
            fra_tilstand=from_state,
            til_tilstand=conclusion,
            settled=terminal,
        )
    return changed


def _valider_dispatched_evidens(
    connect,
    *,
    run_id: str,
    operation_key: str,
    call_id: str,
    target_scope_raw: object,
    tool_name: str,
    requested_conclusion: str = "",
) -> tuple[dict[str, Any], str]:
    """Validate durable ``tool.completed`` evidence for one dispatched call."""
    receipt = validate_dispatched_completed_receipt(
        connect,
        call_id,
        operation_key,
        run_id=run_id,
        tool_name=tool_name,
    )
    receipt_scope = {
        "owner": str(receipt.get("owner") or "").strip(),
        "workspace": str(receipt.get("workspace") or "").strip(),
        "target": str(receipt.get("execution_target") or "").strip(),
        "mandate": str(receipt.get("mandate") or "").strip(),
    }
    if any(receipt_scope.values()):
        target_scope = parse_scope(target_scope_raw)
        if not same_authority(target_scope, receipt_scope):
            raise ValueError(
                "tool.completed-evidens har ikke samme autoritet "
                "(owner/workspace/target/mandat) som maaloperationen"
            )

    ev_status = str(receipt.get("status") or "").strip()
    derived = _DISPATCHED_STATUS_TIL_KONKLUSION.get(ev_status, "")
    if not derived:
        raise ValueError(
            f"tool.completed-status {ev_status!r} er ikke tilstraekkelig afsluttende "
            f"evidens til at afregne dispatched-kald {call_id!r}"
        )
    if derived == "confirmed_absent":  # defensiv invariant — maa aldrig naas
        raise ValueError("dispatched-kald maa aldrig stemples confirmed_absent")
    if requested_conclusion and requested_conclusion != derived:
        raise ValueError(
            f"oensket konklusion {requested_conclusion!r} stemmer ikke overens med "
            f"tool.completed-evidens ({ev_status!r} -> {derived!r})"
        )
    return receipt, derived


def afklar_dispatched_operation(
    run_id: str,
    operation_key: str,
    *,
    call_id: str,
    verified_by: str,
    konklusion: str = "",
    detalje: str = "",
) -> int:
    """Evidence-gated settlement/abandon path for ONE hanging ``dispatched`` call.

    Særskilt fra :func:`afklar_operation`, fordi et ``dispatched``-kald blev
    afsendt til udførelse og kan have haft eksterne sideeffekter:

    * Kræver en entydig ``tool.completed``-event i ``events`` bundet til netop
      dette ``(run_id, call_id, operation_key)`` (eller legacy ``tool_use_id`` +
      ``tool``), med en afsluttende dokumenteret ``status``.
    * Tillader ALDRIG ``confirmed_absent`` (en dispatched-række må aldrig
      blanket-stemples fraværende og åbnes til replay uden ekstern verifier).
    * Bruger ALDRIG ``forbrugt_ms`` som bevis.
    * Afregner kun ÉN specifik række ad gangen (bulk-stempling er umulig) og
      skriver append-only overgangshistorik til ``execution_budget_transitions``.
    """
    from core.services import execution_budget as budget

    rid = str(run_id or "").strip()
    op = str(operation_key or "").strip()
    cid = str(call_id or "").strip()
    verifier = str(verified_by or "").strip()
    req_conclusion = str(konklusion or "").strip()
    if not rid:
        raise ValueError("afklar_dispatched_operation kraever run_id")
    if not op:
        raise ValueError("afklar_dispatched_operation kraever operation_key")
    if not cid:
        raise ValueError("afklar_dispatched_operation kraever call_id")
    if not verifier:
        raise ValueError("afklar_dispatched_operation kraever verified_by")
    if req_conclusion == "confirmed_absent":
        raise ValueError(
            "dispatched-kald maa aldrig stemples confirmed_absent — "
            "sideeffekt kan have fundet sted undervejs"
        )
    if req_conclusion and req_conclusion not in _GYLDIGE_DISPATCHED_KONKLUSIONER:
        raise ValueError(
            f"ugyldig dispatched-konklusion {req_conclusion!r}; skal vaere i "
            f"{sorted(_GYLDIGE_DISPATCHED_KONKLUSIONER)}"
        )

    with budget._conn() as conn:
        budget._ensure(conn)
        target = conn.execute(
            "SELECT round_key, operation_scope, tool_name, outcome_state "
            "FROM execution_budget_calls "
            "WHERE run_id = ? AND operation_key = ? AND call_id = ? "
            "  AND reconciled = 0 AND dispatched = 1 AND settled = 0 "
            "  AND outcome_state = 'dispatched'",
            (rid, op, cid),
        ).fetchone()
    if target is None:
        return 0

    round_key = str(target[0] or "")
    target_scope_raw = target[1]
    tool_name = str(target[2] or "").strip()

    receipt, derived = _valider_dispatched_evidens(
        budget._conn,
        run_id=rid,
        operation_key=op,
        call_id=cid,
        target_scope_raw=target_scope_raw,
        tool_name=tool_name,
        requested_conclusion=req_conclusion,
    )

    event_id = int(receipt["event_id"])
    ev_status = str(receipt.get("status") or "").strip()
    ev_tool = str(receipt.get("tool") or tool_name).strip()
    receipt_ref = f"event:{event_id}:{cid}"
    detail_text = (
        str(detalje or "").strip()
        or f"tool.completed event_id={event_id} tool={ev_tool} status={ev_status}"
    )[:200]
    receipt_json = json.dumps({
        "call_id": cid,
        "event_id": event_id,
        "event_status": ev_status,
        "tool": ev_tool,
        "verified_by": verifier,
        "konklusion": derived,
        "detalje": detail_text,
    }, sort_keys=True, ensure_ascii=False)[:500]

    with budget._conn() as conn:
        budget._ensure(conn)
        _ensure_transitions(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "UPDATE execution_budget_calls "
                "SET reconciled = 1, outcome_state = ?, receipt = ?, settled = 1 "
                "WHERE run_id = ? AND operation_key = ? AND call_id = ? "
                "  AND reconciled = 0 AND dispatched = 1 AND settled = 0 "
                "  AND outcome_state = 'dispatched'",
                (derived, receipt_json, rid, op, cid),
            )
            changed = int(cur.rowcount or 0)
            if changed == 1:
                conn.execute(
                    "INSERT INTO execution_budget_transitions "
                    "(run_id, round_key, call_id, operation_key, fra_tilstand, "
                    " til_tilstand, receipt, verified_by, detalje) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (rid, round_key, cid, op, "dispatched", derived,
                     receipt_ref, verifier, detail_text),
                )
                if round_key:
                    budget._opdater_settled_taellere(conn, rid, round_key)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    if changed == 1:
        _publish_reconciled_event(
            run_id=rid,
            operation_key=op,
            call_id=cid,
            receipt_id=receipt_ref,
            verified_by=verifier,
            fra_tilstand="dispatched",
            til_tilstand=derived,
            settled=True,
        )
    return changed


def _extract_reconciliation_evidence(raw_result: object) -> dict[str, str] | None:
    """Return structured ``reconciliation_evidence`` from a tool result, if any."""
    if not isinstance(raw_result, dict):
        return None
    candidate = raw_result.get("reconciliation_evidence")
    if not isinstance(candidate, dict):
        inner = raw_result.get("result")
        if isinstance(inner, dict):
            candidate = inner.get("reconciliation_evidence")
    if not isinstance(candidate, dict):
        return None
    target_call = str(candidate.get("target_call_id") or "").strip()
    target_op = str(candidate.get("target_operation_key") or "").strip()
    conclusion = str(candidate.get("conclusion") or "").strip()
    detail = str(candidate.get("detail") or "").strip()
    if not (target_call and target_op and conclusion and detail):
        return None
    return {
        "target_call_id": target_call,
        "target_operation_key": target_op,
        "conclusion": conclusion,
        "detail": detail,
        "compensation_policy": str(candidate.get("compensation_policy") or "").strip(),
    }


def anvend_verifier_reconciliation(
    run_id: str,
    verifier_call_id: str,
    verifier_operation_key: str,
    raw_result: object,
    *,
    verified_by: str = "",
) -> int:
    """Production hook: apply verifier ``reconciliation_evidence`` via :func:`afklar_operation`.

    Called immediately after a completed tool call is settled in
    ``visible_tool_exec`` and ``ptc_dispatch``.  Returns ``0`` with zero DB
    work when the tool result carries no ``reconciliation_evidence``.
    """
    domain = _extract_reconciliation_evidence(raw_result)
    if domain is None:
        return 0
    rid = str(run_id or "").strip()
    vcid = str(verifier_call_id or "").strip()
    vop = str(verifier_operation_key or "").strip()
    if not (rid and vcid and vop):
        return 0

    try:
        from core.eventbus.bus import event_bus
        event_bus.flush(timeout=2.0)
    except Exception:  # noqa: BLE001 — flush er best-effort; validering tjekker DB direkte
        logger.debug("kunne ikke flushe event_bus foer reconciliation", exc_info=True)

    return afklar_operation(
        rid,
        domain["target_operation_key"],
        evidens=ReconciliationEvidens(
            call_id=domain["target_call_id"],
            receipt_id=vcid,
            receipt_operation_key=vop,
            verified_by=str(verified_by or vcid).strip(),
            konklusion=domain["conclusion"],
            detalje=domain["detail"],
            compensation_policy=domain["compensation_policy"],
        ),
    )


def _index_tool_completed_events(
    conn: sqlite3.Connection,
    run_ids: set[str],
    dispatched_keys: set[tuple[str, str]],
) -> tuple[dict[tuple[str, str, str], list[dict[str, Any]]], dict[tuple[str, str], list[dict[str, Any]]]]:
    """Single-pass index over ``tool.completed`` events for the candidate batch."""
    verifier_matches: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    dispatched_matches: dict[tuple[str, str], list[dict[str, Any]]] = {}
    if not run_ids:
        return verifier_matches, dispatched_matches
    try:
        rows = conn.execute(
            "SELECT id, payload_json, created_at FROM events "
            "WHERE kind = 'tool.completed' ORDER BY id"
        ).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc).lower():
            raise
        return verifier_matches, dispatched_matches

    for event_id, payload_json, created_at in rows:
        try:
            payload = json.loads(str(payload_json or "{}"))
        except (TypeError, ValueError):  # én ødelagt hændelses-post må ikke vælte indekseringen af de øvrige
            continue
        if not isinstance(payload, dict):
            continue
        ev_rid = str(payload.get("run_id") or "").strip()
        if ev_rid not in run_ids:
            continue
        ev_cid = str(payload.get("call_id") or payload.get("tool_use_id") or "").strip()
        enriched = {**payload, "event_id": int(event_id), "created_at": str(created_at)}
        if ev_cid and (ev_rid, ev_cid) in dispatched_keys:
            dispatched_matches.setdefault((ev_rid, ev_cid), []).append(enriched)
        domain = payload.get("reconciliation_evidence")
        if isinstance(domain, dict):
            t_cid = str(domain.get("target_call_id") or "").strip()
            t_op = str(domain.get("target_operation_key") or "").strip()
            if t_cid and t_op:
                verifier_matches.setdefault((ev_rid, t_cid, t_op), []).append(enriched)
    return verifier_matches, dispatched_matches


def reconcile_uafklarede_kald(
    *,
    limit: int = 50,
    min_alder_s: float = 120.0,
    dry_run: bool = False,
    verified_by: str = "execution_reconciliation_sweep",
) -> dict[str, int | bool]:
    """Bounded, per-row production reconciliation sweep for unresolved ledger calls.

    Kaldes fra ``session_boot_reconciler`` (ved opstart og periodisk i
    ``cluster_infra``):

    * ``unknown_outcome`` / ``partial`` / ``requested`` afklares KUN via
      :func:`afklar_operation` når en entydig autoriseret verifier-event med
      ``reconciliation_evidence`` findes i ``events``.
    * Forældede ``dispatched``-rækker (ældre end ``min_alder_s``) afklares KUN
      via :func:`afklar_dispatched_operation` når kaldets egen entydige
      ``tool.completed``-event med afsluttende status findes i ``events``.
    * Rækker uden evidens — eller med ikke-afsluttende status — røres aldrig.
    * Bulk-stempling findes ikke: hver enkelt række afregnes med sin egen
      identitet, egen evidens og egen append-only overgang.
    """
    from core.services import execution_budget as budget

    cap = max(1, int(limit or 50))
    scan_cap = max(cap * 10, 500)
    age_s = max(0.0, float(min_alder_s or 0.0))
    verifier_label = str(verified_by or "execution_reconciliation_sweep").strip()

    with budget._conn() as conn:
        budget._ensure(conn)
        candidates = conn.execute(
            "SELECT c.run_id, c.round_key, c.call_id, c.operation_key, "
            "       c.outcome_state, c.tool_name, c.operation_scope, "
            "       CASE WHEN l.aabnet_at IS NOT NULL AND l.aabnet_at != '' "
            "            THEN (julianday('now') - julianday(l.aabnet_at)) * 86400.0 "
            "            ELSE NULL END AS alder_s "
            "FROM execution_budget_calls c "
            "LEFT JOIN execution_budget_ledger l "
            "  ON c.run_id = l.run_id AND c.round_key = l.round_key "
            "WHERE c.reconciled = 0 "
            "  AND ((c.dispatched = 1 AND c.settled = 0 AND c.outcome_state = 'dispatched') "
            "       OR c.outcome_state IN ('unknown_outcome', 'partial', 'requested')) "
            "ORDER BY COALESCE(l.aabnet_at, '') DESC, c.run_id, c.round_key, c.call_id "
            "LIMIT ?",
            (scan_cap,),
        ).fetchall()
        if not candidates:
            return {
                "kandidater": 0,
                "afklaret_via_verifier": 0,
                "afklaret_dispatched": 0,
                "stadig_uafklaret": 0,
                "afvist_evidens": 0,
                "dry_run": bool(dry_run),
            }
        run_ids = {str(r[0]) for r in candidates}
        dispatched_keys = {
            (str(r[0]), str(r[2])) for r in candidates if str(r[4]) == "dispatched"
        }
        verifier_matches, dispatched_matches = _index_tool_completed_events(
            conn, run_ids, dispatched_keys,
        )

    afklaret_via_verifier = 0
    afklaret_dispatched = 0
    stadig_uafklaret = 0
    afvist_evidens = 0

    for row in candidates:
        if afklaret_via_verifier + afklaret_dispatched >= cap:
            break
        rid, _rk, cid, op, state, tool_name, scope_raw, alder_s = (
            str(row[0]), str(row[1]), str(row[2]), str(row[3]),
            str(row[4]), str(row[5] or ""), row[6], row[7],
        )
        if state in ("unknown_outcome", "partial", "requested"):
            matches = verifier_matches.get((rid, cid, op), [])
            if len(matches) != 1:
                stadig_uafklaret += 1
                continue
            ev = matches[0]
            domain = ev.get("reconciliation_evidence")
            if not isinstance(domain, dict):
                stadig_uafklaret += 1
                continue
            vcid = str(ev.get("call_id") or "").strip()
            vop = str(ev.get("operation_key") or "").strip()
            vby = str(ev.get("owner") or ev.get("tool") or vcid).strip()
            evidens = ReconciliationEvidens(
                call_id=cid,
                receipt_id=vcid,
                receipt_operation_key=vop,
                verified_by=vby,
                konklusion=str(domain.get("conclusion") or "").strip(),
                detalje=str(domain.get("detail") or "").strip(),
                compensation_policy=str(domain.get("compensation_policy") or "").strip(),
            )
            if dry_run:
                afklaret_via_verifier += 1
                continue
            try:
                if afklar_operation(rid, op, evidens=evidens) == 1:
                    afklaret_via_verifier += 1
                else:
                    stadig_uafklaret += 1
            except ValueError:
                afvist_evidens += 1
                stadig_uafklaret += 1
            continue

        # Særskilt vej for ``dispatched`` — kun forældede rækker med afsluttende
        # ``tool.completed``-evidens.
        if age_s > 0.0 and alder_s is not None and float(alder_s) < age_s:
            stadig_uafklaret += 1
            continue
        ev_list = dispatched_matches.get((rid, cid), [])
        if not ev_list:
            stadig_uafklaret += 1
            continue
        if not any(
            str(e.get("status") or "").strip() in _DISPATCHED_STATUS_TIL_KONKLUSION
            for e in ev_list
        ):
            stadig_uafklaret += 1
            continue
        if dry_run:
            try:
                _valider_dispatched_evidens(
                    budget._conn,
                    run_id=rid,
                    operation_key=op,
                    call_id=cid,
                    target_scope_raw=scope_raw,
                    tool_name=tool_name,
                )
                afklaret_dispatched += 1
            except ValueError:
                afvist_evidens += 1
                stadig_uafklaret += 1
            continue
        try:
            changed = afklar_dispatched_operation(
                rid,
                op,
                call_id=cid,
                verified_by=verifier_label,
            )
            if changed == 1:
                afklaret_dispatched += 1
            else:
                stadig_uafklaret += 1
        except ValueError:
            afvist_evidens += 1
            stadig_uafklaret += 1

    return {
        "kandidater": len(candidates),
        "afklaret_via_verifier": afklaret_via_verifier,
        "afklaret_dispatched": afklaret_dispatched,
        "stadig_uafklaret": stadig_uafklaret,
        "afvist_evidens": afvist_evidens,
        "dry_run": bool(dry_run),
    }
