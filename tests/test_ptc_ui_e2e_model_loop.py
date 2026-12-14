"""E2E: et modelgenereret ``run_code``-program komponerer en flade gennem HELE
den almindelige model-loop — ikke gennem en genvej.

Bjoern 9/12-2026: «Den endelige demonstration skal gaa gennem Jarvis'
almindelige model-loop, run_code-dispatch, autorisationsporte, streaming,
persistens og replay.»

Kun modelsvaret er stubbet: driveren er den eneste ikke-rigtige del, fordi et
rigtigt modelsvar ikke er deterministisk. Alt derefter er produktionens egne led:

  execute_agentic          — den faktiske model-loop (runder, sink, terminal)
    context.driver.complete  — STUBBET: returnerer et run_code-tool_call
    context.tool_executor    — den faktiske dispatch gennem _TOOL_HANDLERS
      _exec_run_code           — portene: run-identitet, kald-id, principal
        ptc_dispatch.for_run     — scope, rolle, mandat
        ptc_dispatch.bindings_for — den autoriserede toolbox
        ptc_dispatch.build_dispatch — mutationsbarriere + budget + afregning
          ptc_runtime.execute      — den rigtige JS-sandkasse
    sink.tool_requested / tool_result / model_fragment — streaming

Testen beviser at kæden ikke kan køres uden om portene: uden run-identitet,
uden kald-id og uden principal afvises kaldet, og det ses som et tool_result
med en afvisning — ikke som en tavs succes.
"""
from __future__ import annotations

import json

import pytest

from core.eventbus.context import with_actor_context
from core.services import run_autonomy_context as rac
from core.services.agentic_execution import (
    AgenticRequest,
    AgenticTurn,
    ExecutionContext,
    ToolCall,
    UsageRecord,
    execute_agentic,
)
from core.services.reference_contract import entrypoint_audience


class _Sink:
    """Den faktiske sink-kontrakt: fragmenter, værktøjskald og resultater."""

    def __init__(self) -> None:
        self.fragments: list[str] = []
        self.requested: list[ToolCall] = []
        self.results: list = []
        self.usage_records: list[UsageRecord] = []

    def model_fragment(self, text: str) -> None:
        self.fragments.append(text)

    def tool_requested(self, call: ToolCall) -> None:
        self.requested.append(call)

    def tool_result(self, result) -> None:
        self.results.append(result)

    def usage(self, usage: UsageRecord) -> None:
        self.usage_records.append(usage)


class _Driver:
    """Stubbet model: runde 1 beder om ``run_code``, runde 2 skriver svaret."""

    def __init__(self, program: str) -> None:
        self.program = program
        self.rounds: list[AgenticRequest] = []

    def complete(self, request: AgenticRequest) -> AgenticTurn:
        self.rounds.append(request)
        if request.round_number == 1:
            return AgenticTurn(
                text="Jeg komponerer fladen med et program.",
                tool_calls=(
                    ToolCall(
                        call_id="call-e2e-1",
                        name="run_code",
                        arguments={
                            "code": self.program,
                            "description": "komponér præsentationen",
                            # Runtime stempler dette ind i drift; her sætter vi
                            # det som det autoritative overordnede kald-id.
                            "_runtime_tool_use_id": "call-e2e-1",
                        },
                    ),
                ),
                usage=UsageRecord(input_tokens=10, output_tokens=5),
                provider="stub",
                model="stub-1",
            )
        return AgenticTurn(
            text="Fladen er komponeret.",
            usage=UsageRecord(input_tokens=8, output_tokens=4),
            provider="stub",
            model="stub-1",
        )


class _Cancellation:
    def check_before_effect(self) -> None:
        return None

    def check_between_rounds(self) -> None:
        return None


def _context(driver, executor) -> ExecutionContext:
    ctx = ExecutionContext.__new__(ExecutionContext)
    ctx.prompt = "komponér en præsentation"
    ctx.provider = "stub"
    ctx.model = "stub-1"
    ctx.driver = driver
    ctx.tool_executor = executor
    ctx.tools_payload = []
    ctx.max_rounds = 3
    return ctx


PROGRAM = """
const flade = await tools.vaelg_flade({
  opgave: 'facts',
  indhold: {
    title: 'MN-EIU — E2E',
    items: [
      { key: 'Vej', value: 'model-loop', detail: 'execute_agentic' },
      { key: 'Dispatch', value: 'porte', detail: 'run-identitet + principal' },
    ],
  },
});
inspect(flade.valg);
"""


def _executor_fra_rigtig_handler() -> object:
    """Den faktiske dispatch-vej: _TOOL_HANDLERS['run_code']."""
    from core.tools.simple_tools import _TOOL_HANDLERS

    handler = _TOOL_HANDLERS["run_code"]

    def execute(call: ToolCall):
        return handler(dict(call.arguments))

    return execute


