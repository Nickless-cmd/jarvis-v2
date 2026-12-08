"""PT-005: ejeren af ``dispatch`` — subkald gennem den EKSISTERENDE gateway.

Broen (``ptc_bridge``) ejer kun transporten. Dette modul ejer afgørelsen: hvert
indlejret værktøjskald fra et PTC-program går gennem præcis de samme porte som
et runde-kald, i samme rækkefølge, og afvises på samme grundlag.

Rækkefølgen er ikke kosmetisk — hver port skal passere FØR den næste, fordi den
næste har en sideeffekt:

1. **Scope** — ``is_tool_allowed(role, scope, name)``. Et navn uden for den
   autoriserede toolbox afvises, selv om programmet kender det. Bindingerne
   (``authorized_bindings``) er bygget af SAMME funktion, så det programmet ser,
   og det det må kalde, ikke kan drive fra hinanden.
2. **Mutationsbarrieren** — kun beviseligt ``read_only`` slipper igennem. Alt
   andet, inklusive ``unknown``, behandles som skrivende og afvises, med mindre
   ejeren udtrykkeligt har åbnet for skrivninger for denne kørsel. Det er den
   konservative dom budgettet selv bruger (``er_laesende``).
3. **Budget** — ``reserver`` binder kaldet til en logisk operation og afviser
   ved udtømt loft, uafklaret ukendt udfald eller genbrugt call-id. Subkald
   forbruger af RUNDENS budget; de har ikke deres eget.
4. **Dispatch-bogføring** — ``noter_dispatch`` skal lykkes FØR sideeffekten.
   Fejler den, køres kaldet ikke (fail-closed), for et kald der ikke kan
   bogføres kan ikke afregnes.
5. **Udførelse** — gennem ``execute_tool``, aldrig direkte i en handler.
6. **Afregning** — ``afregn`` med det målte udfald. Et kald hvis udfald ikke kan
   klassificeres bliver ``unknown_outcome``, ikke en stille succes.

Modulet kalder ikke selv værktøjer uden om gatewayen, og det kan ikke udvide sin
egen autorisation: den er læst fra runtime-konteksten ved hvert kald.

## Parallel execution

Portene 1-2 er rene læsninger og kan køre samtidigt. Port 3-6 har sideeffekter
og serialiseres af SQLite selv (hver reservation er en ``BEGIN IMMEDIATE`` mod
samme ledger), så parallelisme her kræver ingen egen lås ud over den der gør
``call_id`` unikt.

``call_id`` bygges af det overordnede ``run_code``-kald plus en tæller. Uden
bindingen til det konkrete kald blev tælleren nulstillet pr. program, og to
programmer i samme run og runde fik kolliderende id'er. Et manglende
overordnet kald-id er derfor en AFVISNING, ikke en fallback: et gæt ville
kollidere med et andet programs kald, og budgettet ville afvise det som
genbrugt id — en legitim afvisning der skjuler en programmeringsfejl.
"""
from __future__ import annotations

import contextvars
import itertools
import logging
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from core.services import execution_budget as _eb
from core.services.ptc_bridge import Call, DispatchResult

logger = logging.getLogger(__name__)

#: Udfald fra gatewayen der betyder «kaldet skete ikke».
_NOT_EXECUTED = frozenset({"denied", "blocked", "approval_needed", "error"})


@dataclass
class DispatchContext:
    """Hvad et subkald arver fra den kørsel det lever i.

    Felterne er bevidst DATA, ikke ContextVars: broen kalder ``dispatch`` fra en
    almindelig funktion — og nu fra en arbejdstråd — så identiteten skal bæres
    eksplicit hele vejen. Den læses fra runtime-konteksten af ``for_run``.
    """

    run_id: str
    round_key: str
    session_id: str = ""
    tool_scope: str = ""
    role: str = ""
    mandate: str = ""
    target: str = ""
    owner: str = ""
    workspace: str = ""
    #: Skrivninger er afvist som standard. Kun en eksplicit ejer-beslutning
    #: åbner dem, og den beslutning skal træffes uden for modelkoden.
    allow_mutations: bool = False
    #: Det konkrete overordnede ``run_code``-kald. Subkaldets call_id bygges
    #: oven på det, så to PTC-programmer i samme run OG runde ikke kan få
    #: samme id. Værdien kommer fra ``_runtime_tool_use_id``, som runtime
    #: stempler; modellen kan ikke sætte den. Tom værdi afvises.
    parent_call_id: str = ""


def authorized_bindings(*, role: str, scope: str) -> tuple[str, ...]:
    """De værktøjsnavne PTC-programmet må se — den AKTUELLE toolbox.

    Ikke hele kataloget: ``allowed_tool_names`` er samme sandhed som
    model-filteret, så SDK'et og bindingerne beskriver hvad der faktisk må
    kaldes i denne kontekst. Det er forskellen mellem et katalog og en toolbox.
    """
    from core.tools.simple_tools import TOOL_DEFINITIONS
    from core.tools.tool_scoping import allowed_tool_names

    alle = {
        str((d.get("function") or {}).get("name") or "")
        for d in TOOL_DEFINITIONS
        if isinstance(d, dict)
    }
    alle.discard("")
    tilladte = allowed_tool_names(role=role, scope=scope, all_names=alle)
    return tuple(sorted(n for n in tilladte if n))


