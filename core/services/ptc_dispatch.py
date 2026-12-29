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

## Parallel execution og dynamisk mutationsbarriere

Broen kalder ``dispatch`` fra sin trådpulje, men ``build_dispatch`` koordinerer
kaldene gennem en ordnet scheduler (``_OrderedScheduler``, arvet fra DSH's
``exclusiveActive``-mønster):

* **Ordnet ``prepare``:** Port 3 (``reserver``) og port 4 (``noter_dispatch``)
  kører serialiseret i submission-rækkefølge (FIFO-kø), så et kald der ankommer
  senere ikke kan overhale en ventende mutation.
* **Parallel ``execute`` for ``read_only``:** Kun port 5 (``execute_tool``)
  overlapper, og kun mellem kald der er beviseligt ``read_only`` op til
  ``max_parallel``.
* **Dynamisk alt-blokerende mutationsbarriere:** Ethvert kald hvis effektklasse
  ikke er beviseligt ``read_only`` (herunder ``unknown``) er ``exclusive``. Det
  venter på at alle igangværende kald har afsluttet (``in_flight == 0``), holder
  ``exclusive_active = True`` så intet andet kald — hverken læsning eller
  skrivning — kan starte imens, og slipper først barrieren EFTER port 6
  (afregning eller ``noter_ukendt_udfald``).
* **Serialiseret ``commit``:** Port 6 (``afregn`` / ``noter_ukendt_udfald``)
  kører serialiseret før ``in_flight`` og ``exclusive_active`` frigives.

