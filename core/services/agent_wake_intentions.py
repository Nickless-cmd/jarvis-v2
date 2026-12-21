"""Varig fortsaettelsesintention for en parent der venter paa agenter (B2, §6).

Ventekontrakten er en BETINGELSE paa den eksisterende synlige dispatch-sti, ikke
en ny dispatcher: opfyldes den, skrives en `recovering`-post i `in_flight_runs`
for den oprindelige session, og KUN API-processens
`visible_run_recovery_dispatcher` omsaetter den til et run via
`claim_due_recovery` (generation + lease + single-flight). Her skrives posten og
her aflyses den; her startes intet.

Posten er markeret `wake_kind`, saa den ikke vises som en afbrudt opgave
(`recovery_snapshot`) og ikke faar et «du blev afbrudt»-varsel.
"""
from __future__ import annotations

import logging
from typing import Any

from core.services import in_flight_runs as ifr

logger = logging.getLogger(__name__)

WAKE_KIND = "agent_wait"

#: Hvor mange agent-vækninger én samtale må starte i træk uden at brugeren har
#: skrevet. Målt 25/11-2026: ni synlige ture på én besked, fordi hver ny
#: ventekontrakt skrev sin egen post med `recovery_attempt: 0` — loftet på 2
#: bandt kun inden for ÉN post. `recovery_limit` er per post; dette er per
#: samtale, og det er den grænse der manglede.
MAKS_VAEKNINGER_PR_SESSION = 3
_FRAME = "[SYSTEM — agentvækning, ikke en besked fra brugeren]\n"


def wake_message(*, condition: str, assignment_ids: list[str]) -> str:
    """Teksten der starter det vaagnede run. Maerket som fra systemet (staaende
    regel: alt der ikke er skrevet fra composeren skal vaere kendeligt)."""
    hvornaar = ("mindst én af" if condition == "first_terminal" else "alle")
    return (
        _FRAME
        + f"Du ventede paa dine agenter; {hvornaar} dem er nu naaet et terminalt udfald: "
        + ", ".join(assignment_ids) + ". Resultaterne ligger i din agent-inbox og "
        "kommer med i dette modeltrin. Kontroller status og evidens, og fortsaet "
        "det arbejde du ventede paa."
    )


def stage_wake(*, task_id: str, session_id: str, owner_user_id: str, message: str,
               parent_run_id: str = "", wake_kind: str = WAKE_KIND,
               max_chain: int = MAKS_VAEKNINGER_PR_SESSION,
               attempt: int | None = None, limit: int | None = None,
               m1_binding: dict[str, Any] | None = None,
               booking_role: str = "",
               source_kind: str = "", source_id: str = "", occurrence_id: str = "",
               authority_ref: str = "", revision: int = 0, lineage: str = "",
               signal_dispatcher: bool = False) -> dict[str, Any]:
    """Stage an immutable wake intention idempotently on exact `task_id`.

    Never merges distinct occurrences/tasks solely by `session_id`. New turns
    register with canonical `wake_gateway` rather than starting directly."""
    def change(records):
        existing = records.get(task_id)
        if existing is not None:
            if (isinstance(m1_binding, dict) and existing.get("m1_binding")
                    and existing.get("m1_binding") != m1_binding):
                return {"task_id": task_id, "merged": False, "created": False,
                        "conflict": True}
            return {"task_id": task_id, "merged": False, "created": False}
        kaede = sum(
            1 for rec in records.values()
            if str(rec.get("session_id") or "") == session_id
            and str(rec.get("kind") or "visible") == "visible"
            and str(rec.get("wake_kind") or "") == wake_kind
            and str(rec.get("status") or "") != "parked"
        )
        if kaede >= max_chain:
            logger.warning(
                "agent-vækning afvist: samtalen har allerede %d vækninger i kæden "
                "(loft %d) — assignment %s lægges i inboxen i stedet",
                kaede, max_chain, task_id)
            return {"task_id": task_id, "merged": False, "created": False,
                    "suppressed": True, "chain": kaede}
        now = ifr._iso()
        records[task_id] = {
            "task_id": task_id, "run_id": task_id, "session_id": session_id,
            "status": "recovering", "kind": "visible", "wake_kind": wake_kind,
            "approval_mode": "", "thinking_mode": "think", "tool_scope": "",
            "surface": "", "force_user_id": owner_user_id, "local_tool_exec": False,
            "excerpt": message[:240], "original_request": message,
            "parent_run_id": parent_run_id,
            "m1_binding": dict(m1_binding) if isinstance(m1_binding, dict) else None,
            "booking_role": str(booking_role or "").strip().lower(),
            "source_kind": str(source_kind or "").strip(),
            "source_id": str(source_id or "").strip(),
            "occurrence_id": str(occurrence_id or task_id).strip(),
            "authority_ref": str(authority_ref or "").strip(),
            "revision": int(revision or 0),
            "lineage": str(lineage or "").strip(),
            "inbox_kilde_id": "", "gateway_status": "", "admitted_run_id": "",
            "started_at": now, "last_progress_at": now, "settled_at": now,
            "interrupted_at": now, "first_interrupted_at": now,
            "exit_reason": "agent-wake", "interruption_reason": "agent-wake",
            "recovery_generation": 0, "recovery_attempt": (kaede + 1) if attempt is None else int(attempt),
            "recovery_limit": max(2, max_chain) if limit is None else int(limit),
            "recovery_owner": "", "recovery_lease_until": "", "next_attempt_at": "",
            "notice_pending": False, "final_synthesis_pending": False,
            "recovery_deferrals": 0,
        }
        return {"task_id": task_id, "merged": False, "created": True,
                "chain": kaede + 1}
    out = ifr._mutate(change)
    if signal_dispatcher:
        try:
            from core.services.visible_run_recovery_dispatcher import signal_recovery_dispatcher
            signal_recovery_dispatcher()
        except Exception:
            logger.debug("kunne ikke vække dispatcheren", exc_info=True)
    return out


