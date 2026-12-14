"""Autonomy proposal queue — Niveau 2 fundament.

Holder strukturerede proposals fra Jarvis der venter på Bjørns
godkendelse. Dette er en separat lane fra capability-approvals
fordi:

- Capability approvals er per-call og kortvarige
- Autonomy proposals er forslag om bounded actions Jarvis vil tage
  selv hvis han fik lov, og kan godkendes asynkront via MC

Proposals har en kind, en payload, og et eksekvering-løfte.
Når en proposal approves kalder service'en den korrekte executor
og opdaterer status til executed eller failed.

Design-principper:
- Aldrig auto-approval (Bjørn er gate)
- Aldrig irreversible actions uden eksplicit confirmation
- Hver kind har sin egen executor — ny kind = ny handler
- Alle execution attempts logges som event for audit
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Callable
from uuid import uuid4

from core.eventbus.bus import event_bus
from core.runtime.db import (
    create_autonomy_proposal,
    get_autonomy_proposal,
    list_autonomy_proposals,
    resolve_autonomy_proposal,
)
from core.services.attributed_git_commit import commit_with_attribution
from core.services.commit_attribution import CommitAttribution
from core.services.git_actions import validate_explicit_paths

logger = logging.getLogger(__name__)


# Registry of executors per kind. Each executor takes the proposal
# payload and returns an execution result dict. Register additional
# kinds via register_proposal_executor().
_PROPOSAL_EXECUTORS: dict[str, Callable[[dict], dict]] = {}


def register_proposal_executor(kind: str, fn: Callable[[dict], dict]) -> None:
    """Register an executor for a proposal kind."""
    _PROPOSAL_EXECUTORS[kind] = fn


def get_registered_proposal_kinds() -> list[str]:
    return sorted(_PROPOSAL_EXECUTORS.keys())


def file_proposal(
    *,
    kind: str,
    title: str,
    rationale: str = "",
    payload: dict | None = None,
    created_by: str = "",
    session_id: str = "",
    run_id: str = "",
    tick_id: str = "",
    canonical_key: str = "",
) -> dict[str, object]:
    """File a new proposal in the queue.

    Returns the persisted proposal record (with generated proposal_id).
    """
    proposal_id = f"prop-{uuid4().hex[:16]}"
    proposal = create_autonomy_proposal(
        proposal_id=proposal_id,
        kind=kind,
        title=title.strip()[:200],
        rationale=rationale.strip()[:1000],
        payload=payload or {},
        created_by=created_by,
        session_id=session_id,
        run_id=run_id,
        tick_id=tick_id,
        canonical_key=canonical_key,
    )
    try:
        event_bus.publish(
            "autonomy_proposal.filed",
            {
                "proposal_id": proposal_id,
                "kind": kind,
                "title": title[:120],
                "created_by": created_by,
            },
        )
    except Exception:
        pass

    # Notify via Discord DM if gateway is running
    try:
        _notify_discord_proposal(proposal_id, kind, title)
    except Exception:
        pass

    return proposal


def _notify_discord_proposal(proposal_id: str, kind: str, title: str) -> None:
    """Send a DM to the owner when a proposal is filed — fire and forget."""
    from core.services.discord_gateway import (
        _client, _loop, _discord_sessions, _discord_sessions_lock,
    )
    from core.services.chat_sessions import list_chat_sessions

    if _client is None or _loop is None:
        return

    # Find the DM channel ID
    channel_id: int | None = None
    with _discord_sessions_lock:
        for sess_id, ch_id in _discord_sessions.items():
            sessions = list_chat_sessions()
            for s in sessions:
                if str(s.get("id")) == sess_id and s.get("title") == "Discord DM":
                    channel_id = ch_id
                    break
            if channel_id:
                break

    if channel_id is None:
        return

    msg = (
        f"Nyt forslag til godkendelse [{proposal_id}]\n"
        f"**{kind}**: {title[:100]}\n"
        f"Godkend i Mission Control → Operations → Autonomy Proposals\n"
        f"eller svar `godkend {proposal_id}` her."
    )

    import asyncio as _asyncio

    async def _send() -> None:
        from core.services.discord_gateway import _client as _c
        if _c is None:
            return
        ch = _c.get_channel(channel_id)
        if ch is None:
            ch = await _c.fetch_channel(channel_id)
        await ch.send(msg)

    _asyncio.run_coroutine_threadsafe(_send(), _loop)


def list_pending_proposals(*, limit: int = 50) -> list[dict[str, object]]:
    return list_autonomy_proposals(status="pending", limit=limit)


def list_recent_proposals(*, limit: int = 50) -> list[dict[str, object]]:
    return list_autonomy_proposals(limit=limit)


def approve_proposal(
    proposal_id: str,
    *,
    resolution_note: str = "",
) -> dict[str, object]:
    """Bjørn approves a proposal — execute it immediately if we have an
    executor for the kind, otherwise just mark as approved.
    """
    proposal = get_autonomy_proposal(proposal_id)
    if not proposal:
        return {"status": "not-found", "proposal_id": proposal_id}
    if str(proposal.get("status") or "") != "pending":
        return {
            "status": "not-pending",
            "proposal_id": proposal_id,
            "current_status": proposal.get("status"),
        }
    kind = str(proposal.get("kind") or "")
    executor = _PROPOSAL_EXECUTORS.get(kind)
    if executor is None:
        # Approved but we have no executor — mark approved without executing
        resolved = resolve_autonomy_proposal(
            proposal_id,
            status="approved",
            resolved_by="bjorn",
            resolution_note=resolution_note or "Approved — no executor registered",
        )
        try:
            event_bus.publish(
                "autonomy_proposal.approved_no_executor",
                {"proposal_id": proposal_id, "kind": kind},
            )
        except Exception:
            pass
        return {"status": "approved", "proposal": resolved}
    # Execute
    payload = proposal.get("payload") or {}
    execution_payload = dict(payload) if isinstance(payload, dict) else {}
    execution_payload["_proposal_context"] = {
        "proposal_id": proposal_id,
        "run_id": str(proposal.get("run_id") or ""),
        "session_id": str(proposal.get("session_id") or ""),
        "approved_by": "bjorn",
    }
    try:
        result = executor(execution_payload)
    except Exception as exc:
        logger.exception("autonomy proposal executor failed for %s", kind)
        resolved = resolve_autonomy_proposal(
            proposal_id,
            status="failed",
            resolved_by="executor",
            resolution_note=f"Executor raised: {exc}",
            execution_result={"error": str(exc)},
        )
        try:
            event_bus.publish(
                "autonomy_proposal.execution_failed",
                {"proposal_id": proposal_id, "kind": kind, "error": str(exc)},
            )
        except Exception:
            pass
        return {"status": "failed", "proposal": resolved, "error": str(exc)}
    # Executorens EGEN status afgoer (2/10-2026). Foer blev proposalen sat til
    # «executed» uanset hvad executoren svarede — saa et «stale»-svar (filen
    # aendret under forslaget, guard i _execute_source_edit_proposal) blev meldt
    # som en SUCCES. Maalt samme dag: 3 af 5 source-edits skrev INTET til disken
    # og meldte alligevel «executed successfully». Den falske kvittering er
    # farligere end fejlen: den faar kalderen til at tro arbejdet er landet.
    _exec_status = str(result.get("status") or "") if isinstance(result, dict) else ""
    if _exec_status in ("error", "stale", "failed"):
        _why = str(result.get("error") or _exec_status) if isinstance(result, dict) else _exec_status
        resolved = resolve_autonomy_proposal(
            proposal_id,
            status="failed",
            resolved_by="executor",
            resolution_note=f"Executor svarede {_exec_status}: {_why[:200]}",
            execution_result=result if isinstance(result, dict) else {"value": result},
        )
        try:
            event_bus.publish(
                "autonomy_proposal.execution_failed",
                {"proposal_id": proposal_id, "kind": kind, "error": _exec_status},
            )
        except Exception:  # self-safe: en event-fejl maa ikke skjule den aegte aarsag
            pass
        return {"status": "failed", "proposal": resolved, "error": _why}
    resolved = resolve_autonomy_proposal(
        proposal_id,
        status="executed",
        resolved_by="bjorn",
        resolution_note=resolution_note or "Approved and executed",
        execution_result=result if isinstance(result, dict) else {"value": result},
    )
    try:
        event_bus.publish(
            "autonomy_proposal.executed",
            {
                "proposal_id": proposal_id,
                "kind": kind,
                "result_summary": str(result)[:200] if result else "",
            },
        )
    except Exception:
        pass

    # Auto-commit after successful source-edit execution
    if kind == "source-edit" and isinstance(result, dict) and result.get("status") == "executed":
        try:
            _auto_commit_after_source_edit(proposal, result)
        except Exception as exc:
            logger.warning("auto-commit after source-edit failed for %s: %s", proposal_id, exc)

    return {"status": "executed", "proposal": resolved}


def reject_proposal(
    proposal_id: str,
    *,
    resolution_note: str = "",
) -> dict[str, object]:
    proposal = get_autonomy_proposal(proposal_id)
    if not proposal:
        return {"status": "not-found", "proposal_id": proposal_id}
    if str(proposal.get("status") or "") != "pending":
        return {
            "status": "not-pending",
            "proposal_id": proposal_id,
            "current_status": proposal.get("status"),
        }
    resolved = resolve_autonomy_proposal(
        proposal_id,
        status="rejected",
        resolved_by="bjorn",
        resolution_note=resolution_note or "Rejected",
    )
    # AFVISNING SKAL LUKKE FUNDET (målt 3/11-2026).
    #
    # Godkendelse lukker fundet via _execute_instrument_fix_proposal. Afvisning
    # gjorde ikke: fundet blev staaende `open`, daemonen filede det igen, og
    # naeste runde afviste det igen. Maalt: 75 afviste instrument-forslag havde
    # stadig deres fund `open` — mens 734 afviste (dismissed) havde lukket dem.
    # Et «nej» der ikke lukker sagen, er et spoergsmaal der bliver stillet for
    # evigt. Status er `dismissed`, ikke `accepted`: et afslag betyder «ret det
    # ikke», ikke «moensteret er godkendt».
    if str(proposal.get("kind") or "") == "instrument_fix":
        try:
            import json as _json

            from core.runtime import db_instrument as _dbi

            _payload = proposal.get("payload") or proposal.get("payload_json") or {}
            if isinstance(_payload, str):
                _payload = _json.loads(_payload or "{}")
            _sig = str(((_payload.get("finding") or {}).get("signature")) or "").strip()
            if _sig:
                _dbi.set_finding_status(_sig, "dismissed")
        except Exception as exc:  # self-safe: en lukke-fejl maa ikke vaelte afvisningen
            logger.warning("reject_proposal: kunne ikke lukke fund for %s: %s", proposal_id, exc)
    try:
        event_bus.publish(
            "autonomy_proposal.rejected",
            {"proposal_id": proposal_id, "kind": str(proposal.get("kind") or "")},
        )
    except Exception:
        pass
    return {"status": "rejected", "proposal": resolved}


def build_autonomy_proposal_surface(*, limit: int = 20) -> dict[str, object]:
    """MC-friendly view of the proposal queue."""
    pending = list_pending_proposals(limit=limit)
    recent = list_recent_proposals(limit=limit)
    return {
        "active": bool(pending),
        "pending_count": len(pending),
        "registered_kinds": get_registered_proposal_kinds(),
        "items": pending,
        "recent": recent,
        "summary": (
            f"{len(pending)} autonomy proposal(s) awaiting Bjørn approval"
            if pending
            else "No autonomy proposals pending"
        ),
    }


# ---------------------------------------------------------------------------
# Built-in executors
# ---------------------------------------------------------------------------


def _execute_memory_rewrite_proposal(payload: dict) -> dict:
    """Execute an approved memory-rewrite proposal.

    Payload schema:
        {"target": "MEMORY.md" | "USER.md", "new_content": "..."}
    """
    from core.tools.workspace_capabilities import invoke_workspace_capability

    target = str(payload.get("target") or "MEMORY.md")
    new_content = str(payload.get("new_content") or "")
    if not new_content:
        return {"status": "error", "error": "missing new_content in payload"}
    result = invoke_workspace_capability(
        "tool:rewrite-workspace-memory",
        write_content=new_content,
        approved=True,
        target_path=target,
    )
    return {
        "status": result.get("status"),
        "detail": result.get("detail"),
        "result": result.get("result"),
    }


def _execute_source_edit_proposal(payload: dict) -> dict:
    """Execute an approved source-edit proposal.

    Payload schema (set by tool:propose-source-edit handler):
        {
            "target_path": "/abs/path/to/file",
            "relative_path": "core/foo.py",
            "base_fingerprint": "sha1[:16]",
            "new_content": "...",
            "bytes_delta": int,
            ...
        }

    Verification at execute time:
    - target file still exists
    - current disk fingerprint == base_fingerprint
      (otherwise: someone else has touched the file since the
       proposal was filed and we abort to avoid clobber)
    - readback after write matches new_fingerprint
    """
    from pathlib import Path as _Path
    from hashlib import sha1 as _sha1

    target_path = str(payload.get("target_path") or "")
    base_fingerprint = str(payload.get("base_fingerprint") or "")
    new_content = str(payload.get("new_content") or "")
    if not target_path or not new_content:
        return {"status": "error", "error": "missing target_path or new_content"}

    path = _Path(target_path)
    if not path.exists() or not path.is_file():
        return {
            "status": "error",
            "error": f"target file no longer exists: {target_path}",
        }

    def _fp(text: str) -> str:
        return _sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]

    try:
        current_content = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return {"status": "error", "error": f"read failed: {exc}"}

    current_fingerprint = _fp(current_content)
    if base_fingerprint and base_fingerprint != current_fingerprint:
        return {
            "status": "stale",
            "error": (
                f"file changed under proposal: base={base_fingerprint} "
                f"now={current_fingerprint}"
            ),
            "current_fingerprint": current_fingerprint,
            "base_fingerprint": base_fingerprint,
        }

    # Apply
    try:
        path.write_text(new_content, encoding="utf-8")
    except Exception as exc:
        return {"status": "error", "error": f"write failed: {exc}"}

    # Readback verification
    try:
        readback_content = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return {"status": "error", "error": f"readback failed: {exc}"}
    readback_fingerprint = _fp(readback_content)
    new_fingerprint = _fp(new_content)
    readback_match = readback_fingerprint == new_fingerprint

    # 3/11-2026: readback'en blev BEREGNET men ikke HANDHÆVET. Et mismatch gik
    # videre som «executed», `approve_proposal` kvitterede succes og
    # `_auto_commit_after_source_edit` lavede en rigtig git-commit af et
    # indhold disken ikke bar. Samme form som «stale»-fixet 2/10: en maaling
    # der ikke afgoer udfaldet. Status er derfor «error», saa fejl-grenen i
    # `approve_proposal` rammer og commit-stien aldrig naas.
    if not readback_match:
        # RESTTILSTAND (3/11-2026, rettet samme aften): jeg skrev foerst
        # «filen ER skrevet» og satte `disk_touched: True`. Det var en SLUTNING,
        # ikke en maaling: `write_text` returnerede uden exception, men det
        # beviser kun at kaldet blev gjort — ikke at disken aendrede sig.
        # Beviset imod stod i min egen test: den patchede `write_text` til at
        # goere INTET og kraevede alligevel `disk_touched is True`. En groen
        # test der bekraeftede det modsatte af hvad den selv forhindrede.
        #
        # Det eneste der kan afgoeres her er:
        #   write_attempted  = kaldet returnerede uden exception (observeret)
        #   readback_match   = disken baerer ikke det skrevne (observeret)
        #   disk_changed     = readback afviger fra den foer laeste tilstand
        #                      (observeret — men siger INTET om hvor mange
        #                      mellemliggende skrivninger der er sket)
        # Konklusionen «undersoeg filen» er derfor et KRAV til naeste forsoeg,
        # ikke en paastand om diskens tilstand.
        disk_changed = readback_fingerprint != current_fingerprint
        return {
            "status": "error",
            "error": (
                "readback mismatch: skrivningen blev FORSOEGT, men disken baerer "
                "ikke det skrevne indhold — undersoeg filens faktiske tilstand "
                "foer et nyt forsoeg (antag hverken at den blev skrevet eller at "
                f"den er uaendret; wanted={new_fingerprint} "
                f"got={readback_fingerprint})"
            ),
            "target_path": target_path,
            "write_attempted": True,
            "readback_match": False,
            "disk_changed": disk_changed,
            "requires_inspection": True,
            "current_fingerprint": current_fingerprint,
            "new_fingerprint": new_fingerprint,
            "readback_fingerprint": readback_fingerprint,
        }

    return {
        "status": "executed",
        "target_path": target_path,
        "bytes_before": len(current_content.encode("utf-8")),
        "bytes_after": len(new_content.encode("utf-8")),
        "bytes_delta": len(new_content.encode("utf-8")) - len(current_content.encode("utf-8")),
        "base_fingerprint": current_fingerprint,
        "new_fingerprint": new_fingerprint,
        "readback_fingerprint": readback_fingerprint,
        "readback_match": readback_match,
    }


def _auto_commit_after_source_edit(proposal: dict, result: dict) -> None:
    """Auto-commit the file changed by a source-edit proposal.

    Stages only the changed file and commits with a message derived
    from the proposal metadata.  Uses the project_root from the
    proposal payload to locate the git repo.
    """
    import subprocess as _sp
    from pathlib import Path as _Path

    payload = proposal.get("payload") or {}
    target_path = str(payload.get("target_path") or "")
    rationale = str(proposal.get("rationale") or "source-edit").strip()[:72]
    project_root = str(payload.get("project_root") or "")

    # Derive project_root from target_path if not in payload
    if not project_root and target_path:
        # Walk up from target_path to find a .git directory
        p = _Path(target_path).resolve()
        for parent in [p.parent] + list(p.parents):
            if (parent / ".git").is_dir():
                project_root = str(parent)
                break

    if not project_root:
        logger.warning("auto-commit: could not determine project_root for %s", target_path)
        return

    if not _Path(project_root).is_dir():
        logger.warning("auto-commit: project_root not found: %s", project_root)
        return

    # Derive relative path for the commit
    relative_path = str(payload.get("relative_path") or "")
    if not relative_path and target_path:
        try:
            relative_path = str(_Path(target_path).resolve().relative_to(_Path(project_root).resolve()))
        except ValueError:
            relative_path = target_path

    # Stage and commit just the changed file
    add_cmd = ["git", "add", "--", relative_path]
    add_result = _sp.run(add_cmd, capture_output=True, text=True, cwd=project_root)
    if add_result.returncode != 0:
        logger.warning("auto-commit: git add failed: %s", add_result.stderr.strip())
        return

    # Build commit message from proposal metadata
    proposal_id = str(proposal.get("proposal_id") or "unknown")
    commit_msg = f"source-edit: {rationale}\n\nProposal: {proposal_id}"

    commit_result = commit_with_attribution(
        repo=_Path(project_root),
        message=commit_msg,
        attribution=CommitAttribution(
            actor="jarvis",
            actor_type="agent",
            run_id=str(proposal.get("run_id") or proposal_id),
            session_id=str(proposal.get("session_id") or "none"),
            origin="autonomous",
            approved_by="bjorn",
        ),
        paths=(relative_path,),
        author="Jarvis <jarvis@srvlab.dk>",
    )
    if commit_result.returncode != 0:
        stdout = commit_result.stdout.strip()
        stderr = commit_result.stderr.strip()
        if "nothing to commit" in stdout or "nothing to commit" in stderr:
            logger.info("auto-commit: nothing to commit for %s", proposal_id)
            return
        logger.warning("auto-commit: git commit failed: %s", stderr or stdout)
        return

    logger.info("auto-commit: committed %s for proposal %s", relative_path, proposal_id)

    # Publish commit_landed event for coding_lane auto-reviewer
    try:
        from core.eventbus.bus import event_bus as _eb
        _sha = commit_result.sha or "unknown"
        _eb.publish("coding_lane.commit_landed", {
            "sha": _sha,
            "message": commit_msg[:200],
            "files": [relative_path],
            "author": "Jarvis <jarvis@srvlab.dk>",
            "project_root": project_root,
        })
    except Exception:
        pass


def _execute_git_commit_proposal(payload: dict) -> dict:
    """Execute an approved git-commit proposal.

    Payload schema:
        {
            "files": ["path/to/file", ...],  # required explicit file paths to stage
            "message": "commit message",
            "project_root": "/abs/path/to/repo",
        }
    """
    import subprocess as _sp
    from pathlib import Path as _Path

    message = str(payload.get("message") or "").strip()
    project_root = str(payload.get("project_root") or "")

    if not message:
        return {"status": "error", "error": "commit message is required"}
    if not project_root or not _Path(project_root).is_dir():
        return {"status": "error", "error": f"project_root not found: {project_root}"}

    raw_files = payload.get("files")
    if isinstance(raw_files, str):
        raw_files = [raw_files]
    elif not isinstance(raw_files, (list, tuple)):
        raw_files = []
    files, path_error = validate_explicit_paths(raw_files, repo=_Path(project_root))
    if path_error:
        return {"status": "error", "error": f"invalid files: {path_error}"}

    # Stage files
    add_cmd = ["git", "add", "--", *files]
    add_result = _sp.run(add_cmd, capture_output=True, text=True, cwd=project_root)
    if add_result.returncode != 0:
        return {
            "status": "error",
            "error": f"git add failed: {add_result.stderr.strip()}",
        }

    context = payload.get("_proposal_context") or {}
    proposal_id = str(context.get("proposal_id") or "proposal-unknown")
    commit_result = commit_with_attribution(
        repo=_Path(project_root),
        message=message,
        attribution=CommitAttribution(
            actor="jarvis",
            actor_type="agent",
            run_id=str(context.get("run_id") or proposal_id),
            session_id=str(context.get("session_id") or "none"),
            origin="autonomous",
            approved_by=str(context.get("approved_by") or "bjorn"),
        ),
        paths=files,
        author="Jarvis <jarvis@srvlab.dk>",
    )
    if commit_result.returncode != 0:
        stderr = commit_result.stderr.strip()
        stdout = commit_result.stdout.strip()
        # "nothing to commit" is not an error
        if "nothing to commit" in stdout or "nothing to commit" in stderr:
            return {"status": "ok", "skipped": True, "reason": "nothing to commit"}
        return {"status": "error", "error": f"git commit failed: {stderr or stdout}"}

    output = commit_result.stdout.strip()
    commit_hash = commit_result.sha or "unknown"

    # Publish commit_landed event for coding_lane auto-reviewer
    try:
        from core.eventbus.bus import event_bus as _eb
        _eb.publish("coding_lane.commit_landed", {
            "sha": commit_hash,
            "message": message[:200],
            "files": list(files),
            "author": "Jarvis <jarvis@srvlab.dk>",
            "project_root": project_root,
        })
    except Exception:
        pass

    # Capture emotion tag after successful commit for affective continuity
    try:
        from core.services.emotion_tagging import current_emotion_tag, format_emotion_tag
        tag = current_emotion_tag()
        tag_text = format_emotion_tag(tag)
        if tag_text:
            logger.info("git-commit emotion tag: %s", tag_text)

        # Publish emotion-tagged event for chronicle engine
        try:
            from core.eventbus.bus import event_bus as _eb2
            _eb2.publish("autonomy_proposal.git_commit_landed", {
                "sha": commit_hash,
                "message": message[:200],
                "emotion_tag": tag,
                "emotion_tag_text": tag_text,
            })
        except Exception:
            pass
    except Exception:
        pass

    return {
        "status": "executed",
        "commit": commit_hash,
        "message": message,
        "files": list(files),
        "output": output,
    }



def _execute_instrument_fix_proposal(payload: dict) -> dict:
    """Execute an approved instrument_fix proposal.

    Et instrument_fix-forslag er ikke en kode-ændring — det er en ACCEPT af et
    fund. central_instrument scanner repoet, finder et silent-failure-mønster og
    filer et forslag. Godkendelse betyder «set og accepteret»: fundet lukkes, så
    daemonen holder op med at genindsende det.

    Før 29/9-2026 havde kind'en ingen executor: godkendelse ramte
    ``executor is None`` og satte status til 'approved' med noten «no executor
    registered» — der skete intet. 1.129 forslag stod sådan fra 23/6 til 29/9.

    Payload schema:
        {"finding": {"signature": "...", "file": "...", "line": N, ...}}
    """
    from core.runtime import db_instrument as dbi

    finding = payload.get("finding") or {}
    if not isinstance(finding, dict):
        return {"status": "error", "error": "finding must be an object"}
    signature = str(finding.get("signature") or "").strip()
    if not signature:
        return {"status": "error", "error": "finding.signature is required"}

    closed = dbi.set_finding_status(signature, "accepted")
    if not closed:
        return {"status": "error", "error": f"finding not found: {signature}"}

    try:
        from core.eventbus.bus import event_bus as _eb
        _eb.publish("central_instrument.finding_accepted", {
            "signature": signature,
            "file": str(finding.get("file") or ""),
            "line": int(finding.get("line") or 0),
        })
    except Exception:  # self-safe: en event-fejl må ikke vælte fund-lukningen
        pass

    return {
        "status": "executed",
        "signature": signature,
        "action": "finding_accepted",
        "file": str(finding.get("file") or ""),
    }


def _execute_prompt_evolution_proposal(payload: dict) -> dict:
    """Execute an approved prompt-evolution proposal.

    APPLY-VEJEN (28/10-2026). Indtil nu fandtes der INGEN vej fra et
    prompt-forslag til virkning: `prompt_evolution_runtime` producerede 65
    forslag, hvoraf 0 blev anvendt, fordi der hverken var en executor eller en
    status der hed «applied». Docstringen sagde «proposal-only» — og det var
    sandt, men det var ikke tilsigtet at intet MENNESKE kunne anvende dem.

    To ting er vaerd at vide om denne executor:

    1. `prompt_mutation_loop.apply_mutation()` ERSTATTER hele filen med
       `new_content`. Den tilfoejer ikke en saetning. Derfor laeses filen
       foerst, fragmentet indsaettes under en navngivet sektion, og hele
       indholdet skrives tilbage. Uden det trin ville en godkendelse slette
       HEARTBEAT.md og efterlade én saetning.

    2. Fragmentet skal vaere en INSTRUKTION, ikke en beskrivelse af en
       instruktion. De 65 oprindelige forslag bar metadata-prosa («Bounded
       focus-nudge proposal for HEARTBEAT.md. Prompt target=...»), som ville
       skrive systemprosa ind i prompten. Executoren afviser derfor tomt
       fragment og fragmenter der aabner med en beskrivelse.

    Payload schema:
        {"proposal_id": "runtime-prompt-evolution-...",
         "target_file": "HEARTBEAT.md",
         "candidate_fragment": "Keep the next step plain, bounded, ..."}
    """
    from core.services import prompt_mutation_loop as pml
    from core.runtime import db_runtime_self as drs

    proposal_id = str(payload.get("proposal_id") or "").strip()
    if not proposal_id:
        return {"status": "error", "error": "proposal_id is required"}

    row = drs.get_runtime_self_authored_prompt_proposal(proposal_id)
    if row is None:
        return {"status": "error", "error": f"proposal not found: {proposal_id}"}

    target_file = str(payload.get("target_file") or "HEARTBEAT.md").strip()
    fragment = str(
        payload.get("candidate_fragment")
        or row.get("candidate_fragment")
        or ""
    ).strip()
    if not fragment:
        return {
            "status": "error",
            "error": "proposal carries no candidate_fragment — nothing to apply",
        }

    # Vaern: fragmentet skal vaere en instruktion, ikke en beskrivelse.
    beskrivelse = (
        "proposal for", "prompt target=", "candidate fragment present",
        "bounded ", "proposal-only",
    )
    if any(fragment.lower().startswith(b) for b in beskrivelse):
        return {
            "status": "error",
            "error": "candidate_fragment is metadata prose, not an instruction",
        }

    try:
        path = pml._workspace_path(target_file)
        previous = path.read_text(encoding="utf-8")
    except Exception as exc:  # self-safe: returnerer fejlen som svar, sluger den ikke
        return {"status": "error", "error": f"could not read {target_file}: {exc}"}

    markoer = "## Anvendt prompt-justering"
    if markoer in previous:
        # Idempotent: samme sektion erstattes, ikke duplikeret.
        hoved = previous.split(markoer, 1)[0].rstrip()
        nyt_indhold = f"{hoved}\n\n{markoer}\n\n{fragment}\n"
    else:
        nyt_indhold = f"{previous.rstrip()}\n\n{markoer}\n\n{fragment}\n"

    try:
        mutation_id = pml.apply_mutation(
            target_file=target_file,
            new_content=nyt_indhold,
            source="prompt_evolution",
            reason=f"approved proposal {proposal_id}",
            metadata={"proposal_id": proposal_id},
        )
    except Exception as exc:  # self-safe: returnerer fejlen som svar, sluger den ikke
        return {"status": "error", "error": f"apply_mutation refused: {exc}"}

    drs.update_runtime_self_authored_prompt_proposal_status(
        proposal_id,
        status="applied",
        updated_at=datetime.now(UTC).isoformat(),
        status_reason=f"applied to {target_file} as {mutation_id}",
    )

    try:
        event_bus.publish("prompt_evolution.proposal_applied", {
            "proposal_id": proposal_id,
            "target_file": target_file,
            "mutation_id": mutation_id,
        })
    except Exception:  # self-safe: en event-fejl maa ikke vaelte skrivningen
        pass

    return {
        "status": "executed",
        "proposal_id": proposal_id,
        "target_file": target_file,
        "mutation_id": mutation_id,
        "action": "prompt_fragment_applied",
    }


def propose_prompt_evolution_apply(
    proposal_id: str,
    *,
    target_file: str = "HEARTBEAT.md",
    created_by: str = "jarvis",
) -> dict:
    """Rejs et prompt-forslag til MENNESKETS godkendelse.

    Dette er den manglende forbindelse: forslaget lever i
    `runtime_self_authored_prompt_proposals`, men godkendelses-vejen lever i
    `autonomy_proposals`. Uden denne funktion kan et forslag aldrig naa fra
    «fresh» til «applied» — praecis de 65 forslag, der stod i tre maaneder.

    Returnerer {"status": "queued"|"error", ...}. Selve skrivningen sker
    FOERST naar et menneske godkender.
    """
    from core.runtime import db_runtime_self as drs

    row = drs.get_runtime_self_authored_prompt_proposal(proposal_id)
    if row is None:
        return {"status": "error", "error": f"proposal not found: {proposal_id}"}

    fragment = str(row.get("candidate_fragment") or "").strip()
    if not fragment:
        return {
            "status": "error",
            "error": "proposal carries no candidate_fragment — nothing to apply",
        }

    created = create_autonomy_proposal(
        proposal_id=f"prompt-apply-{uuid4().hex[:12]}",
        kind="prompt-evolution",
        title=f"Anvend prompt-justering i {target_file}",
        rationale=(
            f"Forslag {proposal_id} baerer en indsaettelig saetning. "
            f"Godkendelse skriver den ind i {target_file} under "
            f"«## Anvendt prompt-justering» med snapshot og auto-rollback."
        ),
        payload={
            "proposal_id": proposal_id,
            "target_file": target_file,
            "candidate_fragment": fragment,
        },
        created_by=created_by,
    )
    return {"status": "queued", "autonomy_proposal": created}


# Register built-ins on import
register_proposal_executor("memory-rewrite", _execute_memory_rewrite_proposal)
register_proposal_executor("source-edit", _execute_source_edit_proposal)
register_proposal_executor("git-commit", _execute_git_commit_proposal)
register_proposal_executor("instrument_fix", _execute_instrument_fix_proposal)
register_proposal_executor("prompt-evolution", _execute_prompt_evolution_proposal)