``call_id`` bygges af det overordnede ``run_code``-kald plus en tæller. Uden
bindingen til det konkrete kald blev tælleren nulstillet pr. program, og to
programmer i samme run og runde fik kolliderende id'er. Et manglende
overordnet kald-id er derfor en AFVISNING, ikke en fallback: et gæt ville
kollidere med et andet programs kald, og budgettet ville afvise det som
genbrugt id — en legitim afvisning der skjuler en programmeringsfejl.
"""
from __future__ import annotations

import collections
import contextlib
import contextvars
import itertools
import logging
import threading
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator

from core.services import execution_budget as _eb
from core.services.ptc_bridge import MAX_PARALLEL, Call, DispatchResult
from core.services.visible_ptc_progress import bind_child
from core.services import ptc_bash_read, ptc_native_bash
from core.services.parallel_shell_reads import _MAX_SHELL_READS, isolated_read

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
    #: Præsentation er en SNÆVER udvidelse af barrieren: den åbner KUN for
    #: effektklassen ``presentation`` (flader, grafer, diagrammer), aldrig for
    #: skrivende værktøjer. Den sættes af kørslen når ejeren er til stede —
    #: ikke af modellen og ikke som en bred ``allow_mutations``. Uden den ville
    #: ``presentation`` være en klasse intet kunne passere i drift (målt
    #: 9/12-2026: ``allow_mutations`` blev kun sat i tests).
    allow_presentation: bool = False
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
    # Et PTC-program maa ikke kalde run_code: en nested sandkasse ville arve
    # runden og aabne en ny dybde uden loft. Afvist uanset allow_mutations.
    return tuple(sorted(n for n in tilladte if n and n != "run_code"))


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
    allow_presentation: bool = False,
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
        allow_presentation=bool(allow_presentation),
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


class _ScheduledSlot:
    """Én billet i den ordnede dispatch-kø. Sammenlignes altid på identitet."""

    __slots__ = ("exclusive", "shell")

    def __init__(self, *, exclusive: bool, shell: bool = False) -> None:
        self.shell = shell
        self.exclusive = exclusive


class _OrderedScheduler:
    """Ordnet dispatch-scheduler med dynamisk ``exclusive_active``-barriere.

    Arver DSH's mønster: ``prepare`` (port 3–4) serialiseres i FIFO-rækkefølge,
    ``commit`` (port 6) serialiseres før pladsen frigives, og kun ``execute``
    (port 5) må overlappe — og kun mellem beviseligt ``read_only``-kald op til
    ``max_parallel``. Et ``exclusive``-kald dræner ``in_flight == 0`` og holder
    ``exclusive_active = True`` til og med afregningen.
    """

    def __init__(self, *, max_parallel: int = MAX_PARALLEL) -> None:
        self._max_parallel = max(1, int(max_parallel))
        self._cond = threading.Condition(threading.Lock())
        self._pending: collections.deque[_ScheduledSlot] = collections.deque()
        self._preparing = False
        self._in_flight = 0
        self._shell_in_flight = 0
        self._exclusive_active = False
        self._commit_lock = threading.Lock()

    def _can_prepare(self, slot: _ScheduledSlot) -> bool:
        if not self._pending or self._pending[0] is not slot:
            return False
        if self._preparing or self._exclusive_active:
            return False
        if slot.exclusive:
            return self._in_flight == 0
        if slot.shell and self._shell_in_flight >= _MAX_SHELL_READS:
            return False
        return self._in_flight < self._max_parallel

    def acquire_prepare(
        self,
        *,
        exclusive: bool,
        shell: bool = False,
        er_afbrudt: Callable[[], bool] | None = None,
    ) -> _ScheduledSlot | None:
        """Stil kaldet i FIFO-kø og vent til barrieren og kapaciteten tillader start.

        Returnerer ``None`` hvis kørslen afbrydes mens kaldet venter, så det
        aldrig når port 3 (budget) eller en senere port.
        """
        slot = _ScheduledSlot(exclusive=exclusive, shell=shell)
        with self._cond:
            self._pending.append(slot)
            try:
                while not self._can_prepare(slot):
                    if er_afbrudt is not None and er_afbrudt():
                        self._pending.remove(slot)
                        self._cond.notify_all()
                        return None
                    self._cond.wait(timeout=0.05)
                if er_afbrudt is not None and er_afbrudt():
                    self._pending.remove(slot)
                    self._cond.notify_all()
                    return None
                self._preparing = True
                if exclusive:
                    self._exclusive_active = True
                return slot
            except BaseException:
                if slot in self._pending:
                    self._pending.remove(slot)
                self._cond.notify_all()
                raise

    def abort_prepare(self, slot: _ScheduledSlot) -> None:
        """Frigiv ``prepare``-fasen hvis port 3 eller port 4 afviste eller fejlede."""
        with self._cond:
            if slot in self._pending:
                self._pending.remove(slot)
            self._preparing = False
            if slot.exclusive:
                self._exclusive_active = False
            self._cond.notify_all()

    def enter_flight(self, slot: _ScheduledSlot) -> None:
        """Skift fra serialiseret ``prepare`` til ``execute`` (port 5).

        For et ``read_only``-kald vækkes næste kald i køen straks, så flere
        læsninger kan overlappe i ``execute``. For et ``exclusive``-kald forbliver
        ``_exclusive_active = True`` til ``finish_flight``.
        """
        with self._cond:
            if slot in self._pending:
                self._pending.remove(slot)
            self._preparing = False
            self._in_flight += 1
            self._shell_in_flight += int(slot.shell)
            self._cond.notify_all()

    @contextlib.contextmanager
    def commit_phase(self) -> Iterator[None]:
        """Serialisér port 6 (``afregn`` / ``noter_ukendt_udfald``)."""
        with self._commit_lock:
            yield

    def finish_flight(self, slot: _ScheduledSlot) -> None:
        """Frigiv ``in_flight`` og (for ``exclusive``) barrieren EFTER port 6."""
        with self._cond:
            self._in_flight = max(0, self._in_flight - 1)
            self._shell_in_flight -= int(slot.shell)
            if slot.exclusive:
                self._exclusive_active = False
            self._cond.notify_all()


def _mandat_afvisning(ctx: "DispatchContext") -> str:
    """Live gyldighed for et rigtigt mandat-id (session eller agent).

    ``ctx.mandate`` er for synlige runs run-id'et naar intet mandat findes;
    det kan ikke verificeres. Et ``man_``- eller ``mnd-``-id kan — og skal —
    vaere gyldigt NU: et tilbagekaldt eller udloebet mandat maa ikke fortsaette
    i PTC-subkald.
    """
    mid = str(ctx.mandate or "").strip()
    if mid.startswith("man_"):
        try:
            from core.services import session_mandate as _sm
            ok, why = _sm.verify_valid(mid, session_id=ctx.session_id or "")
        except Exception:
            logger.warning("PTC-dispatch: mandat-opslag fejlede", exc_info=True)
            return "mandatet kunne ikke verificeres"
        if not ok:
            return f"mandatet er ikke gyldigt: {why}"
    elif mid.startswith("mnd-"):
        try:
            from core.runtime import db_agent_mandate as _dam
            _dam.verify_chain(mandate_id=mid)
        except Exception as exc:  # fail-closed: en kaede der ikke kan verificeres maa afvises
            return f"mandatkaeden er ikke gyldig: {exc}"
    return ""


def _forudsaetning_afvisning(name: str, args: dict[str, Any], ctx: "DispatchContext") -> str:
    """Pre-execution gates for et PTC-subkald — samme saet som _prepare_call.

    Returnerer en afvisningstekst, eller "" naar kaldet maa fortsaette.
    """
    try:
        from core.services.plan_mode import tool_allowed as _plan_tool_allowed
        if not _plan_tool_allowed(name, args, session_id=ctx.session_id or None):
            return f"Plan mode er read-only; '{name}' blev ikke udført."
        from core.tools.chat_scope_gate import chat_scope_afvisning as _chat_scope_afvisning
        _chat = _chat_scope_afvisning(name, args)
        if _chat is not None:
            return str(_chat.get("detail") or "chat-scope afviser kaldet")
        from core.tools.autonomous_tool_policy import is_allowed as _autonom_allowed
        if not _autonom_allowed(name):
            return f"Autonom kørsel må ikke bruge værktøjet '{name}'."
        from core.services.commit_gate_arbiter import evaluate_commit_gates as _evaluate_commit_gates
        from core.services.run_autonomy_context import user_present as _user_present
        _cg = _evaluate_commit_gates(
            name=name, arguments=args, user_message="",
            session_id=ctx.session_id or "", run_id=ctx.run_id or "",
            user_present=_user_present(),
        )
        if _cg.blocked:
            return str(_cg.reason or _cg.gate_type or "gate-blokering")
        from core.services.r2_5_haandhaevelse import afvis_mutation as _afvis_mutation
        _r25 = _afvis_mutation(name, args, run_id=ctx.run_id or "",
                               session_id=ctx.session_id or "")
        if _r25:
            return str(_r25)
        return _mandat_afvisning(ctx)
    except Exception:
        logger.warning("PTC-dispatch: forudsaetnings-gaten fejlede (fail-closed)", exc_info=True)
        return "forudsaetningerne kunne ikke afgøres"


def build_dispatch(
    ctx: DispatchContext,
    *,
    er_afbrudt: Callable[[], bool] | None = None,
    execute: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    max_parallel: int = MAX_PARALLEL,
) -> Callable[[Call], DispatchResult]:
    """Returnér den ``dispatch`` broen kalder — med alle porte og barriere håndhævet.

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

    # `itertools.count` giver entydige sekvensnumre; sammen med den serialiserede
    # `prepare`-fase i `_OrderedScheduler` tildeles call_id i submission-rækkefølge.
    seq = itertools.count(1)
    _base = ctx.parent_call_id
    _caller_context = contextvars.copy_context()
    scheduler = _OrderedScheduler(max_parallel=max_parallel)
    host = ptc_native_bash.HostWait(er_afbrudt)
    er_afbrudt = host.stopped

    def _dispatch(call: Call) -> DispatchResult:
        if er_afbrudt is not None and er_afbrudt():
            return DispatchResult(False, error="kørslen blev afbrudt før kaldet")

        name, args = _resolve_name(call)
        if not name:
            return DispatchResult(False, error="kaldet har intet værktøjsnavn")

        if name == "run_code":
            return DispatchResult(
                False, error="run_code kan ikke kaldes fra et PTC-program (nested PTC er ikke tilladt)")

        shell = name == "bash_read"
        if shell:
            name = "bash"

        # 1. Scope — den autoriserede toolbox, ikke kataloget.
        if not is_tool_allowed(role=ctx.role, scope=ctx.tool_scope, name=name):
            return DispatchResult(
                False, error=f"værktøjet '{name}' er ikke i den autoriserede toolbox")

        if name == "bash" and not shell:
            if call.tool != "bash" or not ptc_native_bash.valid_args(args):
                return DispatchResult(False, error="Bash kræver command og description")
            slot = scheduler.acquire_prepare(exclusive=True, er_afbrudt=host.stopped)
            if slot is None:
                return DispatchResult(False, error="Afbrudt")
            sequence = next(seq)
            scheduler.enter_flight(slot)
            try:
                worker = _caller_context.copy()
                child = bind_child(worker, ctx, f"{_base}-{sequence}", sequence, name, args)
                return worker.run(ptc_native_bash.execute, ctx, child, args, host)
            finally:
                scheduler.finish_flight(slot)

        if shell:
            from core.services.tool_concurrency import concurrency_mode
            root = _caller_context.copy().run(
                ptc_bash_read.project, ctx.role, ctx.tool_scope, ctx.session_id)
            request = args
            cmd = ptc_bash_read.command(request, root)
            if not cmd or call.tool != "bash_read":
                return DispatchResult(False, error="Brug head/tail/lines/bytes og en absolut projektfil i Code")
            args = {"command": cmd, "_runtime_session_id": ctx.session_id}

        # 1b. Samme forudsaetninger som top-level-kaldet (_prepare_call):
        # plan-mode, chat-scope, autonomi-politik, commit-gates, R2.5 og
        # mandatets gyldighed. Subkald gik foer uden om dem (fase 1-hul 5a/5b).
        _gate_fejl = _caller_context.copy().run(_forudsaetning_afvisning, name, args, ctx)
        if _gate_fejl:
            return DispatchResult(False, error=_gate_fejl)

        # 2. Mutationsbarrieren — konservativ: kun beviseligt read_only.
        eff = _eb.effektklasse(name, args)
        is_read_only = _eb.er_laesende(eff)
        # `presentation` er ikke en skrivning: den tegner i den aktive samtale
        # og rører ikke ejerens data. Den har sin EGEN snævre tilladelse, så
        # den kan slippe igennem uden at `allow_mutations` åbnes bredt.
        er_praesentation = eff == "presentation" and ctx.allow_presentation
        if not is_read_only and (shell or (not er_praesentation and not ctx.allow_mutations)):
            return DispatchResult(
                False,
                error=(f"værktøjet '{name}' er '{eff}', ikke beviseligt read_only — "
                       "indlejrede skrivninger kræver eksplicit ejer-tilladelse"),
            )

        # Dynamisk barriere + ordnet prepare-kø: ethvert kald der ikke er
        # beviseligt read_only får eksklusiv adgang (dræner igangværende kald
        # og blokerer alle nye indtil efter afregning).
        slot = scheduler.acquire_prepare(
            exclusive=not is_read_only or (shell and concurrency_mode() != "on"),
            shell=shell,
            er_afbrudt=er_afbrudt,
        )
        if slot is None:
            return DispatchResult(False, error="kørslen blev afbrudt før kaldet")

        in_flight = False
        try:
            # Recheck path restrictions after waiting for a scheduler slot.
            if shell and cmd != ptc_bash_read.command(request, root):
                return DispatchResult(False, error="Projektfilen blev ændret mens kaldet ventede")
            # 3. Budget — subkald forbruger af RUNDENS budget.
            sequence = next(seq)
            call_id = f"{_base}-{sequence}"
            op_key, op_scope = _eb.byg_operationsnoegle(
                name, args,
                owner=ctx.owner, workspace=ctx.workspace, target=ctx.target,
                session_id=ctx.session_id, mandate=ctx.mandate,
                tool_scope=ctx.tool_scope,
            )
            try:
                # Samme noegle som tjenesten selv ser — ikke en vi digter.
                _idem = ""
                if isinstance(args, dict):
                    _idem = str(args.get("idempotency_key") or "").strip()
                reserveret = _eb.reserver(
                    ctx.run_id, ctx.round_key, call_id,
                    operation_key=op_key, effect_class=eff, operation_scope=op_scope,
                    tool_name=str(name or ""),
                    idempotency_key=_idem,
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

            from core.services.execution_receipt_context import stamp_receipt_context
            args = stamp_receipt_context(
                args,
                call_id=call_id,
                operation_key=op_key,
                owner=op_scope.get("owner", ""),
                workspace=op_scope.get("workspace", ""),
                execution_target=op_scope.get("target", ""),
                mandate=op_scope.get("mandate", ""),
                run_id=ctx.run_id,
                round_key=ctx.round_key,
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

            scheduler.enter_flight(slot)
            in_flight = True
        finally:
            if not in_flight:
                scheduler.abort_prepare(slot)

        try:
            # 5. Udførelse gennem gatewayen — i kalderens kontekst-kopi.
            worker = _caller_context.copy()
            if shell:
                worker.run(isolated_read.set, cmd)
                worker.run(ptc_bash_read.active.set, True)
            observed = bind_child(worker, ctx, call_id, sequence, name, args)
            try:
                raw = worker.run(execute, name, args)
            except BaseException:
                if observed is not None:
                    observed.finish("unknown_outcome")
                # Ukendt udfald: kaldet KAN have haft en sideeffekt. Det må ikke
                # afregnes som en ren fejl der frit kan gentages.
                with scheduler.commit_phase():
                    try:
                        _eb.noter_ukendt_udfald(
                            ctx.run_id, ctx.round_key, call_id,
                            grund="gateway rejste en undtagelse",
                        )
                    except Exception:
                        logger.warning("PTC-dispatch: kunne ikke notere ukendt udfald for %s",
                                       call_id, exc_info=True)
                raise

            # 6. Afregning — serialiseret, før barriere og in_flight frigives.
            udfald, ok, fejl = _outcome_of(raw)
            if shell and ok and raw.get("exit_code") != 0:
                udfald, ok, fejl = "error", False, "Bash-læsningen mislykkedes"
            if observed is not None:
                observed.finish(udfald, result=raw)
            with scheduler.commit_phase():
                try:
                    _eb.afregn(ctx.run_id, ctx.round_key, call_id=call_id, udfald=udfald)
                except Exception:
                    logger.warning("PTC-dispatch: afregning fejlede for %s (udfald=%s)",
                                   call_id, udfald, exc_info=True)
                if ok:
                    try:
                        _eb.anvend_verifier_reconciliation(
                            ctx.run_id,
                            call_id,
                            op_key,
                            raw,
                            verified_by=str(ctx.owner or call_id),
                        )
                    except Exception:
                        logger.warning(
                            "PTC-dispatch: verifier-reconciliation fra %s fejlede",
                            call_id,
                            exc_info=True,
                        )
            if ok:
                return DispatchResult(True, value=raw)
            return DispatchResult(False, error=fejl or udfald)
        finally:
            scheduler.finish_flight(slot)

    _dispatch.native_wait = host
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
        navne = toolbox_visible(navne, role=ctx.role, scope=ctx.tool_scope, session_id=ctx.session_id)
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


def toolbox_visible(names: Iterable[str], *, role: str = "", scope: str = "",
                    session_id: str = "", for_prompt: bool = False) -> tuple[str, ...]:
    """Bindinger et PTC-program må SE: de læsende OG de præsenterende.

    `presentation` er ikke `read_only` — `vis_graf` og `render_mermaid` skriver
    en PNG i workspace'et og registrerer en vedhæftning, og `vaelg_flade` tæller
    adoption. Men de er ikke-destruktive og scope-lokale, og uden dem kan et
    program ikke bygge en flade, hvilket er hele pointen med PTC.

    Barrieren er urørt: hvert indlejret kald går stadig gennem `build_dispatch`s
    porte i samme rækkefølge — scope, autorisation, fase — og
    `_er_beviseligt_uskadeligt` kræver fortsat `read_only`, så et
    præsentationskald behandles som potentielt skrivende ved afregning.
    """
    beholdt: list[str] = []
    for name in names:
        if name == "bash":
            if ptc_bash_read.project(role, scope, session_id, for_prompt=for_prompt):
                beholdt.append("bash_read")
            if ptc_native_bash.available(role, scope, session_id, for_prompt=for_prompt):
                beholdt.append("bash")
            continue
        effekt = _eb.effektklasse(str(name), None)
        if _eb.er_laesende(effekt) or _eb.er_praesentation(effekt):
            beholdt.append(str(name))
    return tuple(beholdt)