def stage_parked_wake(*, task_id: str, owner_user_id: str = "", message: str = "",
                      parent_run_id: str = "", wake_kind: str = WAKE_KIND,
                      source_kind: str = "", source_id: str = "",
                      occurrence_id: str = "", reason: str = "unbound") -> dict[str, Any]:
    """Durably park an unbound/unverified wake without guessing home/mode."""
    def change(records):
        if task_id in records:
            return {"task_id": task_id, "created": False, "parked": True}
        now = ifr._iso()
        records[task_id] = {
            "task_id": task_id, "run_id": task_id, "session_id": "",
            "status": "parked", "kind": "visible", "wake_kind": wake_kind,
            "approval_mode": "", "thinking_mode": "think", "tool_scope": "",
            "surface": "", "force_user_id": str(owner_user_id or "").strip(),
            "local_tool_exec": False,
            "excerpt": str(message or "")[:240], "original_request": str(message or ""),
            "parent_run_id": str(parent_run_id or ""),
            "m1_binding": None, "booking_role": "",
            "source_kind": str(source_kind or "").strip(),
            "source_id": str(source_id or "").strip(),
            "occurrence_id": str(occurrence_id or task_id).strip(),
            "authority_ref": "", "revision": 0, "lineage": "",
            "parked": True, "park_reason": str(reason or "unbound")[:160],
            "inbox_kilde_id": "", "gateway_status": "", "admitted_run_id": "",
            "started_at": now, "last_progress_at": now, "settled_at": now,
            "interrupted_at": now, "first_interrupted_at": now,
            "exit_reason": f"parked:{str(reason or 'unbound')[:120]}",
            "interruption_reason": "agent-wake",
            "recovery_generation": 0, "recovery_attempt": 0, "recovery_limit": 0,
            "recovery_owner": "", "recovery_lease_until": "", "next_attempt_at": "",
            "notice_pending": False, "final_synthesis_pending": False,
            "recovery_deferrals": 0,
        }
        return {"task_id": task_id, "created": True, "parked": True}
    return ifr._mutate(change)


def cancel_pending_wake(task_id: str, *, reason: str) -> bool:
    """Cancel an unaccepted wake (`recovering` or `queued_inbox`). Already
    accepted or running wakes are left untouched."""
    def change(records):
        rec = records.get(task_id)
        if rec is None:
            return False
        if str(rec.get("status") or "") not in {"recovering", "queued_inbox"}:
            return False
        if rec.get("m1_accepted") or rec.get("m1_terminal"):
            return False
        rec["status"] = "cancelled"
        rec["exit_reason"] = str(reason)[:160]
        rec["settled_at"] = ifr._iso()
        rec["recovery_owner"] = ""
        rec["recovery_lease_until"] = ""
        rec["notice_pending"] = False
        rec["next_attempt_at"] = ""
        return True
    return bool(ifr._mutate(change))