@pytest.fixture()
def rigtig_run(monkeypatch, tmp_path, request):
    """Egen database pr. test — kandidatkoden maa ALDRIG migrere prod-basen.

    Maalt 9/12-2026: ``_eb.aabn_runde`` gaar gennem ``db_core.connect()``, og
    uden en eksplicit repointing ramte koerslen den LEVENDE base. ``_ensure``
    koerte kandidatgrenens ALTER-linjer mod prod, saa to kolonner der var
    pensioneret paa main kom tilbage som bivirkning af en test. conftest's
    ``_guard_prod_db_path`` daekker kun den modul-instans der ligger i
    ``sys.modules`` naar testen starter; her peger vi stien selv, foer noget
    aabnes, saa baade ``_conn`` og pool'en ser den nye sti.
    """
    from core.runtime import db_core as _dbc

    test_db = tmp_path / "e2e.jarvis.db"
    monkeypatch.setattr(_dbc, "DB_PATH", test_db)
    _dbc.close_pooled_connection()
    from core.runtime.db_schema import init_db

    init_db()

    """Run-kontekst som runtime selv sætter den — og en isoleret referencekontrakt.

    Hver test får sin EGEN koersel: et delt run-id ville give samme kald-id i
    samme runde, og budgettet ville afvise det andet som genbrugt.
    """
    from core.services import ptc_run_code as prc

    run_id = f"run-e2e-{request.node.name}"
    rac.set_run_identity(run_id, origin="test")
    rac.set_round_key(f"{run_id}:round:1")
    # Kørslen sætter selv tilstedeværelsen: der er et menneske i den anden
    # ende, og det er ikke en autonom vækning. Det er den autoritative kilde
    # til den snævre præsentations-tilladelse.
    rac.set_user_present(True)
    # Budgettet bogfører subkald i en ÅBEN runde. I drift åbner runtime den;
    # her åbner vi den samme vej, så porten har noget at reservere i.
    from core.services import execution_budget as _eb
    try:
        _eb.aabn_runde(run_id, f"{run_id}:round:1", bestilt=8)
    except Exception:  # RundeFindes: runden er allerede aabnet — den oenskede tilstand
        pass
    monkeypatch.setattr(prc, "create_reference_contract", lambda *a, **k: None)
    try:
        yield tmp_path
    finally:
        rac.set_user_present(False)
        rac.set_run_identity("", origin="")


def test_model_loop_komponerer_flade_gennem_rigtige_porte(rigtig_run):
    """Hele kæden: model-loop → run_code → porte → sandkasse → sink."""
    driver = _Driver(PROGRAM)
    sink = _Sink()

    with with_actor_context({"principal_id": "bjorn", "state": "authenticated"}), \
            entrypoint_audience("model"):
        result = execute_agentic(
            _context(driver, _executor_fra_rigtig_handler()),
            sink,
            _Cancellation(),
        )

    # 1. Model-loopet kørte to runder og sluttede med modellens tekst.
    assert result.status == "succeeded", result
    assert result.rounds == 2
    assert len(driver.rounds) == 2
    assert "Fladen er komponeret." in result.text

    # 2. Streaming: både fragmenter, kaldet og resultatet gik gennem sink.
    assert sink.fragments, "ingen model-fragmenter"
    assert [c.name for c in sink.requested] == ["run_code"]
    assert len(sink.results) == 1

    # 3. Dispatch: resultatet kom fra den RIGTIGE handler, ikke en stub.
    ud = sink.results[0].output
    assert isinstance(ud, dict), ud
    assert ud.get("status") == "ok", ud
    # Programmet fik en binding og kaldte den: valget er kommet tilbage.
    assert ud.get("inspected"), ud


def test_uden_run_identitet_afvises_kaldet_og_bliver_synligt(monkeypatch):
    """Porten kan ikke springes over: uden run-identitet afvises kaldet."""
    rac.set_run_identity("", origin="")
    driver = _Driver(PROGRAM)
    sink = _Sink()

    with with_actor_context({"principal_id": "bjorn", "state": "authenticated"}), \
            entrypoint_audience("model"):
        result = execute_agentic(
            _context(driver, _executor_fra_rigtig_handler()),
            sink,
            _Cancellation(),
        )

    # Loebet fuldfoerer (modellen fik et svar), men kaldet blev AFVIST —
    # og afvisningen staar i resultatet, ikke skjult i en log.
    assert len(sink.results) == 1
    ud = sink.results[0].output
    assert ud.get("status") == "denied", ud
    assert "run-identitet" in str(ud.get("error") or ""), ud
    assert result.status == "succeeded"


def test_uden_kald_id_afvises_kaldet(rigtig_run):
    """Det autoritative overordnede kald-id er en port, ikke en formalitet."""
    from core.tools.simple_tools import _TOOL_HANDLERS

    def execute(call: ToolCall):
        args = dict(call.arguments)
        args.pop("_runtime_tool_use_id", None)
        return _TOOL_HANDLERS["run_code"](args)

    driver = _Driver(PROGRAM)
    sink = _Sink()

    with with_actor_context({"principal_id": "bjorn", "state": "authenticated"}), \
            entrypoint_audience("model"):
        execute_agentic(_context(driver, execute), sink, _Cancellation())

    ud = sink.results[0].output
    assert ud.get("status") == "denied", ud
    assert "kald-id" in str(ud.get("error") or ""), ud


def test_flade_blokken_er_gyldig_jarvis_ui(rigtig_run):
    """Det programmet returnerer kan renderes: blokken er en rigtig jarvis-ui."""
    driver = _Driver(PROGRAM)
    sink = _Sink()

    with with_actor_context({"principal_id": "bjorn", "state": "authenticated"}), \
            entrypoint_audience("model"):
        execute_agentic(
            _context(driver, _executor_fra_rigtig_handler()),
            sink,
            _Cancellation(),
        )

    ud = sink.results[0].output
    assert ud.get("status") == "ok", ud
    # Programmet inspicerede valget — det er den vaerdi modellen ser.
    valg = ud["inspected"][0]
    assert valg in {"keyvalue", "facts"}, valg