def for_run(
    *,
    run_id: str,
    round_key: str,
    session_id: str = "",
    tool_scope: str = "",
    role: str = "",
    mandate: str = "",
    target: str = "",
    owner: str = "",
    workspace: str = "",
    allow_mutations: bool = False,
    parent_call_id: str = "",
) -> DispatchContext:
    """Byg konteksten fra den kørende kørsel.

    ``parent_call_id`` er påkrævet. Det er ikke en formalitet: uden det kan
    subkaldets call_id ikke gøres unikt, og et gættet id ville blive afvist af
    budgettet som genbrugt — en afvisning der ser legitim ud, men som i
    virkeligheden er en manglende identitet. Derfor kastes her, hvor fejlen
    hører til, i stedet for at blive til et svar til modellen.
    """
    if not str(parent_call_id or "").strip():
        raise ValueError(
            "PTC-dispatch kræver et autoritativt overordnet kald-id "
            "(parent_call_id); uden det kan subkaldets call_id kollidere")
    return DispatchContext(
        run_id=str(run_id or ""),
        round_key=str(round_key or ""),
        session_id=str(session_id or ""),
        tool_scope=str(tool_scope or ""),
        role=str(role or ""),
        mandate=str(mandate or ""),
        target=str(target or ""),
        owner=str(owner or ""),
        workspace=str(workspace or ""),
        allow_mutations=bool(allow_mutations),
        parent_call_id=str(parent_call_id).strip(),
    )


def _resolve_name(call: Call) -> tuple[str, dict[str, Any]]:
    """Pak ``call_loaded_tool`` ud, så scope og effektklasse ser det egentlige navn."""
    name = str(call.tool or "").strip()
    args = call.arguments if isinstance(call.arguments, dict) else {}
    if name == "call_loaded_tool":
        indre = args.get("navn") or args.get("name") or ""
        indre_args = args.get("argumenter") or args.get("arguments") or {}
        if isinstance(indre, str) and indre.strip() and isinstance(indre_args, dict):
            return indre.strip(), indre_args
    return name, args


def _outcome_of(raw: Any) -> tuple[str, bool, str]:
    """(afregnings-udfald, ok, fejltekst) ud fra gatewayens svar."""
    if not isinstance(raw, dict):
        return "unknown_outcome", False, "værktøjet svarede ikke med et objekt"
    status = str(raw.get("status") or "").strip()
    if status == "approval_needed":
        return "approval_needed", False, "kaldet kræver ejerens godkendelse"
    if status in ("denied", "blocked"):
        grund = str(raw.get("error") or raw.get("block_reason") or status)
        return status, False, grund
    if status in ("error",) or raw.get("error"):
        return "error", False, str(raw.get("error") or "værktøjet fejlede")
    if status in ("", "ok", "succeeded", "success"):
        return "ok", True, ""
    return "unknown_outcome", False, f"ukendt status fra værktøjet: {status}"


