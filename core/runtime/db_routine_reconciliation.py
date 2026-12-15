"""Reconcile leased routine runs with their visible execution."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from core.runtime import db_routines as _facade

def _visible_run_status(visible_run_id: str) -> str:
    """Status paa det visible run et rutine-run blev bundet til — eller "".

    Tom betyder «kan ikke afgoeres» (ingen binding, eller runnet er ikke
    skrevet endnu), og den skal falde tilbage til den gamle adfaerd: requeue.
    """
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


def bind_session(run_id: str, *, session_id: str) -> bool:
    """Gem hvilken SAMTALE rutine-runnet blev sendt til.

    Sessionen kendes kun i dispatch-øjeblikket, hvor det visible run endnu
    ikke findes. Uden den på rækken kan reconcileren ikke skrive det samme
    evidence-JSON som den gamle closure skrev (``execution_path``,
    ``visible_run_id``, ``session_id``, ``outcome``) — og et afregnet run
    ville være fattigere end et closure-afregnet.
    """
    if not str(run_id or "").strip() or not str(session_id or "").strip():
        return False
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        changed = conn.execute(
            "UPDATE routine_runs SET session_id=?,updated_at=? "
            "WHERE run_id=? AND status='running'",
            (str(session_id), _facade._now(), str(run_id)),
        )
        return changed.rowcount == 1


def bind_visible_run(
    run_id: str, *, visible_run_id: str, session_id: str = "",
) -> bool:
    """Bind et rutine-run til det visible run der FAKTISK udfoerer det.

    En rutine der dispatches til en samtale udfoeres ikke af ``routine_runner``
    men af et visible run i en anden traad. Uden bindingen kan reconcileren
    kun se «leasen er udloebet» — og requeuer derfor et run der maaske netop
    lykkedes, saa rutinen koerer en gang til.

    Returnerer ``True`` hvis en KOERENDE raekke blev bundet. Er runnet ikke
    laengere koerende (fx allerede afregnet), er svaret ``False`` og intet
    skrives — bindingen maa ikke genaabne en afsluttet sag.
    """
    if not str(run_id or "").strip() or not str(visible_run_id or "").strip():
        return False
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        changed = conn.execute(
            "UPDATE routine_runs SET visible_run_id=?,session_id=?,updated_at=? "
            "WHERE run_id=? AND status='running'",
            (str(visible_run_id), str(session_id or ""), _facade._now(), str(run_id)),
        )
        return changed.rowcount == 1


def reconcile_expired_runs(*, now: datetime) -> list[dict[str, Any]]:
    outcomes: list[dict[str, Any]] = []
    with _facade.connect() as conn:
        _facade._ensure_tables(conn)
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            rows = conn.execute(
                "SELECT * FROM routine_runs WHERE status='running' AND lease_expires_at<=?",
                (now.isoformat(),),
            ).fetchall()
            for row in rows:
                # BINDINGEN AFGOER DOMMEN (11/11-2026). Et rutine-run der blev
                # dispatchet til en samtale udfoeres af et visible run i en
                # ANDEN traad — og dets closure kan ikke foelge med gennem
                # indbakken. Uden dette opslag kunne reconcileren kun se
                # «leasen er udloebet» og requeuede derfor et run der maaske
                # netop lykkedes: rutinen koerte en gang til. Bindingen goer
                # afregningen til en TILSTAND nogen kan laese.
                visible = _facade._visible_run_status(row["visible_run_id"])
                if visible == "running":
                    # Runnet lever stadig — forny leasen i stedet for at
                    # requeue. Et langt run maa ikke dobbelt-koeres.
                    conn.execute(
                        "UPDATE routine_runs SET lease_expires_at=?,updated_at=? WHERE run_id=?",
                        ((now + timedelta(seconds=_facade._SESSION_LEASE_SECONDS)).isoformat(),
                         now.isoformat(), row["run_id"]),
                    )
                    outcomes.append({"run_id": row["run_id"], "status": "running",
                                     "diagnostic_code": "lease_renewed"})
                    continue
                if visible in _facade._VISIBLE_TERMINAL:
                    # Afregningen skal gaa gennem de SAMME funktioner som
                    # closuren brugte: `complete_run_success` skriver
                    # resultat, terminal haendelse og delivery i én
                    # transaktion, og `transition_run` skriver den terminale
                    # haendelse for fejl. En raa UPDATE ville efterlade et run
                    # der SER afsluttet ud men mangler sin terminale raekke.
                    conn.commit()
                    _facade._settle_from_visible(row, visible=visible, now=now)
                    outcomes.append({
                        "run_id": row["run_id"],
                        "status": "succeeded" if visible == "completed" else "failed",
                        "diagnostic_code": "" if visible == "completed" else f"session_{visible}",
                    })
                    continue
                open_effect = conn.execute(
                    "SELECT 1 FROM routine_tool_effects WHERE run_id=? AND status='dispatching' LIMIT 1",
                    (row["run_id"],),
                ).fetchone()
                if open_effect:
                    conn.execute(
                        "UPDATE routine_tool_effects SET status='outcome_unknown',finished_at=? "
                        "WHERE run_id=? AND status='dispatching'",
                        (now.isoformat(), row["run_id"]),
                    )
                    conn.execute(
                        "UPDATE routine_runs SET status='failed',diagnostic_code='tool_outcome_unknown',"
                        "lease_holder=NULL,lease_expires_at=NULL,finished_at=?,updated_at=? WHERE run_id=?",
                        (now.isoformat(), now.isoformat(), row["run_id"]),
                    )
                    outcomes.append({"run_id": row["run_id"], "status": "failed",
                                     "diagnostic_code": "tool_outcome_unknown"})
                else:
                    conn.execute(
                        "UPDATE routine_runs SET status='queued',diagnostic_code='lease_expired',"
                        "lease_holder=NULL,lease_expires_at=NULL,lease_generation=lease_generation+1,"
                        "updated_at=? WHERE run_id=?",
                        (now.isoformat(), row["run_id"]),
                    )
                    outcomes.append({"run_id": row["run_id"], "status": "queued",
                                     "diagnostic_code": "lease_expired"})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    for outcome in outcomes:
        if outcome["status"] == "failed":
            _facade.append_run_event(
                run_id=str(outcome["run_id"]), kind="failed",
                payload={"diagnostic_code": "tool_outcome_unknown"}, terminal=True,
            )
    return outcomes

