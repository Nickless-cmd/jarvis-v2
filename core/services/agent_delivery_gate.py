"""Processen afsluttet er ikke leverancen accepteret (P0).

Fem trin holdes adskilt: proces afsluttet, artefakt produceret, artefakt verificeret, leverance
accepteret, leverance integreret. Ingen ny dommer: dommen er ``delivery_verdict``s.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from core.runtime.db_agent_contract import _conn
from core.services import agent_baseline as bl
from core.services import agent_worktrees as wtm

logger = logging.getLogger(__name__)


def _row(assignment_id: str) -> dict[str, Any] | None:
    r = _conn().execute("SELECT * FROM agent_worktrees WHERE assignment_id=?", (assignment_id,)).fetchone()
    return dict(r) if r else None


def _claim_checks(wt: dict[str, Any], reply: str) -> list[dict[str, str]]:
    claims = bl.claimed_commits(reply)
    if not claims:
        return []
    aid = wt["assignment_id"]
    tips = [ref for ref in (wtm.g.safe_ref(wt["branch"]), wtm.agd.work_ref(aid), wtm.handoff_ref(aid))
            if wtm.g.run_git(["rev-parse", "--verify", "--quiet", ref], cwd=wt["repo_path"],
                             check=False).returncode == 0]
    return [bl.verify_commit(wt["repo_path"], c, base_commit=wt["base_commit"], work_tips=tips)
            for c in claims]


def settlement_evidence(*, assignment_id: str, run: dict[str, Any] | None, reply: str,
                        summary: dict[str, Any]) -> dict[str, Any]:
    """Berig worktree-opsummeringen med commit-domme og trin, og gem dommen paa assignmentet."""
    wt = _row(assignment_id)
    if wt is None:
        return summary
    out = dict(summary)
    try:
        checks = _claim_checks(wt, reply)
        unverified = bl.false_claims(checks)
    except (wtm.g.GitError, OSError) as exc:          # en fejlet maaling er ikke "ingen paastande"
        logger.warning("commit-paastande kunne ikke verificeres for %s", assignment_id, exc_info=True)
        checks, unverified = [], bl.claimed_commits(reply)
        out["errors"] = [*out.get("errors", []), f"commit-verifikation: {exc}"[:200]]
    out.update(commit_claims=checks, unverified_claims=unverified)
    conn = _conn()       # ét kald: et nyt ``connect()`` paa traaden ruller en aaben transaktion tilbage
    conn.execute("UPDATE agent_assignments SET delivery_check_json=? WHERE assignment_id=?",
                 (json.dumps({"commit_claims": checks, "unverified_claims": unverified}), assignment_id))
    conn.commit()
    payload = _payload(run)
    produced = bool(out.get("files") or out.get("commits") or out.get("diff_bytes"))
    verified = not wtm.verify_handoff(wt)
    out["stages"] = {
        "process_ended": True, "artifact_produced": produced, "artifact_verified": verified,
        "accepted": bool(produced and verified and not unverified and not out.get("baseline_violations")
                         and str(payload.get("delivery_verdict") or "") == "solved"),
        "integrated": False,
    }
    return out


def _payload(run: dict[str, Any] | None) -> dict[str, Any]:
    try:
        payload = json.loads((run or {}).get("output_payload_json") or "{}")
    except ValueError as exc:
        logger.warning("run-payload er ulaeselig - behandles som uden dom: %s", exc)
        return {}
    return payload if isinstance(payload, dict) else {}


def _verdict(wt: dict[str, Any], *, judge: bool) -> str:
    """Leverance-dommen paa det afsluttende run. Et native run uden dom doemmes her, ÉN gang."""
    from core.runtime import db_agent_noop_gate as noop

    conn = _conn()
    aid = wt["assignment_id"]
    run = noop.afsluttende_run(conn, aid)
    payload = _payload(run)
    if "delivery_verdict" not in payload and judge and run is not None and not noop._er_cli(run, payload):
        from core.runtime.db_agent_contract import latest_agent_reply

        reply = latest_agent_reply(conn, wt["agent_id"], run_id=run["run_id"])
        calls = [dict(r) for r in conn.execute(
            "SELECT tool_name, arguments_json, result_preview, status FROM agent_tool_calls "
            "WHERE run_id=? ORDER BY created_at", (run["run_id"],))]
        files = [f["path"] for f in wtm.g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])]
        payload = noop._doem_native(conn, aid, run, payload, calls, reply, changed_files=files)
    return str(payload.get("delivery_verdict") or "").strip().lower()


def acceptance(wt: dict[str, Any], *, judge: bool = True) -> list[str]:
    """Hvorfor leverancen IKKE maa integreres. Tom liste betyder accepteret."""
    reasons: list[str] = []
    # Et afsluttet FORSOEG er ikke en afsluttet opgave: et fejlet, annulleret eller udloebet
    # assignment kan have et worktree der ellers ser gyldigt ud, og maa aldrig godkendes.
    a = _conn().execute("SELECT status FROM agent_assignments WHERE assignment_id=?",
                        (wt["assignment_id"],)).fetchone()
    status = str(a["status"] or "") if a else ""
    if status != "completed":
        reasons.append(f"assignmentet er {status or 'ukendt'}, ikke completed")
    # Indholdet NU er bundet af approvalens diff-hash; her kraeves at den afleverede kopi er intakt.
    handoff = wtm.verify_handoff(wt, current=False)
    if handoff == wtm.NO_MANIFEST and judge and wtm._archive(wt):   # bevaret foer manifestet fandtes
        handoff = ""
    if handoff:
        reasons.append(f"overdragelsen er ikke verificeret: {handoff}")
    problem = bl.state_problem(bl.measure_state(wt))
    if problem:
        reasons.append(f"baseline: {problem}")
    row = _conn().execute("SELECT delivery_check_json FROM agent_assignments WHERE assignment_id=?",
                          (wt["assignment_id"],)).fetchone()
    false = json.loads((row["delivery_check_json"] if row else "") or "{}").get("unverified_claims")
    if false:
        reasons.append(f"uverificeret commit-paastand: {', '.join(false)}")
    verdict = _verdict(wt, judge=judge)
    if verdict != "solved":
        reasons.append(f"leverance-dommen er {verdict or 'ikke afgivet'}")
    return reasons


def stages(assignment_id: str) -> dict[str, bool]:
    """De fem trin, laest fra persisteret tilstand. Kalder aldrig dommeren."""
    conn = _conn()
    a = conn.execute("SELECT status FROM agent_assignments WHERE assignment_id=?",
                     (assignment_id,)).fetchone()
    wt = _row(assignment_id)
    integrated = bool(wt and wt["decision"] == "integrated")
    live = bool(wt and wt["status"] == "retained")
    return {
        "process_ended": bool(a and a["status"] not in ("queued", "active", "waiting")),
        "artifact_produced": bool(wt and wtm.handoff_has_work(wt)),
        "artifact_verified": bool(wt and not wtm.verify_handoff(wt)),
        "accepted": integrated or bool(live and not acceptance(wt, judge=False)),
        "integrated": integrated,
    }
