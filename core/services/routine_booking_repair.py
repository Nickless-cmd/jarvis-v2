"""Eksplicit autoriseret repair: bind en legacy-rutine til en eksakt session-home.

Rev3 tillader ikke ``execution_mode: background`` for brugerrutiner: en
occurrence skal enten bo i den session der bad om den, eller i en ny dedikeret
session. En rutine der blev oprettet eller migreret før rev3 har hverken en
booking eller en gyldig home — og ``preserve_booking_on_update`` afviser
enhver almindelig redigering med «explicit authorized repair».

Det her ER den vej. Den gætter aldrig en session: origin-sessionen skal være
en rigtig, ikke-arkiveret session ejet af rutinens ejer, og dens domæne skal
matche rutinens ``capability_scope``. Bookingen valideres med den SAMME
funktion som admission-vejen bruger (``_extract_booking``) før den skrives, så
en repair ikke kan efterlade en rutine der ser bundet ud men afvises i drift.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from core.runtime import db_routines
from core.services import inbox_binding as binding
from core.services import routine_booking, routine_inbox_adapter
from core.services.routine_authorization import Action, authorize
from core.services.routine_crypto import open_sealed
from core.services.routine_identity_readonly import (
    resolve_canonical_principal_readonly as resolve_principal,
)
from core.services.routine_types import AccessScope


def _snapshot_for_version(routine_id: str, version: int, owner: str) -> dict[str, Any] | None:
    from core.runtime.db_core import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT definition_snapshot_enc FROM routine_versions WHERE routine_id=? AND version=?",
            (routine_id, version),
        ).fetchone()
    if row is None:
        return None
    return json.loads(open_sealed(owner, bytes(row[0])).decode("utf-8"))


def _admission_verdict(
    record: dict[str, Any], *, routine_id: str, owner: str,
) -> tuple[bool, str]:
    """Kør den samme validator som ``evaluate_authority('routine', …)`` gør.

    Returnerer ``(ok, reason)``. En syntetisk run-række bruges kun til at
    spørge ``_authority_from_records``; intet skrives.
    """
    snapshot = _snapshot_for_version(routine_id, int(record["version"]), owner)
    if snapshot is None:
        return False, "snapshot_missing"
    run = {
        "routine_id": routine_id,
        "owner_user_id": owner,
        "access_scope": str(record.get("access_scope") or ""),
        "routine_version": int(record["version"]),
        "definition_snapshot": snapshot,
        "status": "queued",
        "session_id": "",
    }
    try:
        result = routine_inbox_adapter._authority_from_records(
            record, run, routine_id=routine_id, run_id="run-repair-verify",
        )
    except Exception as exc:  # validator-fejl → afvist, aldrig et gæt
        return False, f"validator_error:{type(exc).__name__}"
    if result is None:
        return False, "not_admitted"
    return True, "admitted"


def repair_routine_home(
    routine_id: str,
    *,
    owner_user_id: str,
    origin_session_id: str,
    wake_allowed: bool = True,
    apply: bool = False,
) -> dict[str, Any]:
    """Bind én legacy-rutine til sin ejers eksakte session.

    ``apply=False`` er en dry-run: alt valideres, intet skrives.
    Idempotent: en rutine der allerede har en gyldig booking returneres urørt.
    """
    owner = str(owner_user_id or "").strip()
    if not owner or binding.canonical_owner(owner) != owner:
        return {"status": "refused", "reason": "invalid_owner", "routine_id": routine_id}
    record = db_routines.get_routine(routine_id, decrypt_for=owner)
    if record is None:
        return {"status": "refused", "reason": "routine_not_found", "routine_id": routine_id}
    if str(record.get("owner_user_id") or "") != owner:
        return {"status": "refused", "reason": "owner_mismatch", "routine_id": routine_id}
    if str(record.get("access_scope") or "") == AccessScope.SYSTEM_OWNER.value:
        return {"status": "refused", "reason": "system_owner_not_repairable", "routine_id": routine_id}
    if str(record.get("status") or "") != "active":
        return {"status": "refused", "reason": "routine_not_active", "routine_id": routine_id}

    existing = routine_inbox_adapter._extract_booking(record, routine_id=routine_id, owner=owner)
    if existing is not None:
        ok, why = _admission_verdict(record, routine_id=routine_id, owner=owner)
        return {
            "status": "already_bound", "reason": why, "routine_id": routine_id,
            "owner": owner, "session_id": existing[0].session_id,
            "domain": existing[0].domain, "admitted": ok,
        }

    principal = resolve_principal(owner)
    if principal.actor_kind != "user" or principal.role not in routine_inbox_adapter._ALLOWED_ROLES:
        return {
            "status": "refused", "reason": f"role_not_admitted:{principal.role}",
            "routine_id": routine_id, "owner": owner,
        }
    if not authorize(principal, Action.RUN, record).allowed:
        return {"status": "refused", "reason": "run_not_authorized", "routine_id": routine_id}

    scope = binding._session_scope(owner, str(origin_session_id or "").strip())
    if scope is None:
        return {"status": "refused", "reason": "invalid_origin_session", "routine_id": routine_id}
    if scope.domain != str(record.get("capability_scope") or ""):
        return {
            "status": "refused", "reason": "domain_mismatch",
            "routine_id": routine_id, "session_domain": scope.domain,
            "capability_scope": record.get("capability_scope"),
        }

    delivery = dict(record.get("delivery_policy") or {})
    classification = dict(delivery.get("classification") or {})
    classification["execution_mode"] = "session"
    delivery["classification"] = classification
    delivery["booking"] = {
        "schema_version": 1,
        "scope": asdict(scope),
        "origin_scope": asdict(scope),
        "home_choice": "CURRENT_SESSION",
        "authority_ref": f"routine-booking:{routine_id}",
        "revision": 1,
        "wake_allowed": bool(wake_allowed),
        "booked_role": principal.role,
        "lineage": f"authenticated-session:{scope.session_id}",
    }
    candidate = {
        **record,
        "delivery_policy": delivery,
        "workspace": {
            "name": scope.workspace,
            "kind": scope.workspace_kind,
            "root": scope.workspace_root,
        },
    }
    if routine_inbox_adapter._extract_booking(candidate, routine_id=routine_id, owner=owner) is None:
        return {"status": "refused", "reason": "booking_not_admitted", "routine_id": routine_id}

    result = {
        "status": "dry_run" if not apply else "repaired",
        "reason": "validated",
        "routine_id": routine_id,
        "owner": owner,
        "session_id": scope.session_id,
        "domain": scope.domain,
        "booked_role": principal.role,
        "wake_allowed": bool(wake_allowed),
        "version_before": int(record["version"]),
        "old_execution_mode": str(
            (dict(record.get("delivery_policy") or {}).get("classification") or {}).get(
                "execution_mode") or ""
        ),
    }
    if not apply:
        return result

    updated = db_routines.update_routine_definition(
        routine_id,
        expected_version=int(record["version"]),
        changes={
            "delivery_policy": delivery,
            "workspace_name": scope.workspace,
            "workspace_kind": scope.workspace_kind,
            "workspace_root": scope.workspace_root,
        },
    )
    ok, why = _admission_verdict(updated, routine_id=routine_id, owner=owner)
    result["version_after"] = int(updated["version"])
    result["admitted"] = ok
    result["admission"] = why
    if not ok:
        result["status"] = "repaired_not_admitted"
    return result
