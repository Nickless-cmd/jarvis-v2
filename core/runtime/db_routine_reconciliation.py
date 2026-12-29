"""Reconcile leased routine runs with their visible execution."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


def _visible_run_status(visible_run_id: str) -> str:
    """Status paa det visible run et rutine-run blev bundet til — eller "".

    Tom betyder «kan ikke afgoeres» (ingen binding, eller runnet er ikke
    skrevet endnu), og den skal falde tilbage til den gamle adfaerd: requeue.
    """
    from core.runtime import db_routines as _facade

    if not str(visible_run_id or "").strip():
        return ""
    try:
        with _facade.connect() as conn:
            row = conn.execute(
                "SELECT status FROM visible_runs WHERE run_id=?", (str(visible_run_id),),
            ).fetchone()
    except Exception:  # noqa: BLE001 — en laesefejl maa ikke vaelte reconcileren
        return ""
    return str(row["status"] or "") if row is not None else ""


def _settle_from_visible(row: Any, *, visible: str, now: datetime) -> None:
    """Afregn et rutine-run ud fra det visible runs terminale status.

    Resultatet er det SAMME evidence-objekt som `routine_dispatch`'s closure
    skrev, saa et run afregnet her og et afregnet gennem closuren er
    indistinguishable i `result_enc`.
    """
    from core.runtime import db_routines as _facade

    run_id = str(row["run_id"])
    generation = int(row["lease_generation"])
    evidence = _facade._json_bytes({
        "execution_path": "session",
        "visible_run_id": str(row["visible_run_id"] or ""),
        "session_id": str(row["session_id"] or ""),
        "outcome": visible,
    })
    try:
        if visible == "completed":
            _facade.complete_run_success(
                run_id, expected_generation=generation,
                result=evidence, delivery_channel=None,
            )
        else:
            _facade.transition_run(
                run_id, to_status="failed", expected_generation=generation,
                result=evidence, diagnostic_code=f"session_{visible}",
            )
    except ValueError:
        # Leasen blev fornyet eller afregnet imens — saa er der intet at goere.
        return


def bind_session(
    run_id: str, *, session_id: str, holder: str | None = None,
    expected_generation: int | None = None,
) -> bool:
    """Write-once session bind; inbox-leased runs require atomic accept_inbox_run."""
    from core.runtime import db_routines as _facade

    sid = str(session_id or "").strip()
    if not str(run_id or "").strip() or not sid:
        return False
    sql = (
        "UPDATE routine_runs SET session_id=?,updated_at=? "
        "WHERE run_id=? AND status='running' AND (session_id='' OR session_id=?)"
    )
    params: list[Any] = [sid, _facade._now(), str(run_id), sid]
    if holder is not None and expected_generation is not None:
        sql += " AND lease_holder=? AND lease_generation=?"
        params.extend([str(holder), int(expected_generation)])
    else:
        sql += " AND (lease_holder IS NULL OR lease_holder NOT LIKE 'inbox:%')"
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        return conn.execute(sql, params).rowcount == 1


def bind_visible_run(
    run_id: str, *, visible_run_id: str, session_id: str = "",
    holder: str | None = None, expected_generation: int | None = None,
) -> bool:
    """Write-once visible_run bind; inbox-leased runs require atomic accept_inbox_run."""
    from core.runtime import db_routines as _facade

    vrun = str(visible_run_id or "").strip()
    if not str(run_id or "").strip() or not vrun:
        return False
    sid = str(session_id or "").strip()
    sql = (
        "UPDATE routine_runs SET visible_run_id=?,"
        "session_id=CASE WHEN ?!='' THEN ? ELSE session_id END,updated_at=? "
        "WHERE run_id=? AND status='running' "
        "AND (visible_run_id='' OR visible_run_id=?) "
        "AND (?='' OR session_id='' OR session_id=?)"
    )
    params: list[Any] = [vrun, sid, sid, _facade._now(), str(run_id), vrun, sid, sid]
    if holder is not None and expected_generation is not None:
        sql += " AND lease_holder=? AND lease_generation=?"
        params.extend([str(holder), int(expected_generation)])
    else:
        sql += " AND (lease_holder IS NULL OR lease_holder NOT LIKE 'inbox:%')"
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        return conn.execute(sql, params).rowcount == 1


def _writer_connection():
    """Dedicated writer connection so nested pooled reads never rollback BEGIN IMMEDIATE."""
    from core.runtime.db_core import ClosingConnection, _make_connection

    return _make_connection(ClosingConnection)


def reconcile_expired_runs(*, now: datetime) -> list[dict[str, Any]]:
    from core.runtime import db_routines as _facade
    from core.runtime.db_routine_park import is_parked_diagnostic, park_uncertain_effects

    outcomes: list[dict[str, Any]] = []
    deferred_inbox: list[tuple[dict[str, Any], str]] = []
    deferred_legacy_visible: list[tuple[dict[str, Any], str]] = []
    now_str = now.isoformat()
    renewed_until = (now + timedelta(seconds=_facade._SESSION_LEASE_SECONDS)).isoformat()
    with _writer_connection() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        due = " FROM routine_runs WHERE status='running' AND lease_expires_at<=?"
        if conn.execute("SELECT 1" + due + " LIMIT 1", (now_str,)).fetchone() is None:
            return []
        conn.execute("BEGIN IMMEDIATE")
        try:
            # Claims can change after the probe. Only the locked read authorizes action.
            rows = [dict(r) for r in conn.execute("SELECT *" + due, (now_str,)).fetchall()]
            for row in rows:
                run_id = str(row["run_id"])
                holder = str(row.get("lease_holder") or "")
                vrun_id = str(row.get("visible_run_id") or "").strip()
                session_id = str(row.get("session_id") or "").strip()
                diag = str(row.get("diagnostic_code") or "").strip()
                gen = int(row["lease_generation"])
                is_inbox = holder.startswith("inbox:")
                is_visible_bound = is_inbox or bool(vrun_id)
                if is_visible_bound:
                    inbox_parked = False
                    if is_inbox and vrun_id:
                        inbox_post = _facade.find_inbox_post_by_visible_run_id_readonly(vrun_id)
                        inbox_parked = bool(
                            inbox_post and str(inbox_post.get("admission_state") or "") == "needs_reconcile"
                        )
                    # Parked prestart/fence/needs_reconcile occurrences never auto-renew forever.
                    if inbox_parked or is_parked_diagnostic(diag):
                        if park_uncertain_effects(conn, run_id, now=now_str):
                            outcomes.append({"run_id": run_id, "status": "running",
                                             "diagnostic_code": "tool_outcome_unknown"})
                        else:
                            outcomes.append({"run_id": run_id, "status": "running",
                                             "diagnostic_code": diag or "reconcile_pending"})
                        continue
                    visible = _facade._visible_run_status(vrun_id) if vrun_id else ""
                    if visible == "running":
                        changed = conn.execute(
                            "UPDATE routine_runs SET lease_expires_at=?,updated_at=? "
                            "WHERE run_id=? AND status='running' AND lease_holder IS ? "
                            "AND lease_generation=?",
                            (renewed_until, now_str, run_id, row["lease_holder"], gen),
                        )
                        if changed.rowcount == 1:
                            outcomes.append({"run_id": run_id, "status": "running",
                                             "diagnostic_code": "lease_renewed"})
                        continue
                    if visible in _facade._VISIBLE_TERMINAL:
                        if park_uncertain_effects(conn, run_id, now=now_str):
                            outcomes.append({"run_id": run_id, "status": "running",
                                             "diagnostic_code": "tool_outcome_unknown"})
                            continue
                        if is_inbox:
                            if visible in {"completed", "failed", "cancelled"}:
                                deferred_inbox.append((row, visible))
                                continue
                        elif visible in {"completed", "failed", "cancelled"}:
                            deferred_legacy_visible.append((row, visible))
                            continue
                    # Never requeue inbox-admitted or visible-bound ambiguous work;
                    # park with original lease_holder and lease_generation fences intact.
                    if park_uncertain_effects(conn, run_id, now=now_str):
                        outcomes.append({"run_id": run_id, "status": "running",
                                         "diagnostic_code": "tool_outcome_unknown"})
                        continue
                    conn.execute(
                        "UPDATE routine_runs SET diagnostic_code='ambiguous_visible_run',updated_at=? "
                        "WHERE run_id=? AND status='running' AND lease_holder IS ? "
                        "AND lease_generation=?",
                        (now_str, run_id, row["lease_holder"], gen),
                    )
                    outcomes.append({"run_id": run_id, "status": "running",
                                     "diagnostic_code": "ambiguous_visible_run"})
                    continue
                if str(row.get("access_scope") or "") != "system_owner" and session_id:
                    conn.execute(
                        "UPDATE routine_runs SET diagnostic_code='ambiguous_visible_run',updated_at=? "
                        "WHERE run_id=? AND status='running' AND lease_holder IS ? "
                        "AND lease_generation=?",
                        (now_str, run_id, row["lease_holder"], gen),
                    )
                    outcomes.append({"run_id": run_id, "status": "running",
                                     "diagnostic_code": "ambiguous_visible_run"})
                    continue
                # Preserve explicit system-native authority: open/uncertain tool effects park
                # with original lease fences and diagnostic_code='tool_outcome_unknown' (never
                # falsely failed or automatically requeued); clean runs requeue on expiry.
                if park_uncertain_effects(conn, run_id, now=now_str):
                    outcomes.append({"run_id": run_id, "status": "running",
                                     "diagnostic_code": "tool_outcome_unknown"})
                else:
                    changed = conn.execute(
                        "UPDATE routine_runs SET status='queued',diagnostic_code='lease_expired',"
                        "lease_holder=NULL,lease_expires_at=NULL,lease_generation=lease_generation+1,"
                        "updated_at=? WHERE run_id=? AND status='running' AND lease_generation=?",
                        (now_str, run_id, gen),
                    )
                    if changed.rowcount == 1:
                        outcomes.append({"run_id": run_id, "status": "queued",
                                         "diagnostic_code": "lease_expired"})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    for row, visible in deferred_inbox:
        from core.services.routine_inbox_adapter import reconcile_visible_terminal

        res = reconcile_visible_terminal(row, visible_status=visible)
        if res.get("ok"):
            st = str(res.get("status") or ("succeeded" if visible == "completed" else "failed"))
            outcomes.append({
                "run_id": row["run_id"], "status": st,
                "diagnostic_code": "" if st == "succeeded" else visible,
            })
        else:
            outcomes.append({
                "run_id": row["run_id"], "status": "running",
                "diagnostic_code": str(res.get("reason") or "reconcile_pending"),
            })
    for row, visible in deferred_legacy_visible:
        _facade._settle_from_visible(row, visible=visible, now=now)
        outcomes.append({
            "run_id": row["run_id"],
            "status": "succeeded" if visible == "completed" else "failed",
            "diagnostic_code": "" if visible == "completed" else f"session_{visible}",
        })
    return outcomes

