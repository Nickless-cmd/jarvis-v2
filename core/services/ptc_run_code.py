"""PT-001/PT-003: ``run_code({code, description})``-overfladen.

Kun det programmet eksplicit giver til ``inspect(value)`` når modellen.
``console.log`` går IKKE i modelkonteksten ved succes — kun dets størrelse.
Fejler programmet, følger et afgrænset udsnit af stderr med, så fejlen ikke
skjules. Projektionen er ren, deterministisk afskæring; ingen inferens.

Det fulde resultat kan hentes igen, når serveren giver en referencekontrakt og
en ``AccessContext`` med (modellen kan aldrig selv udfylde dem).

Der er endnu ingen værktøjsbindinger i programmet (SDK og gateway bygges
separat), og overfladen er ikke registreret som værktøj.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Mapping

from core.services import ptc_runtime
from core.services.reference_contract import MODEL_INLINE_CHARS, AccessContext, ReferenceContract

logger = logging.getLogger(__name__)

MAX_DESCRIPTION_CHARS = 500
#: Samlet budget for inspicerede værdier (JSON-tegn).
MAX_INSPECT_CHARS = MODEL_INLINE_CHARS
MAX_ERROR_CHARS = 2_000
#: Samme levetid som de øvrige værktøjsresultater.
REFERENCE_TTL_S = 7 * 24 * 3600


def _invalid(reason: str) -> dict[str, Any]:
    return {"status": "denied", "error": reason}


def _validate(arguments: Any) -> str | None:
    if not isinstance(arguments, Mapping):
        return "argumenter skal være et objekt"
    if set(arguments) != {"code", "description"}:
        return "præcis felterne 'code' og 'description' kræves"
    for key in ("code", "description"):
        if not isinstance(arguments[key], str) or not arguments[key].strip():
            return f"'{key}' skal være ikke-tom tekst"
    if len(arguments["description"]) > MAX_DESCRIPTION_CHARS:
        return f"'description' over {MAX_DESCRIPTION_CHARS} tegn"
    return None


def _project(values: tuple) -> tuple[list[Any], int]:
    """(viste værdier i rækkefølge, antal der ikke er vist helt)."""
    shown: list[Any] = []
    used = 0
    for index, value in enumerate(values):
        text = json.dumps(value, ensure_ascii=False)
        if used + len(text) > MAX_INSPECT_CHARS:
            room = MAX_INSPECT_CHARS - used
            if room:
                shown.append({"truncated": True, "index": index, "chars": len(text),
                              "head": text[:room]})
            return shown, len(values) - index
        shown.append(value)
        used += len(text)
    return shown, 0


def _store(execution: ptc_runtime.Execution, references: ReferenceContract,
           caller: AccessContext) -> str | None:
    result = execution.result
    try:
        ref = references.put(
            payload={"inspected": list(execution.inspected),
                     "stdout": result["stdout"], "stderr": result["stderr"]},
            kind="program-result",
            media_type="application/json",
            owner_user_id=caller.user_id,
            workspace_id=caller.workspace_id,
            provenance={"tool": "run_code", "run_id": caller.run_id,
                        "agent_id": caller.agent_id},
            ttl_seconds=REFERENCE_TTL_S,
        )
        return references.render_model_token(ref)
    except Exception:  # lagerfejl må ikke skjule, at programmet HAR kørt
        logger.warning("run_code: kunne ikke gemme det fulde resultat", exc_info=True)
        return None


def run_code(
    arguments: Mapping[str, Any],
    *,
    references: ReferenceContract | None = None,
    caller: AccessContext | None = None,
    limits: ptc_runtime.Limits | None = None,
) -> dict[str, Any]:
    """Validér, kør indhegnet og returnér modellens kompakte projektion."""
    reason = _validate(arguments)
    if reason:
        return _invalid(reason)

    execution = ptc_runtime.execute(arguments["code"], limits=limits)
    result = execution.result
    shown, omitted = _project(execution.inspected)
    view: dict[str, Any] = {
        "status": result["status"],
        "exit_code": result["exit_code"],
        "duration_ms": result["duration_ms"],
        "inspected": shown,
        "inspected_count": len(execution.inspected),
        "inspected_omitted": omitted,
        "stdout_bytes": execution.stdout_bytes,
        "truncated": bool(result["truncated"] or execution.inspect_incomplete or omitted),
    }
    if result["status"] != "ok":
        stderr = result["stderr"]
        view["error"] = stderr[-MAX_ERROR_CHARS:]
        view["truncated"] = view["truncated"] or len(stderr) > MAX_ERROR_CHARS

    hidden = view["truncated"] or bool(result["stdout"])
    if hidden:
        # En reference må aldrig pege på klippede data og ligne hele resultatet.
        token = None
        capture_complete = not (result["truncated"] or execution.inspect_incomplete)
        if capture_complete and references is not None and caller is not None:
            token = _store(execution, references, caller)
        view["full_result"] = token or "ikke tilgængeligt"
    return view
