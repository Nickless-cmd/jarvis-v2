"""Standing policy: Jarvis approves NORMAL integration of his own agents' work (side-4818f75209).

This is a *decision* layer on top of the existing gate, not a second gate. It
reuses `request_integration` (approval bound to the exact diff), `execute_approved`
(single-use consume, DIFF_CHANGED/HEAD_MOVED, merge-tree conflict detection,
integrate/<asg> branch) and the reference-transaction gate. What it adds is who
may decide `kind=integration` and under which evidence:

* policy switch on (`governance_policy`, emergency stop turns it off)
* a verified OWNER mandate that covers ``agent_integration:<repo>`` (or ``:*``),
  re-verified now — revoked/expired/forged mandates fail
* the builder agent was started by Jarvis (parent_agent_id == jarvis)
* the worktree diff is STILL the one in the approval (wrong revision refused)
* an explicit positive review of exactly this diff by an INDEPENDENT reviewer
  (different agent and assignment, role ``reviewer``) — absence, blocked,
  insufficient_evidence, changes_requested, rejected never count
* tests run by the RUNTIME in the worktree are green (a caller-supplied claim
  is not evidence)
* no deletions, no protected path (deploy/release/CI/secrets/mandate/policy/hooks)
* no other integration for the repo in flight (enforced atomically in the store)

Anything else stays with the human approval path, unchanged. The decision is
recorded as ``decided_by = policy:standing-integration:<mandate_id>``, never as
the owner, with the evidence in the audit trail. Deployment is not touched.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
import uuid
from typing import Any

from core.runtime import db_agent_approvals as appr
from core.runtime.db_agent_contract import ContractError, _conn, _now_iso, ejer_former
from core.services import governance_policy, session_mandate
from core.services import agent_integration as ai

logger = logging.getLogger(__name__)

POSITIVE = "approved"
VERDICTS = frozenset({"approved", "changes_requested", "rejected", "blocked", "insufficient_evidence"})
TEST_TIMEOUT_S = 900

#: Krav 38 (14/12-2026): dommen er reviewerens leverance, ikke kalderens påstand.
#: Reviewerens afsluttende svar bærer den på sin egen linje: ``DOM: <verdict>``.
_DOM_RE = re.compile(r"(?im)^[\s>*#\-]*DOM\s*:\s*\**\s*([a-zæøå_]+)")
_DOM_ALIASES = {
    "approved": "approved", "godkendt": "approved",
    "changes_requested": "changes_requested", "ændringer_krævet": "changes_requested",
    "rejected": "rejected", "afvist": "rejected",
    "blocked": "blocked", "blokeret": "blocked",
    "insufficient_evidence": "insufficient_evidence", "utilstrækkeligt_grundlag": "insufficient_evidence",
}


def _verdict_from_delivery(text: str) -> str:
    """Udled den faglige dom af reviewerens leverance.

    Entydig: én kendt dom i én DOM-linje. Flere forskellige domme i samme
    leverance er tvetydige og giver ingen dom — aldrig «sidste linje vinder».
    """
    domme = {_DOM_ALIASES.get(m.group(1).lower(), "") for m in _DOM_RE.finditer(str(text or ""))}
    domme.discard("")
    return domme.pop() if len(domme) == 1 else ""


def _reviewer_final_delivery(conn: Any, reviewer_assignment_id: str) -> dict[str, Any]:
    """Læs reviewerens afsluttende run og den dom dets leverance bærer.

    Returnerer ``{"run_id", "agent_id", "run_status", "text", "verdict", "found"}``.
    ``found`` er False når assignmentet slet intet run har; ``verdict`` er tom når
    leverancen ikke bærer en entydig dom.
    """
    row = conn.execute(
        "SELECT run_id, agent_id, status, output_summary, output_payload_json FROM agent_runs "
        "WHERE assignment_id=? ORDER BY attempt_no DESC, created_at DESC LIMIT 1",
        (reviewer_assignment_id,)).fetchone()
    if row is None:
        return {"run_id": "", "agent_id": "", "run_status": "", "text": "",
                "verdict": "", "found": False}
    text = ""
    try:
        payload = json.loads(row["output_payload_json"] or "{}")
        if isinstance(payload, dict):
            text = str(payload.get("text") or "")
    except ValueError:
        text = ""
    if not text:
        text = str(row["output_summary"] or "")
    return {"run_id": row["run_id"], "agent_id": row["agent_id"], "run_status": row["status"],
            "text": text, "verdict": _verdict_from_delivery(text), "found": True}

#: Paths whose change is never "normal integration": they carry deployment,
#: release, CI, secrets, mandate/policy or branch-policy authority.
PROTECTED = re.compile(
    r"(^|/)(\.github/|\.githooks/|hooks/|deploy[^/]*|release[^/]*|\.env[^/]*|[^/]*secret[^/]*|"
    r"[^/]*credential[^/]*|session_mandate\.py|governance_policy\.py|agent_integration_policy\.py|"
    r"integration_authorization\.py|db_agent_approvals\.py|db_agent_integration_alias\.py|agent_integration\.py|"
    r"install_git_hooks\.py|commit_with_attribution\.py|\.commit-attribution-baseline)",
    re.IGNORECASE)


def capability(repo: str) -> str:
    return f"agent_integration:{repo}"


def _refuse(code: str, why: str, **extra: Any) -> dict[str, Any]:
    return {"status": "refused", "code": code, "error": why, "needs_owner": True, **extra}


def record_review(*, owner_user_id: str, builder_assignment_id: str, reviewer_assignment_id: str,
                  verdict: str, notes: str = "") -> dict[str, Any]:
    """Record a reviewer's verdict bound to the revision the reviewer was HANDED (F05).

    The hash is frozen at dispatch (``agent_review_basis``) and re-verified here against the
    worktree, so a reviewer that read D1 can never have its verdict recorded against D2.
    """
    verdict = str(verdict or "").strip().lower()
    if verdict not in VERDICTS:
        return {"status": "error", "code": "INVALID", "error": f"verdict skal være en af {sorted(VERDICTS)}"}
    try:
        wt = ai._retained_worktree(owner_user_id, builder_assignment_id)
        current_hash = ai._snapshot(wt)["diff_sha256"]
    except Exception as exc:  # returneres som fejl til kalderen
        return {"status": "error", "code": "NO_WORKTREE", "error": str(exc)[:200]}
    conn = _conn()
    b = conn.execute("SELECT agent_id, owner_user_id FROM agent_assignments WHERE assignment_id=?",
                     (builder_assignment_id,)).fetchone()
    r = conn.execute("SELECT a.agent_id, a.status, a.owner_user_id, a.parent_agent_id, g.role FROM agent_assignments a "
                     "LEFT JOIN agent_registry g ON g.agent_id=a.agent_id WHERE a.assignment_id=?",
                     (reviewer_assignment_id,)).fetchone()
    if b is None or r is None or r["owner_user_id"] not in ejer_former(owner_user_id):
        return {"status": "error", "code": "INVALID_SCOPE", "error": "ukendt builder- eller reviewer-assignment"}
    if reviewer_assignment_id == builder_assignment_id or r["agent_id"] == b["agent_id"]:
        return {"status": "error", "code": "SELF_REVIEW",
                "error": "en builder kan ikke være sin egen reviewer"}
    if str(r["role"] or "") != "reviewer" or r["parent_agent_id"] != appr.PARENT:
        return {"status": "error", "code": "NOT_INDEPENDENT_REVIEWER",
                "error": "reviewer skal være en reviewer-agent startet af Jarvis"}
    if r["status"] != "completed":
        return {"status": "error", "code": "REVIEW_NOT_DONE", "error": f"reviewen er {r['status']}"}
    basis = appr.get_review_basis(reviewer_assignment_id=reviewer_assignment_id)
    if basis is None:
        return {"status": "error", "code": "REVIEW_NOT_VERIFIED",
                "error": "reviewet har ingen frosset revision — start det via review_agent_work"}
    if basis["builder_assignment_id"] != builder_assignment_id:
        return {"status": "error", "code": "REVIEW_TARGET_MISMATCH",
                "error": "review-basis peger på en anden builder"}
    if current_hash != basis["diff_sha256"]:
        return {"status": "error", "code": "STALE_REVIEW",
                "error": "worktree'en er ændret siden revieweren fik den udleveret — start et nyt review"}
    delivery = _reviewer_final_delivery(conn, reviewer_assignment_id)
    if not delivery["found"]:
        return {"status": "error", "code": "REVIEW_RUN_MISMATCH",
                "error": "reviewer-assignmentet har intet afsluttende run"}
    if delivery["run_status"] != "completed":
        return {"status": "error", "code": "REVIEW_RUN_MISMATCH",
                "error": f"reviewerens afsluttende run er {delivery['run_status']}, ikke completed"}
    if not delivery["verdict"]:
        return {"status": "error", "code": "REVIEW_VERDICT_MISMATCH",
                "error": "reviewerens afsluttende leverance bærer ingen entydig dom (DOM: <verdict>)"}
    if delivery["verdict"] != verdict:
        return {"status": "error", "code": "REVIEW_VERDICT_MISMATCH",
                "error": f"den registrerede dom «{verdict}» matcher ikke leverancens «{delivery['verdict']}»"}
    rid = f"rev-{uuid.uuid4().hex[:14]}"
    conn.execute("INSERT INTO agent_integration_reviews VALUES (?,?,?,?,?,?,?)",
                 (rid, builder_assignment_id, reviewer_assignment_id, basis["diff_sha256"], verdict,
                  str(notes or "")[:500], _now_iso()))
    conn.commit()
    return {"status": "ok", "review_id": rid, "diff_sha256": basis["diff_sha256"], "verdict": verdict}


def _source_pin(row, text: str) -> str:
    """Bind the exact reviewed message and delivery to the existing decision audit."""
    values = [row[key] for key in (
        "message_id", "last_run_id", "source_binding_json", "payload_json",
        "builder_run_id", "requirements_sha256", "builder_assignment_id", "diff_sha256",
    )]
    data = json.dumps([*values, text], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def _review_source(conn, assignment_id, delivery):
    """Missing projection metadata never changes an integration verdict."""
    import sqlite3
    try:
        row = conn.execute(
            "SELECT o.message_id, o.last_run_id, a.source_binding_json, o.payload_json, "
            "b.builder_run_id, b.requirements_sha256, b.builder_assignment_id, b.diff_sha256 "
            "FROM agent_result_outbox o JOIN agent_assignments a USING(assignment_id) "
            "JOIN agent_review_basis b ON b.reviewer_assignment_id=a.assignment_id "
            "WHERE o.assignment_id=? AND o.result_type='agent_result' AND o.last_run_id=?",
            (assignment_id, delivery["run_id"]),
        ).fetchone()
        if row and row["source_binding_json"]:
            return _source_pin(row, delivery["text"])
    except (sqlite3.Error, TypeError, ValueError):
        logger.warning("review source unavailable")
    return ""


def _review_ok(builder_assignment_id: str, diff_hash: str, *,
               source: list[str] | None = None) -> tuple[bool, str, str]:
    """Latest verdict for THIS diff must be explicitly positive. A later non-positive one overrides."""
    conn = _conn()
    row = conn.execute(
        "SELECT review_id, reviewer_assignment_id, verdict FROM agent_integration_reviews "
        "WHERE builder_assignment_id=? AND diff_sha256=? "
        "ORDER BY created_at DESC, rowid DESC LIMIT 1", (builder_assignment_id, diff_hash)).fetchone()
    if row is None:
        return False, "", "ingen review af denne revision"
    if row["verdict"] != POSITIVE:
        return False, row["review_id"], f"seneste review er «{row['verdict']}», ikke approved"
    basis = appr.get_review_basis(reviewer_assignment_id=row["reviewer_assignment_id"])
    if basis is None or basis["diff_sha256"] != diff_hash:
        return False, row["review_id"], "reviewet er ikke bundet til en dokumenteret revision"
    delivery = _reviewer_final_delivery(conn, row["reviewer_assignment_id"])
    if (not delivery["found"] or delivery["run_status"] != "completed"
            or delivery["verdict"] != row["verdict"]):
        return False, row["review_id"], "dommen matcher ikke reviewerens afsluttende leverance"
    if source is not None:
        source.append(_review_source(conn, row["reviewer_assignment_id"], delivery))
    return True, row["review_id"], ""


def _run_tests(argv: list[str], cwd: str) -> tuple[bool, str]:
    if not argv or not all(isinstance(a, str) and a for a in argv):
        return False, "ingen testkommando — tests er påkrævet"
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=TEST_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as exc:  # returneres som fejl til kalderen
        return False, f"tests kunne ikke køres: {type(exc).__name__}"
    tail = (p.stdout or p.stderr or "").strip().splitlines()[-1:] or [""]
    return p.returncode == 0, f"exit={p.returncode} {tail[0][:120]}"


def decide_integration(*, approval_id: str, mandate_id: str, test_argv: list[str],
                       session_id: str = "") -> dict[str, Any]:
    """Jarvis' standing-policy decision on one integration approval; executes it when approved.

    Returns ``status: refused`` with ``needs_owner: True`` for every unmet
    condition — the approval stays pending for the human path.
    """
    if not governance_policy.policy_integration_enabled():
        return _refuse("POLICY_OFF", "politik-integration er slået fra (nødstop eller owner-beslutning)")
    r = appr.get(approval_id=str(approval_id or ""))
    if r is None or r.get("kind") != "integration":
        return _refuse("NOT_INTEGRATION", "ukendt approval eller ikke en integration")
    if r.get("parent_agent_id") != appr.PARENT:
        return _refuse("NOT_JARVIS_AGENT", "agenten blev ikke startet af Jarvis")
    import json
    args = json.loads(r["arguments_json"])
    repo = str(args.get("repo") or "")
    ok, why = session_mandate.verify_coverage(mandate_id, capability(repo), session_id=session_id)
    if not ok:
        return _refuse("MANDATE_INVALID", why)
    try:
        wt = ai._retained_worktree(r["owner_user_id"], r["assignment_id"])
        now = ai._snapshot(wt)
        if str(now.get("evidence") or "") == "commit-range" and now.get("file_status"):
            # Samme evidensgrundlag som reviewet: den verificerede commit-range.
            changed = list(now["file_status"])
        else:
            # The FULL list from the worktree: ``files_preview`` in the approval is cut for display.
            changed = ai.g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])
    except Exception as exc:  # returneres som fejl til kalderen
        return _refuse("NO_WORKTREE", str(exc)[:200])
    if now["diff_sha256"] != args.get("diff_sha256"):
        return _refuse("DIFF_CHANGED", "arbejdet er ændret siden anmodningen — anmod igen")
    if int(args.get("files") or 0) != len(changed):
        return _refuse("INCOMPLETE_FILE_LIST", "filantallet stemmer ikke med anmodningen — kan ikke verificere scope")
    bad = [f"{f['status']} {f['path']}" for f in changed
           if f["status"].upper().startswith("D") or PROTECTED.search(f["path"].replace("\\", "/"))]
    if bad:
        return _refuse("PROTECTED_OR_DESTRUCTIVE", "sletning eller beskyttet sti kræver ejerens godkendelse",
                       paths=bad[:10])
    if ai.g.resolve_commit(wt["repo_path"], args["target_ref"]) != args["target_commit"]:
        return _refuse("HEAD_MOVED", "target-ref er flyttet siden anmodningen — anmod igen")
    source: list[str] = []
    rev_ok, review_id, rev_why = _review_ok(r["assignment_id"], now["diff_sha256"], source=source)
    if not rev_ok:
        return _refuse("REVIEW_MISSING_OR_NEGATIVE", rev_why)
    t_ok, t_info = _run_tests(list(test_argv or []), wt["path"])
    if not t_ok:
        return _refuse("TESTS_NOT_GREEN", t_info)
    pin = f"source={source[0]} " if source and source[0] else ""
    evidence = (f"mandate={mandate_id} review={review_id} diff={now['diff_sha256'][:12]} "
                f"{pin}tests[{t_info}] repo={repo}")
    try:
        decided = appr.decide_by_policy(approval_id=approval_id, digest=r["args_digest"],
                                        policy=f"standing-integration:{mandate_id}", evidence=evidence,
                                        review_id=review_id)
    except ContractError as exc:  # policy-afvisning returneres til kalderen
        return _refuse(exc.code, exc.detail)
    result = ai.execute_approved(decided)
    return {"status": "ok", "decided_by": decided.get("decided_by"), "evidence": evidence,
            "integration": {k: result.get(k) for k in ("status", "integrate_branch", "commit", "summary",
                                                       "error_code", "conflicts")}}
