"""Integration af en kodeagents arbejde - foerste forbruger af approval-flowet (agent-contract-v1 F4d, spec 8.1/8.2).

Et afsluttet agentrun merger ALDRIG selv sit worktree. Integration er en saerskilt handling der kraever en
menneskelig godkendelse bundet til DIFFENS hash:

1. ``request_integration`` (Jarvis' vaerktoej) opretter en approval ``integrate_worktree`` med worktree, branch,
   base-commit, diff-hash, repo og en forhaandsvisning af de aendrede filer. Jarvis kan ikke godkende den.
2. Et menneske godkender (Desk -> API). Argumenterne kan ikke aendres uden en ny approval, og arbejdet i
   worktree'et kan heller ikke: er diffen en anden nu end ved anmodningen, afvises integrationen.
3. ``execute_approved`` bruger approvalen (hoejst én gang), skriver agentens arbejde som ét commit paa
   ``agent/<assignment>`` og fletter det med ``git merge-tree`` ovenpaa target-reffens nuvaerende spids til en NY gren
   ``integrate/<assignment>``. Intet working tree eller index roeres - hverken Bjoerns eller nogen andens. En
   eksisterende gren overskrives aldrig. Ved konflikt oprettes intet; konfliktfilerne rapporteres. Bjoern
   fast-forwarder selv sin hovedgren: ``git merge --ff-only integrate/<assignment>``.
   Er target-reffen gaaet FREMAD siden anmodningen, gaelder godkendelsen stadig (den er bundet til diffen);
   er den godkendte base ikke laengere i dens historik, afvises der med ``HEAD_MOVED``.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from typing import Any

from core.runtime import db_agent_approvals as appr
from core.runtime.db_agent_contract import ContractError, _conn, _now_iso
from core.services import agent_worktree_git as g
from core.services import agent_worktrees as wtm
from core.services.integration_authorization import record_authorization
from core.services.commit_attribution import (
    CommitAttribution,
    new_manual_run_id,
    render_attributed_message,
)

logger = logging.getLogger(__name__)

TOOL_NAME = "integrate_worktree"
PREVIEW_FILES = 30
DEFAULT_TARGET_REF = "refs/heads/main"
TARGET_REF_KEY = "integration_target_ref"
TARGET_REF_ENV = "JARVIS_INTEGRATION_TARGET_REF"


def target_ref() -> str:
    """Grenen integrationen flettes ovenpaa. ``integration_target_ref`` i runtime.json (eller
    ``JARVIS_INTEGRATION_TARGET_REF``) styrer den; uden noeglen er det hovedgrenen.

    Laeses ved hvert kald, ikke ved import: en aendret target skal gaelde uden genstart.
    En ugyldig runtime.json propagerer som fejl — et tavst fald til hovedgrenen ville sende
    arbejdet det forkerte sted hen.
    """
    env = os.environ.get(TARGET_REF_ENV, "").strip()
    if env:
        return env
    from core.runtime.config import SETTINGS_FILE

    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:  # ingen runtime.json endnu — standardmålet (hovedgrenen) gælder
        return DEFAULT_TARGET_REF
    value = str(data.get(TARGET_REF_KEY) or "").strip()
    return value or DEFAULT_TARGET_REF


# request_integration har en parameter der ogsaa hedder target_ref; den skygger for
# funktionen ovenfor, saa opslaget i runtime.json naas gennem dette alias.
_configured_target_ref = target_ref

# Genererede reference-dokumenter er build-artefakter: deres indhold er en funktion af kilden
# (scripts/api_docs_gen.py, api_reference_gen.py, capabilities_gen.py, docs_drift_check.py), ikke
# af agentens arbejde. Agentens kopi er genereret fra basen og er derfor foraeldet i det oejeblik
# target-reffen er flyttet — og saa konflikterer fletningen i dem, hver gang, ogsaa naar koden er
# ren. Maalt 3/12-2026: to godkendte integrationer blev brsendt paa praecis disse fire filer mens
# deres tests var groenne. Paritet med scripts/enforce_commit_hygiene.py er pinnet af
# tests/test_agent_integration_generated_docs.py.
GENERATED_DOC_FILES = frozenset({
    "docs/reference/DOCSTRING_COVERAGE.md",
    "docs/reference/API_REFERENCE.md",
    "docs/reference/CAPABILITIES.md",
    "docs/drift_report.json",
})
GENERATED_DOC_PREFIXES = ("docs/reference/api/",)


def _is_generated_doc(path: str) -> bool:
    """Er stien en deterministisk genereret artefakt der ikke hoerer i en agent-diff?"""
    value = str(path or "").replace("\\", "/").lstrip("/")
    return value in GENERATED_DOC_FILES or value.startswith(GENERATED_DOC_PREFIXES)



def _retained_worktree(owner_user_id: str, assignment_id: str) -> dict[str, Any]:
    wt = wtm.get_for_assignment(owner_user_id=owner_user_id, assignment_id=assignment_id)
    if wt is None:
        raise ContractError("INVALID_SCOPE", "assignmentet har intet worktree for denne ejer")
    if wt["status"] != "retained":
        raise ContractError("INVALID_TRANSITION", f"worktree'et er {wt['status']}, ikke retained")
    return wt


def _checked_out_branch(wt: dict[str, Any], gitdir: str) -> str:
    """Laes HEAD fra det betroede gitdir, og undgaa agentens skrivbare .git-fil."""
    ref = g.run_git(["symbolic-ref", "HEAD"], cwd=wt["path"],
                    env={"GIT_DIR": gitdir, "GIT_WORK_TREE": wt["path"]}).stdout.decode().strip()
    if not ref.startswith("refs/heads/"):
        raise g.GitError("worktree'ets HEAD peger ikke paa en lokal gren")
    return ref.removeprefix("refs/heads/")


def _snapshot(wt: dict[str, Any]) -> dict[str, Any]:
    """Hvad der staar i worktree'et NU: diff-hash + filer. Samme beregning ved anmodning og ved udfoerelse.

    16/12-2026: hashen skal vaere den SAMME som review-overdragelsen binder dommen til.
    Overdragelsen maaler commit-rangen ``base..source`` i agentens private gitdir; den
    stagede worktree-diff mod base_commit er en ANDEN beregning og gav en anden hash for
    samme leverance. Da reviewet nu fryses paa overdragelsens hash, ville
    ``record_review`` ellers afvise hver eneste dom som STALE_REVIEW.
    """
    from core.services.agent_council import review_transfer, _delivery_candidates
    transfer = review_transfer(worktree=wt, requirements="")
    if transfer.get("status") == "ok":
        return {"worktree_id": wt["worktree_id"], "branch": _checked_out_branch(wt, transfer["gitdir"]), "base_commit": transfer["base_sha"],
                "repo": wt["repo_path"], "diff_sha256": transfer["diff_sha256"],
                "files": len(transfer["files"]),
                "files_preview": [f"{f['status']} {f['path']}" for f in
                                  (transfer.get("file_status") or [])[:PREVIEW_FILES]],
                "file_status": transfer.get("file_status") or [],
                "source_sha": transfer["source_sha"], "tree_sha": transfer["tree_sha"],
                "evidence": "commit-range"}
    # En commit-leverance med uverificerbar baseline maa ikke falde tilbage til
    # en disk-diff mod en muligvis forkert registreret base.
    if any(c["head"] != wt["base_commit"] for c in _delivery_candidates(wt)):
        raise g.GitError(str(transfer.get("reason") or "leverancens commit-range kunne ikke verificeres"))
    diff = g.diff_against(wt["gitdir"], wt["path"], wt["base_commit"])
    files = g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])
    return {"worktree_id": wt["worktree_id"], "branch": _checked_out_branch(wt, wt["gitdir"]), "base_commit": wt["base_commit"],
            "repo": wt["repo_path"], "diff_sha256": hashlib.sha256(diff).hexdigest(), "files": len(files),
            "files_preview": [f"{f['status']} {f['path']}" for f in files[:PREVIEW_FILES]],
            "evidence": "worktree-diff"}


def request_integration(*, owner_user_id: str, origin_session_id: str, assignment_id: str,
                        target_ref: str = "") -> dict[str, Any]:
    """Opret (eller genfind) approvalen. Kaster ``ContractError`` ved ukendt/ugyldigt worktree.

    16/12/2026: maalbranchen er et VALG, ikke en konstant. En leverance hvis autoriserede
    baseline ikke ligger i maalbranchens historik maa ikke integreres der: fletningens
    foraeldre ville traekke hele historikken mellem baseline og maalbranchen med ind
    (pilot: node-binding ligger oven paa UI-grenen 4133c67ae, ikke paa main).
    """
    wt = _retained_worktree(owner_user_id, assignment_id)
    registered = str(wt.get("owner_user_id") or owner_user_id)
    alias = None
    if registered != owner_user_id:
        from core.runtime.db_agent_integration_alias import capture
        alias = capture(_conn(), owner_user_id, wt, origin_session_id, assignment_id)
    ref = str(target_ref or "").strip() or _configured_target_ref()
    try:
        snap = _snapshot(wt)
        branch = snap["branch"]
        if branch != wt["branch"] and not branch.startswith(wt["branch"] + "-"):
            raise ContractError("INVALID_SCOPE", "leverancens gren tilhoerer ikke assignmentet")
        head = g.resolve_commit(wt["repo_path"], ref)
        base = str(snap.get("base_commit") or "")
        if snap.get("evidence") == "commit-range" and base and not g.is_ancestor(wt["repo_path"], base, head):
            raise ContractError(
                "TARGET_MISMATCH",
                f"leverancens baseline {base[:12]} ligger ikke i maalbranchen {ref} - "
                "en integration ville traekke ureviewet historik med gennem merge-foraeldrene")
        snap.update(target_ref=ref, target_commit=head)
    except g.GitError as exc:
        raise ContractError("INVALID_SCOPE", f"aendringerne kunne ikke laeses: {exc.detail}") from exc
    if snap["files"] == 0:
        raise ContractError("INVALID_TRANSITION", "agenten har ikke aendret noget at integrere")
    return appr.request(owner_user_id=owner_user_id, origin_session_id=origin_session_id,
                        assignment_id=assignment_id, tool_name=TOOL_NAME, arguments=snap, kind="integration",
                        requested_by="jarvis", risk_class="integration", _integration_alias=alias)


def _result_message(approval: dict[str, Any], payload: dict[str, Any]) -> None:
    """Fortael parenten hvordan det gik, via den samme udbakke som agentresultater (ét svar pr. approval)."""
    conn = _conn()
    a = conn.execute("SELECT agent_id, parent_agent_id, parent_run_id FROM agent_assignments WHERE assignment_id=?",
                     (approval["assignment_id"],)).fetchone()
    body = {"agent_id": a["agent_id"], "assignment_id": approval["assignment_id"], "last_run_id": approval["run_id"],
            "attempt_run_ids": [], "artifact_ref": "", "artifact_error": "", "error_phase": "", **payload}
    now = _now_iso()
    conn.execute(
        "INSERT OR IGNORE INTO agent_result_outbox (message_id, assignment_id, result_type, owner_user_id, "
        "origin_session_id, sender_agent_id, recipient_agent_id, parent_run_id, last_run_id, payload_json, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (f"msg-{uuid.uuid4().hex[:16]}", approval["assignment_id"], f"integration:{approval['approval_id']}",
         approval["owner_user_id"], approval["origin_session_id"], a["agent_id"], a["parent_agent_id"],
         a["parent_run_id"], approval["run_id"], json.dumps(body, ensure_ascii=False), now, now))
    conn.commit()


def execute_approved(approval: dict[str, Any]) -> dict[str, Any]:
    """Udfoer en GODKENDT integration. Bruger approvalen foerst (hoejst én gang)."""
    aid = approval["approval_id"]
    if approval["kind"] != "integration" or approval["tool_name"] != TOOL_NAME:
        return {"status": "ignored"}
    if not appr.consume(approval_id=aid, digest=approval["args_digest"]):
        return {"status": "not_consumed"}                      # en anden har allerede udfoert den, eller den er udloebet
    outcome: dict[str, Any] = {"status": "failed", "summary": "", "error_code": "INTEGRATION_FAILED"}
    args: dict[str, Any] = {}
    try:
        args = json.loads(approval["arguments_json"])
        wt = _retained_worktree(approval["owner_user_id"], approval["assignment_id"])
        now = _snapshot(wt)
        head = g.resolve_commit(wt["repo_path"], args["target_ref"])
        if now["branch"] != args["branch"] or (
                now["branch"] != wt["branch"] and not now["branch"].startswith(wt["branch"] + "-")):
            outcome.update(error_code="BRANCH_CHANGED", summary="leverancens gren er aendret - anmod igen")
        elif now["diff_sha256"] != args["diff_sha256"]:
            outcome.update(error_code="DIFF_CHANGED", summary="arbejdet er aendret siden godkendelsen - anmod igen")
        elif not g.is_ancestor(wt["repo_path"], args["target_commit"], head):
            # Fremad-bevaegelse er ikke en konflikt (typisk en soesterintegration). Kun naar den godkendte
            # base ikke laengere er i target-reffens historik, er grundlaget for kortet vaek.
            outcome.update(
                error_code="HEAD_MOVED",
                summary="target-ref er omskrevet siden godkendelsen - anmod igen",
            )
        else:
            outcome = _merge({**wt, "branch": now["branch"]}, approval, args, head)
    except Exception as exc:
        logger.warning("integration %s fejlede", aid, exc_info=True)
        outcome.update(summary=f"{type(exc).__name__}: {exc}"[:300])
    finally:
        # Terminal post FOERST og uanset hvad: forbrug uden udfald maa ikke kunne ske tavst.
        _record_outcome(approval, outcome)
    try:
        _result_message(approval, outcome)
    except Exception:
        logger.warning("integration %s: resultatbesked kunne ikke skrives", aid, exc_info=True)
    # Worktree'et stemples IKKE her. ``integrated`` fra ``_merge`` betyder kun at ``integrate/<asg>``
    # findes; hovedgrenen er ikke flyttet, og ref-gaten kan afvise fast-forwarden (maalt 29/11-2026:
    # worktree decided/integrated mens arbejdet ikke var i main). ``reconcile_integrated`` stempler
    # foerst naar arbejdet er observeret som ancestor af target-ref.
    return outcome


def _record_outcome(approval: dict[str, Any], outcome: dict[str, Any]) -> None:
    """Skriv ``integrated`` (med commit-sha) eller ``failed`` (med fejlkode + aarsag) og log ét journal-spor."""
    aid, asg = approval["approval_id"], approval["assignment_id"]
    ok = outcome.get("status") == "integrated"
    if ok:
        event, detail = "integrated", str(outcome.get("commit", ""))
    else:
        event = "failed"
        detail = f"{outcome.get('error_code') or outcome.get('status')}: {outcome.get('summary', '')}"
    try:
        appr.record_terminal(approval_id=aid, event=event, detail=detail)
    except Exception:
        logger.error("integration %s (%s): terminal audit-post kunne IKKE skrives", aid, asg, exc_info=True)
    (logger.warning if not ok else logger.info)("integration %s assignment=%s udfald=%s %s", aid, asg, event, detail)


def reconcile_unterminated(*, min_age_s: float = 300.0) -> list[str]:
    """Forbrugte integrationer uden terminal post (f.eks. processen doede midt i udfoerelsen) faar ``failed``.
    Genkoerer aldrig integrationen; en approval bruges hoejst én gang."""
    from datetime import UTC, datetime

    done = []
    for r in appr.consumed_without_terminal(kind="integration"):
        try:      # en integration der stadig koerer maa ikke erklaeres afbrudt
            if (datetime.now(UTC) - appr._parse(r["consumed_at"])).total_seconds() < min_age_s:
                continue
        except Exception:  # kan consumed_at ikke laeses, maa raekken ikke erklaeres afbrudt: hellere springe over end at stemple en integration der maaske koerer
            pass
        if appr.record_terminal(approval_id=r["approval_id"], event="failed",
                                detail="INTERRUPTED: forbrugt uden udfald (proces afbrudt?)"):
            logger.error("integration %s assignment=%s udfald=failed INTERRUPTED", r["approval_id"], r["assignment_id"])
            done.append(r["approval_id"])
    return done


def reconcile_integrated() -> list[str]:
    """Stempl ``decided/integrated`` paa retained worktrees hvis arbejde FAKTISK er i target-ref.

    Beviset er git selv: en commit der har en autorisations-post for assignmentet (merge-committen
    eller agent-committen) er ancestor af target-reffens nuvaerende spids. Afvist/ikke-udfoert
    fast-forward => worktree'et forbliver ``retained``. Idempotent og self-safe pr. raekke.
    """
    from core.services.agent_review_landing import record_observation

    done: list[str] = []
    rows = _conn().execute(
        "SELECT w.worktree_id, w.owner_user_id, a.repo_path, a.target_ref, a.integrate_commit, "
        "a.approval_id, a.assignment_id AS builder, a.target_commit, a.diff_sha256 AS diff, "
        "a.consumed_at AS applied, p.decision_note, p.args_digest, "
        "(a.consumed_at IS NOT NULL AND p.decided_by LIKE 'policy:standing-integration:%' "
        " AND instr(p.decision_note,' source=')>0 AND EXISTS ("
        " SELECT 1 FROM agent_approval_audit j WHERE j.approval_id=a.approval_id "
        " AND j.event='integrated' AND j.actor='runtime' AND j.detail=a.integrate_commit)) AS exact_review "
        "FROM agent_worktrees w JOIN agent_integration_authorizations a ON a.assignment_id = w.assignment_id "
        "LEFT JOIN agent_approvals p ON p.approval_id=a.approval_id AND p.assignment_id=a.assignment_id "
        "WHERE w.status='retained' ORDER BY exact_review DESC").fetchall()
    decided_ids = set()
    for r in rows:
        try:
            if r["worktree_id"] in decided_ids:
                continue
            if not g.is_ancestor(r["repo_path"], r["integrate_commit"], r["target_ref"]):
                continue
            decision = wtm.decide(owner_user_id=r["owner_user_id"], worktree_id=r["worktree_id"],
                                  decision="integrated")
            done.append(r["worktree_id"])
            decided_ids.add(r["worktree_id"])
            record_observation(r, decision["decided_at"])
        except Exception:  # noqa: BLE001 — en raekke maa ikke stoppe de andre
            logger.warning("reconcile_integrated fejlede for %s", r["worktree_id"], exc_info=True)
    return done


def _attributed_message(message: str, approval: dict[str, Any]) -> str:
    """Saet de seks attribution-trailere paa en commit-besked fra integrations-flowet.

    Maalt 8/11-2026: begge commits paa ``agent/<asg>`` og ``integrate/<asg>`` blev
    skrevet med en raa besked, saa pre-push-vagten afviste HELE rangen og en
    godkendt integration strukturelt ikke kunne naa ``origin/main``. Arbejdet
    laaste sig paa en lokal gren, hver gang.

    ``Approved-By`` er ``policy:integration-approved`` og ikke et personnavn:
    godkendelsen kom gennem approval-flowet, og traileren skal vaere sand ogsaa
    naar ejeren ikke er Bjoern. Et personnavn ville kraeve medlemskab af
    ``ACTOR_REGISTRY``, som kun har de faste aktorer.
    """
    run_id = str(approval.get("run_id") or approval.get("parent_run_id") or "").strip()
    attribution = CommitAttribution(
        actor="jarvis",
        actor_type="agent",
        run_id=run_id or new_manual_run_id(),
        session_id=str(approval.get("origin_session_id") or "").strip() or "none",
        origin="autonomous",
        approved_by="policy:integration-approved",
    )
    return render_attributed_message(message, attribution)


def _rev_blob(repo: str, rev: str, path: str) -> str:
    """Blob-id for ``rev:path``, eller tom streng naar stien ikke findes i revisionen."""
    proc = g.run_git(["rev-parse", "--verify", "-q", f"{rev}:{path}"], cwd=repo, check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def _verify_integration_tree(repo: str, tree: str, transfer: dict[str, Any], head: str,
                             excluded: set[str] | None = None) -> list[str]:
    """Efterproev det FAKTISKE integrationstrae mod den reviewede leverance.

    ``excluded`` er de genererede artefakter der bevidst holdes paa basens indhold (samme
    regel som ``_merge``): de baerer ikke den reviewede blob og skal ikke maales paa den.
    """
    problems: list[str] = []
    for f in transfer.get("file_status") or []:
        path, st = str(f["path"]), str(f.get("status") or "M")[:1].upper()
        if path in (excluded or set()):
            continue
        head_blob = _rev_blob(repo, head, path)
        base_blob = _rev_blob(repo, transfer["base_sha"], path)
        got = _rev_blob(repo, tree, path)
        if st == "D":
            if got and head_blob == base_blob:
                problems.append(f"{path}: slettet i leverancen men findes i integrationstraeet")
            continue
        want = _rev_blob(repo, transfer["tree_sha"], path)
        if (not want or got != want) and head_blob == base_blob:
            problems.append(f"{path}: integrationstraeet baerer ikke det reviewede indhold")
    return problems


def _merge_verified(wt: dict[str, Any], approval: dict[str, Any], args: dict[str, Any], head: str) -> dict[str, Any]:
    """Integration bundet til det VERIFICEREDE source-trae (commit-range), ikke worktreets index.

    Traeet hentes fra agentens private gitdir til repoets objektlager, committes ovenpaa den
    verificerede base, og den faktiske fletning efterproeves FOER nogen ref-mutation.
    """
    from core.services.agent_council import review_transfer, _private_gitdir
    repo, assignment = wt["repo_path"], approval["assignment_id"]
    transfer = review_transfer(worktree=wt, requirements="")
    if (transfer.get("status") != "ok"
            or _checked_out_branch(wt, transfer["gitdir"]) != args["branch"]
            or transfer.get("source_sha") != args.get("source_sha")
            or transfer.get("tree_sha") != args.get("tree_sha")
            or transfer.get("diff_sha256") != args.get("diff_sha256")):
        return {"status": "failed", "error_code": "DIFF_CHANGED",
                "summary": "leverancen matcher ikke den godkendte overdragelse - anmod igen"}
    if not g.is_ancestor(repo, transfer["base_sha"], head):
        return {"status": "failed", "error_code": "TARGET_MISMATCH",
                "summary": "maalbranchen indeholder ikke leverancens baseline - fletningen ville "
                           "traekke ureviewet historik med"}
    gitdir = str(transfer.get("gitdir") or "") or _private_gitdir(wt)
    if not gitdir:
        return {"status": "failed", "error_code": "EVIDENCE_UNAVAILABLE",
                "summary": "leverancens objektlager (gitdir) mangler"}
    g.run_git(["fetch", "--no-tags", "--no-write-fetch-head", gitdir, transfer["source_sha"]],
              cwd=repo, check=False)
    typ = g.run_git(["cat-file", "-t", transfer["tree_sha"]], cwd=repo, check=False)
    if typ.returncode != 0 or typ.stdout.decode().strip() != "tree":
        return {"status": "failed", "error_code": "EVIDENCE_UNAVAILABLE",
                "summary": "leverancens trae kunne ikke hentes til repoets objektlager"}
    # Genererede artefakter er build-output, ikke agentens arbejde: hold dem paa basens
    # indhold saa fletningen tager target's nyeste generering (samme regel som _merge).
    generated = sorted(str(f["path"]) for f in (transfer.get("file_status") or [])
                       if _is_generated_doc(str(f.get("path") or "")))
    agent_tree = g.tree_excluding(repo, transfer["tree_sha"], transfer["base_sha"], generated)
    agent_commit = g.commit_tree(repo, agent_tree, [transfer["base_sha"]],
                                 _attributed_message(f"Agent {wt['agent_id']}: {assignment}", approval))
    ref = f"refs/heads/integrate/{g.safe_name(assignment, 'assignment_id')}"
    if g.ref_exists(repo, ref):
        return {"status": "failed", "error_code": "BRANCH_EXISTS", "summary": f"{ref} findes allerede"}
    tree, conflicts = g.merge_tree(repo, head, agent_commit)
    if tree is None:
        return {"status": "conflict", "error_code": "MERGE_CONFLICT", "conflicts": conflicts,
                "summary": f"konflikt i {len(conflicts)} fil(er) ift. repoets nuvaerende HEAD: {', '.join(conflicts[:10])}"}
    problems = _verify_integration_tree(repo, tree, transfer, head, excluded=set(generated))
    if problems:
        return {"status": "failed", "error_code": "INTEGRATION_TREE_MISMATCH",
                "summary": "integrationstraeet matcher ikke den reviewede leverance: " + "; ".join(problems[:10])}
    # Foerst nu ref-mutationerne.
    agent_ref = f"refs/heads/{wt['branch']}"
    if g.ref_exists(repo, agent_ref):
        old = g.resolve_commit(repo, agent_ref)
        if old not in (transfer["source_sha"], wt["base_commit"], transfer["base_sha"]):
            return {"status": "failed", "error_code": "BRANCH_CHANGED",
                    "summary": "agentens gren matcher ikke den verificerede leverance"}
        g.set_ref(repo, agent_ref, agent_commit, old)
    else:
        g.create_ref(repo, agent_ref, agent_commit)
    merged = g.commit_tree(repo, tree, [head, agent_commit],
                           _attributed_message(f"Integrate agent work {assignment}", approval))
    for commit, base in ((merged, head), (agent_commit, transfer["base_sha"])):
        record_authorization(
            approval_id=approval["approval_id"], assignment_id=assignment, repo=repo,
            target_ref=args["target_ref"], target_commit=base, integrate_commit=commit,
            diff_sha256=args["diff_sha256"])
    g.create_ref(repo, ref, merged)
    return {"status": "integrated", "integrate_branch": ref.removeprefix("refs/heads/"), "commit": merged,
            "agent_branch": wt["branch"], "agent_commit": agent_commit, "merged_into": head,
            "summary": f"integreret i gren {ref.removeprefix('refs/heads/')} (ovenpaa {head[:12]}); "
                       f"fast-forward din hovedgren selv: git merge --ff-only {ref.removeprefix('refs/heads/')}"}


def _merge(wt: dict[str, Any], approval: dict[str, Any], args: dict[str, Any], head: str) -> dict[str, Any]:
    """Flet agentens arbejde ovenpaa ``head`` (target-reffens spids nu; efterkommer af den godkendte base)."""
    if str(args.get("evidence") or "") == "commit-range" and args.get("tree_sha") and args.get("source_sha"):
        return _merge_verified(wt, approval, args, head)
    repo = wt["repo_path"]
    assignment = approval["assignment_id"]
    # Grenen kan vaere flyttet frem siden anmodningen: agenten (eller en operatoer) kan selv have
    # committet i worktree'et. ``set_ref`` er en compare-and-swap, saa en frossen ``old`` afviste
    # arbejdet selv om indholdet var praecis det godkendte — maalt 9/11-2026, hvor godkendelsen
    # stod ``consumed`` og intet blev merget. Diff-hashen er allerede bekraeftet i
    # ``execute_approved``, saa her laeses grenens faktiske HEAD; arbejdet skrives fortsat som ÉT
    # commit ovenpaa basen, saa attributionen bliver i rangen.
    frem = g.commits_since(wt["gitdir"], wt["path"], wt["base_commit"])
    generated = sorted(f["path"] for f in
                       g.changed_files(wt["gitdir"], wt["path"], wt["base_commit"])
                       if _is_generated_doc(f["path"]))
    agent_commit = g.commit_worktree_tree_excluding(
        wt["gitdir"], wt["path"], wt["base_commit"],
        _attributed_message(f"Agent {wt['agent_id']}: {assignment}", approval),
        exclude_paths=generated)
    g.set_ref(repo, f"refs/heads/{wt['branch']}", agent_commit, frem[0] if frem else wt["base_commit"])
    approved = args["target_commit"]
    ref = f"refs/heads/integrate/{g.safe_name(assignment, 'assignment_id')}"
    if g.ref_exists(repo, ref):
        return {"status": "failed", "error_code": "BRANCH_EXISTS", "summary": f"{ref} findes allerede"}
    tree, conflicts = g.merge_tree(repo, head, agent_commit)
    agent_parent = wt["base_commit"]
    if tree is None and approved != wt["base_commit"]:
        # Target er flyttet og base-baseret fletning konflikterer: typisk har main omskrevet de samme linjer
        # som agentens arbejdstilstand allerede indeholder (maalt 3/12-2026, nexus_operations.py). Byg
        # agent-committen ovenpaa target med KUN agentens egne aendringer, saa kun en side er aendret.
        # Altid ovenpaa den GODKENDTE base, aldrig ``head``: retry overskriver hele filer, saa det der er
        # landet efter anmodningen skal igennem en aegte 3-vejs fletning og ikke kunne rulles tilbage.
        retry = g.commit_worktree_changes_onto(
            wt["gitdir"], wt["path"], wt["base_commit"], approved,
            _attributed_message(f"Agent {wt['agent_id']}: {assignment}", approval), exclude_paths=generated)
        retry_tree, retry_conflicts = (g.merge_tree(repo, head, retry) if retry else (None, conflicts))
        if retry_tree is not None:
            tree = retry_tree
            g.set_ref(repo, f"refs/heads/{wt['branch']}", retry, agent_commit)
            agent_commit, agent_parent, conflicts = retry, approved, []
        else:
            conflicts = retry_conflicts
    if tree is None:
        return {"status": "conflict", "error_code": "MERGE_CONFLICT", "conflicts": conflicts,
                "summary": f"konflikt i {len(conflicts)} fil(er) ift. repoets nuvaerende HEAD: {', '.join(conflicts[:10])}"}
    merged = g.commit_tree(repo, tree, [head, agent_commit],
                           _attributed_message(f"Integrate agent work {assignment}", approval))
    # Den beskyttede ref-gate kraever en autorisations-post pr. commit der baerer
    # integration-traileren. Baade merge-committen OG agent-committen (dens anden
    # foraelder) baerer ``Approved-By: policy:integration-approved``; en post for
    # merge-committen alene fik gaten til at afvise fast-forwarden med
    # «no approval record for <agent-commit>» (maalt 29/11-2026). Hver post bindes
    # til sin egen commits FOERSTE foraelder, fordi det er hvad gaten sammenligner
    # med — agent-committen skrives ovenpaa worktree'ets base (eller den godkendte base), ikke ovenpaa head.
    for commit, base in ((merged, head), (agent_commit, agent_parent)):
        record_authorization(
            approval_id=approval["approval_id"],
            assignment_id=assignment,
            repo=repo,
            target_ref=args["target_ref"],
            target_commit=base,
            integrate_commit=commit,
            diff_sha256=args["diff_sha256"],
        )
    g.create_ref(repo, ref, merged)
    return {"status": "integrated", "integrate_branch": ref.removeprefix("refs/heads/"), "commit": merged,
            "agent_branch": wt["branch"], "agent_commit": agent_commit, "merged_into": head,
            "summary": f"integreret i gren {ref.removeprefix('refs/heads/')} (ovenpaa {head[:12]}); "
                       f"fast-forward din hovedgren selv: git merge --ff-only {ref.removeprefix('refs/heads/')}"}


def run_pending() -> list[str]:
    """Supervisor-tik: godkendte, ubrugte integrationer (f.eks. besluttet lige foer en genstart) udfoeres."""
    conn = _conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM agent_approvals WHERE kind='integration' AND "
                                          "status='approved'").fetchall()]
    done = []
    for r in rows:
        if execute_approved(r).get("status") != "not_consumed":
            done.append(r["approval_id"])
    reconcile_integrated()          # ogsaa for fast-forwards Bjoern har lavet efter udfoerelsen
    return done
