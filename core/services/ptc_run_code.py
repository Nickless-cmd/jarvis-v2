"""PT-001/PT-003: ``run_code({code, description})``-overfladen.

Kun det programmet eksplicit giver til ``inspect(value)`` når modellen.
``console.log`` går IKKE i modelkonteksten ved succes — kun dets størrelse.
Fejler programmet, følger et afgrænset udsnit af stderr med, så fejlen ikke
skjules. Projektionen er ren, deterministisk afskæring; ingen inferens.

Det fulde resultat kan hentes igen, når serveren giver en referencekontrakt og
en ``AccessContext`` med (modellen kan aldrig selv udfylde dem).

Kun bindinger fra den aktuelle dispatch-kontekst kan kaldes i programmet.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Mapping

from core.services import ptc_runtime
from core.services.reference_contract import (
    MODEL_INLINE_CHARS,
    AccessContext,
    ReferenceContract,
    create_reference_contract,
    principal_from_runtime,
)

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
    dispatch_ctx: Any = None,
    er_afbrudt: Any = None,
) -> dict[str, Any]:
    """Validér, kør indhegnet og returnér modellens kompakte projektion.

    Uden ``dispatch_ctx`` er programmet isoleret fra værktøjer (den oprindelige
    overflade). Med den får programmet bindinger fra den AKTUELLE autoriserede
    toolbox, og hvert kald går gennem ``ptc_dispatch`` — scope, mutationsbarriere,
    budget, dispatch-bogføring, gateway og afregning, i den rækkefølge.
    """
    reason = _validate(arguments)
    if reason:
        return _invalid(reason)

    bindings: tuple[str, ...] | None = None
    dispatch = None
    if dispatch_ctx is not None:
        from core.services import ptc_dispatch as _pd

        bindings = _pd.bindings_for(dispatch_ctx)
        dispatch = _pd.build_dispatch(dispatch_ctx, er_afbrudt=er_afbrudt)

    execution = ptc_runtime.execute(
        arguments["code"], limits=limits, bindings=bindings,
        dispatch=dispatch, er_afbrudt=er_afbrudt,
    )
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
        if bindings and "TypeError: tools." in stderr and "is not a function" in stderr:
            view["hint"] = (
                "Unknown PTC binding. Do not retry that name. Check partial results first. "
                "Use an exposed native tool directly or discover it via load_more_tools. "
                "Available PTC names: " + ", ".join(sorted(bindings))[:900]
            )
            if "TypeError: tools.bash is not a function" in stderr:
                view["hint"] = (
                    "For shell, network or SSH use the native bash tool directly when available. "
                    "Do not repeat completed checks. " + view["hint"]
                )
    if execution.bridge is not None:
        view["subcalls"] = execution.bridge.call_count
        view["peak_concurrency"] = execution.bridge.peak_concurrency

    hidden = view["truncated"] or bool(result["stdout"])
    if hidden:
        # En reference må aldrig pege på klippede data og ligne hele resultatet.
        token = None
        capture_complete = not (result["truncated"] or execution.inspect_incomplete)
        if capture_complete and references is not None and caller is not None:
            token = _store(execution, references, caller)
        view["full_result"] = token or "ikke tilgængeligt"
    return view


# ── Værktøjs-overfladen: `run_code({code, description})` ──────────────────
# Handleren bygger konteksten fra RUNTIME, aldrig fra argumenterne: en model
# kan ikke erklære sin egen run-identitet, rolle eller scope. Det er samme
# disciplin som `principal_from_runtime`.

RUN_CODE_DEFINITION: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "run_code",
        "description": (
            "Kør ét lille TypeScript-program i en indhegnet sandkasse og få KUN "
            "de værdier du sender til inspect(). Brug direkte kald til ét opslag. "
            "Saml flere læsninger med Promise.allSettled, eller filtrér store resultater "
            "i programmet. Brug kun navne fra PTC-toolboxen som tools.<navn>(argumenter). "
            "Flere SSH- eller shelltjek hører til i ét program med tools.bash når listet, "
            "ét ad gangen, ellers native bash. "
            "Hvert kald kontrolleres særskilt. Brug kun tools.bash_read, hvis det er listet, til "
            "strukturerede Bash-læsninger af projektfiler med head, tail, lines eller bytes. "
            "Et værktøj i den almindelige liste er ikke automatisk en PTC-binding. "
            "console.log når IKKE tilbage til dig — kun dets størrelse."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "TypeScript-programmet. Kald værktøjer via tools.<navn>(...).",
                },
                "description": {
                    "type": "string",
                    "description": "Kort beskrivelse af hvad programmet gør (til loggen).",
                },
            },
            "required": ["code", "description"],
        },
    },
}


def _exec_run_code(args: dict[str, Any]) -> dict[str, Any]:
    """Handler: byg konteksten fra runtime og kør programmet gennem portene."""
    from pathlib import Path

    from core.runtime import config as _runtime_config
    from core.services import execution_budget as _eb
    from core.services import ptc_dispatch as _pd
    from core.services.run_autonomy_context import current_round_key, current_run_id

    run_id = str(current_run_id() or "").strip()
    if not run_id:
        return {"status": "denied",
                "error": "run_code kræver en kørende kørsel med run-identitet"}

    round_key = str(current_round_key() or "").strip()
    if not round_key:
        # Uden en åben runde kan subkaldet ikke bogføres (fail-closed i
        # `noter_dispatch`). Vi åbner en dedikeret PTC-runde for kørslen og
        # bærer runnets lineage med (fase 1-hul 5c).
        round_key = f"{run_id}:round:ptc"
        try:
            _rt = _eb.run_tilstand(run_id)
            _akw: dict[str, Any] = {"bestilt": 0}
            if _rt.get("parent_run_id"):
                _akw["parent_run_id"] = str(_rt["parent_run_id"])
            if _rt.get("shared_budget_id"):
                _akw["shared_budget_id"] = str(_rt["shared_budget_id"])
            _eb.aabn_runde(run_id, round_key, **_akw)
        except _eb.RundeFindes:  # runden findes allerede — den oenskede tilstand
            pass
        except Exception:
            logger.warning("run_code: kunne ikke åbne PTC-runden %s", round_key, exc_info=True)

    # Det overordnede kald-id er det der gør subkaldets call_id unikt på tværs af
    # programmer i samme run og runde. Det stempler runtime — modellen kan ikke
    # sætte `_runtime_`-nøgler (simple_tool_executor skærer navnerummet væk før
    # stempling). Mangler stemplet, afvises kørslen: et gættet id ville kollidere
    # med et andet programs kald, og budgettet ville afvise det som genbrugt id.
    parent_call_id = str(args.get("_runtime_tool_use_id") or "").strip()
    if not parent_call_id:
        return {"status": "denied",
                "error": "run_code kræver et autoritativt overordnet kald-id"}

    # `principal_from_runtime` kaster IKKE ved manglende identitet — den
    # returnerer en principal med `user_id=None`. Fraværet skal derfor læses af
    # værdien, ikke fanges som en undtagelse: en `except Exception` her gjorde
    # en programmeringsfejl til en legitim autorisationsafvisning (målt: et
    # NameError blev rapporteret som «kunne ikke fastslå identitet»).
    caller = principal_from_runtime("model")
    if not caller.user_id:
        return {"status": "denied", "error": "kunne ikke fastslå kalderens identitet"}

    from core.identity.workspace_context import effective_role
    from core.tools.tool_scoping import current_tool_scope

    # Kun lagerfejl er en legitim grund til at køre uden referencekontrakt.
    # Alt andet er en fejl der skal ses, ikke skjules bag en fallback.
    try:
        references = create_reference_contract(Path(_runtime_config.JARVIS_HOME))
    except OSError:
        logger.warning("run_code: kunne ikke åbne referencekontrakten", exc_info=True)
        references = None

    # Præsentation er ikke en skrivning: den tegner i den aktive samtale og
    # rører ikke ejerens data. Den får derfor sin egen snævre tilladelse —
    # udledt HER, uden for modelkoden: der skal være et menneske i den anden
    # ende af kørslen, og kørslen må ikke være en autonom vækning. En autonom
    # kørsel uden bruger må ikke tegne i en samtale ingen ser.
    from core.services.run_autonomy_context import is_autonomous, user_present

    tillad_praesentation = bool(user_present()) and not is_autonomous()

    # Mandatet kommer fra runtime-stemplet naar det findes (samme vaerdi som
    # visible_tool_exec bruger); ellers run-id som fallback.
    _mandate = str(args.get("_runtime_mandate") or "").strip() or run_id

    ctx = _pd.for_run(
        run_id=run_id,
        round_key=round_key,
        session_id=str(caller.session_id or ""),
        tool_scope=str(current_tool_scope() or ""),
        role=str(effective_role() or ""),
        mandate=_mandate,
        target="server:ptc",
        owner=str(caller.user_id or ""),
        workspace=str(caller.workspace_id or ""),
        allow_presentation=tillad_praesentation,
        parent_call_id=parent_call_id,
    )
    # Runtime stempler `_runtime_`-nøgler ind i argumenterne (fx
    # `_runtime_user_id`). `run_code`s kontrakt er PRÆCIS to felter, så
    # stemplerne skal skrælles af FØR valideringen — ellers afvises hvert
    # eneste kald i drift med «præcis felterne 'code' og 'description' kræves»
    # (målt 8/12-2026: alle PTC-kald i benchmarken blev afvist af den grund).
    rene_args = {"code": args.get("code"), "description": args.get("description")}
    # Stop-knappen skal nå sandkassen: uden prædikatet kører Node videre og kan
    # dispatche nye subkald efter brugeren har trykket Stop (fase 1-hul 4a).
    _er_afbrudt = None
    try:
        from core.services.visible_runs import get_visible_run_controller as _gvc
        _ctl = _gvc(run_id)
        if _ctl is not None:
            _er_afbrudt = _ctl.is_cancelled
    except Exception:
        logger.warning("run_code: kunne ikke læse afbrydelses-flaget", exc_info=True)
    return run_code(
        rene_args, references=references, caller=caller, dispatch_ctx=ctx,
        er_afbrudt=_er_afbrudt,
    )