def build_dispatch(
    ctx: DispatchContext,
    *,
    er_afbrudt: Callable[[], bool] | None = None,
    execute: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> Callable[[Call], DispatchResult]:
    """Returnér den ``dispatch`` broen kalder — med alle porte håndhævet.

    ``execute`` findes for testens skyld; i drift er den ``execute_tool``, så
    schema-preflight, lifecycle-hooks og den ydre observation kører uændret.

    Kaldes fra en arbejdstråd (broens pulje). ContextVars følger ikke med en
    tråd automatisk, så den kontekst der var gældende da dispatch blev bygget
    kopieres ind i hvert kald: run-identitet, workspace, tool-scope og
    autonomy-tilstand skal være de samme som i runde-kaldet, ellers ville et
    subkald se en anden verden end det kald det lever i.
    """
    if not str(ctx.parent_call_id or "").strip():
        raise ValueError(
            "PTC-dispatch kræver et autoritativt overordnet kald-id; "
            "et gættet id kan kollidere med et andet programs kald")

    if execute is None:
        from core.tools.simple_tools import execute_tool as _execute_tool

        def execute(name: str, args: dict[str, Any]) -> dict[str, Any]:
            return _execute_tool(name, args)

    from core.tools.tool_scoping import is_tool_allowed

    # `itertools.count` er atomisk i CPython, så to tråde kan ikke få samme
    # nummer — hvilket er hele pointen med at parallelisere kaldene.
    seq = itertools.count(1)
    _base = ctx.parent_call_id
    _caller_context = contextvars.copy_context()

    def _dispatch(call: Call) -> DispatchResult:
        if er_afbrudt is not None and er_afbrudt():
            return DispatchResult(False, error="kørslen blev afbrudt før kaldet")

        name, args = _resolve_name(call)
        if not name:
            return DispatchResult(False, error="kaldet har intet værktøjsnavn")

        # 1. Scope — den autoriserede toolbox, ikke kataloget.
        if not is_tool_allowed(role=ctx.role, scope=ctx.tool_scope, name=name):
            return DispatchResult(
                False, error=f"værktøjet '{name}' er ikke i den autoriserede toolbox")

        # 2. Mutationsbarrieren — konservativ: kun beviseligt read_only.
        eff = _eb.effektklasse(name, args)
        if not _eb.er_laesende(eff) and not ctx.allow_mutations:
            return DispatchResult(
                False,
                error=(f"værktøjet '{name}' er '{eff}', ikke beviseligt read_only — "
                       "indlejrede skrivninger kræver eksplicit ejer-tilladelse"),
            )

        # 3. Budget — subkald forbruger af RUNDENS budget.
        call_id = f"{_base}-{next(seq)}"
        op_key, op_scope = _eb.byg_operationsnoegle(
            name, args,
            owner=ctx.owner, workspace=ctx.workspace, target=ctx.target,
            session_id=ctx.session_id, mandate=ctx.mandate,
            tool_scope=ctx.tool_scope,
        )
        try:
            reserveret = _eb.reserver(
                ctx.run_id, ctx.round_key, call_id,
                operation_key=op_key, effect_class=eff, operation_scope=op_scope,
            )
        except Exception:
            logger.warning("PTC-dispatch: reservation fejlede — kaldet kører IKKE (fail-closed)",
                           exc_info=True)
            return DispatchResult(False, error="budgettet kunne ikke reservere kaldet")
        if not reserveret:
            return DispatchResult(
                False,
                error=("budgettet afviste kaldet (udtømt loft, uafklaret ukendt udfald "
                       "eller genbrugt call-id)"),
            )

        # 4. Dispatch-bogføring FØR sideeffekten.
        try:
            bogfoert = bool(_eb.noter_dispatch(ctx.run_id, ctx.round_key, call_id))
        except Exception:
            logger.warning("PTC-dispatch: dispatch-bogføring fejlede for %s (fail-closed)",
                           call_id, exc_info=True)
            bogfoert = False
        if not bogfoert:
            return DispatchResult(False, error="kaldet kunne ikke bogføres som dispatchet")

        # 5. Udførelse gennem gatewayen — i kalderens kontekst-kopi.
        try:
            raw = _caller_context.copy().run(execute, name, args)
        except BaseException:
            # Ukendt udfald: kaldet KAN have haft en sideeffekt. Det må ikke
            # afregnes som en ren fejl der frit kan gentages.
            try:
                _eb.noter_ukendt_udfald(
                    ctx.run_id, ctx.round_key, call_id,
                    grund="gateway rejste en undtagelse",
                )
            except Exception:
                logger.warning("PTC-dispatch: kunne ikke notere ukendt udfald for %s",
                               call_id, exc_info=True)
            raise

        # 6. Afregning.
        udfald, ok, fejl = _outcome_of(raw)
        try:
            _eb.afregn(ctx.run_id, ctx.round_key, call_id=call_id, udfald=udfald)
        except Exception:
            logger.warning("PTC-dispatch: afregning fejlede for %s (udfald=%s)",
                           call_id, udfald, exc_info=True)
        if ok:
            return DispatchResult(True, value=raw)
        return DispatchResult(False, error=fejl or udfald)

    return _dispatch


def bindings_for(ctx: DispatchContext) -> tuple[str, ...]:
    """Bindingerne der eksponeres i programmet for netop denne kørsel.

    Toolboxen er den AUTORISEREDE delmængde filtreret gennem den samme
    mutationsbarriere som ``build_dispatch`` håndhæver. Uden filteret ser
    programmet alle katalogets navne, mens kun de beviseligt læsende kan
    passere — og en binding der altid afvises er en løgn i SDK'et.

    Målt 8/12-2026: 550 navne for en owner-kontekst mod et loft på 512, så
    sandkassen afviste hele programmet før det startede. Efter filteret: 34.
    """
    navne = authorized_bindings(role=ctx.role, scope=ctx.tool_scope)
    if not ctx.allow_mutations:
        navne = only_read_only(navne)
    return navne


def only_read_only(names: Iterable[str]) -> tuple[str, ...]:
    """Filtrér en navneliste til dem mutationsbarrieren vil slippe igennem.

    Bruges når et program skal have en toolbox der matcher det det faktisk må
    kalde — en binding der altid afvises er en løgn i SDK'et.
    """
    beholdt: list[str] = []
    for name in names:
        if _eb.er_laesende(_eb.effektklasse(str(name), None)):
            beholdt.append(str(name))
    return tuple(beholdt)
